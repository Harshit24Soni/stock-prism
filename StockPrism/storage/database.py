import os
import re
import asyncio
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional
from contextlib import asynccontextmanager
from pathlib import Path
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)

# Absolute project root directory to ensure database file path is stable regardless of CWD
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE_PATH = str(PROJECT_ROOT / "data" / "stock_prism.db")


class BaseDatabaseManager(ABC):
    """Abstract interface for application database management and connection pooling."""

    @property
    @abstractmethod
    def engine_type(self) -> str:
        """Returns 'sqlite' or 'postgres'."""
        pass

    @abstractmethod
    async def initialize(self) -> None:
        """Open connections or pool and configure session pragmas."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close connections or pool gracefully."""
        pass

    @abstractmethod
    async def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        """Execute a write statement (INSERT, UPDATE, DELETE)."""
        pass

    @abstractmethod
    async def fetch_all(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Fetch multiple rows as list of dictionaries."""
        pass

    @abstractmethod
    async def fetch_one(self, query: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """Fetch single row as dictionary, or None if not found."""
        pass

    @abstractmethod
    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        """Context manager providing an atomic transaction context."""
        yield

    @abstractmethod
    async def execute_in_tx(self, tx_conn: Any, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        """Execute a statement within an active transaction."""
        pass


class SqliteDatabaseManager(BaseDatabaseManager):
    """SQLite implementation using aiosqlite in WAL mode."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path:
            self.db_path = db_path
        elif os.getenv("SQLITE_DB_PATH"):
            env_path = os.getenv("SQLITE_DB_PATH", "").strip()
            self.db_path = str((PROJECT_ROOT / env_path).resolve()) if not os.path.isabs(env_path) else env_path
        else:
            self.db_path = DEFAULT_SQLITE_PATH
        self._conn: Optional[Any] = None
        self._lock = asyncio.Lock()

    @property
    def engine_type(self) -> str:
        return "sqlite"

    @property
    def connection(self) -> Any:
        if self._conn is None:
            raise RuntimeError("SqliteDatabaseManager is not initialized. Call initialize() first.")
        return self._conn

    async def initialize(self) -> None:
        import aiosqlite

        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(db_dir, exist_ok=True)

        logger.info(f"Connecting to SQLite database at {self.db_path}...")
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row

        # Configure WAL mode, 5-second busy timeout, and foreign key cascades
        await self._conn.execute("PRAGMA journal_mode = WAL;")
        await self._conn.execute("PRAGMA synchronous = NORMAL;")
        await self._conn.execute("PRAGMA busy_timeout = 5000;")
        await self._conn.execute("PRAGMA foreign_keys = ON;")
        await self._conn.commit()
        logger.info("SQLite database initialized successfully in WAL mode.")

    async def close(self) -> None:
        if self._conn is not None:
            try:
                # Flush WAL journal to database file before closing
                try:
                    await self._conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
                except Exception:
                    pass
                await self._conn.close()
                logger.info("SQLite connection closed.")
            except Exception as e:
                logger.warning(f"Error closing SQLite connection: {e}")
            finally:
                self._conn = None

    async def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        async with self._lock:
            conn = self.connection
            await conn.execute(query, params or {})
            await conn.commit()

    async def execute_in_tx(self, tx_conn: Any, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        await tx_conn.execute(query, params or {})

    async def fetch_all(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        async with self._lock:
            conn = self.connection
            async with conn.execute(query, params or {}) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def fetch_one(self, query: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        async with self._lock:
            conn = self.connection
            async with conn.execute(query, params or {}) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        async with self._lock:
            conn = self.connection
            try:
                yield conn
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise


class PostgresDatabaseManager(BaseDatabaseManager):
    """PostgreSQL implementation using psycopg_pool with AsyncConnectionPool."""

    def __init__(self, database_url: str):
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        self.database_url = database_url
        self._pool: Optional[Any] = None

    @property
    def engine_type(self) -> str:
        return "postgres"

    @property
    def pool(self) -> Any:
        if self._pool is None:
            raise RuntimeError("PostgresDatabaseManager is not initialized. Call initialize() first.")
        return self._pool

    def _convert_query(self, query: str) -> str:
        """Convert :named_param to %(named_param)s for psycopg."""
        return re.sub(r":([a-zA-Z0-9_]+)", r"%(\1)s", query)

    async def initialize(self) -> None:
        from psycopg_pool import AsyncConnectionPool
        from psycopg.rows import dict_row

        logger.info("Connecting to PostgreSQL connection pool...")
        self._pool = AsyncConnectionPool(
            conninfo=self.database_url,
            min_size=int(os.getenv("DB_POOL_MIN", "2")),
            max_size=int(os.getenv("DB_POOL_MAX", "10")),
            timeout=float(os.getenv("DB_POOL_TIMEOUT", "30.0")),
            kwargs={"row_factory": dict_row},
            open=False,
        )
        await self._pool.open()
        logger.info("PostgreSQL connection pool opened successfully.")

    async def close(self) -> None:
        if self._pool is not None:
            try:
                await self._pool.close()
                logger.info("PostgreSQL connection pool closed.")
            except Exception as e:
                logger.warning(f"Error closing PostgreSQL connection pool: {e}")
            finally:
                self._pool = None

    async def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        pg_query = self._convert_query(query)
        async with self.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(pg_query, params or {})

    async def execute_in_tx(self, tx_conn: Any, query: str, params: Optional[Dict[str, Any]] = None) -> None:
        pg_query = self._convert_query(query)
        await tx_conn.execute(pg_query, params or {})

    async def fetch_all(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        pg_query = self._convert_query(query)
        async with self.pool.connection() as conn:
            cursor = await conn.execute(pg_query, params or {})
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def fetch_one(self, query: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        pg_query = self._convert_query(query)
        async with self.pool.connection() as conn:
            cursor = await conn.execute(pg_query, params or {})
            row = await cursor.fetchone()
            return dict(row) if row else None

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        async with self.pool.connection() as conn:
            async with conn.transaction():
                yield conn


def create_database_manager() -> BaseDatabaseManager:
    """Instantiate appropriate database manager based on DATABASE_URL environment variable."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if db_url.startswith("postgres://") or db_url.startswith("postgresql://"):
        logger.info("Using PostgreSQL Database Manager based on DATABASE_URL.")
        return PostgresDatabaseManager(database_url=db_url)
    else:
        logger.info("Using SQLite Database Manager.")
        return SqliteDatabaseManager()


# Global singleton instance
db_manager: BaseDatabaseManager = create_database_manager()
