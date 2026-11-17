import os
import shutil
import tempfile
import unittest
from StockPrism.storage.database import SqliteDatabaseManager
from StockPrism.storage.migrator import run_migrations
from StockPrism.storage.repository import StorageRepository
from StockPrism.storage.checkpointer import init_checkpointer, close_checkpointer, delete_thread_checkpoints


class TestStorageFoundation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Create a temporary directory for test database
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_stock_prism.db")
        self.manager = SqliteDatabaseManager(db_path=self.db_path)
        await self.manager.initialize()
        await run_migrations(self.manager)
        self.repo = StorageRepository(self.manager)
        self.checkpointer = await init_checkpointer(self.manager)

    async def asyncTearDown(self):
        await close_checkpointer()
        await self.manager.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    async def test_migration_and_tables(self):
        """Verify that tables and indexes are created properly."""
        rows = await self.manager.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")
        table_names = {r["name"] for r in rows}
        self.assertIn("schema_migrations", table_names)
        self.assertIn("threads", table_names)
        self.assertIn("messages", table_names)
        self.assertIn("checkpoints", table_names)

    async def test_thread_crud_and_isolation(self):
        """Verify thread creation, listing, updating, and session isolation."""
        session_a = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        session_b = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

        # Session A creates a thread
        t1 = await self.repo.create_thread("t_1", session_a, "Apple Analysis")
        self.assertEqual(t1.id, "t_1")
        self.assertEqual(t1.title, "Apple Analysis")

        # Session A can see the thread
        t1_fetch = await self.repo.get_thread("t_1", session_a)
        self.assertIsNotNone(t1_fetch)
        self.assertEqual(t1_fetch.title, "Apple Analysis")

        # Session B CANNOT see Session A's thread (Isolation)
        t1_isolated = await self.repo.get_thread("t_1", session_b)
        self.assertIsNone(t1_isolated)

        threads_b = await self.repo.list_threads(session_b)
        self.assertEqual(len(threads_b), 0)

        threads_a = await self.repo.list_threads(session_a)
        self.assertEqual(len(threads_a), 1)

        # Update title
        updated = await self.repo.update_thread_title("t_1", session_a, "AAPL Deep Dive")
        self.assertTrue(updated)
        t1_renamed = await self.repo.get_thread("t_1", session_a)
        self.assertEqual(t1_renamed.title, "AAPL Deep Dive")

        # Session B cannot rename Session A's thread
        not_updated = await self.repo.update_thread_title("t_1", session_b, "Hacked")
        self.assertFalse(not_updated)

    async def test_messages_and_cascade_delete(self):
        """Verify message creation, updates, and cascading deletion on thread delete."""
        session_a = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        await self.repo.create_thread("t_2", session_a, "MSFT Analysis")

        # Add user message
        m1 = await self.repo.create_message(
            message_id="m_1",
            thread_id="t_2",
            role="user",
            content="What is MSFT's cloud revenue?",
            status="completed",
        )
        self.assertEqual(m1.id, "m_1")

        # Add assistant message with streaming status
        m2 = await self.repo.create_message(
            message_id="m_2",
            thread_id="t_2",
            role="assistant",
            content="",
            status="streaming",
        )
        self.assertEqual(m2.status, "streaming")

        # Finalize assistant message
        await self.repo.update_message(
            message_id="m_2",
            content="<custommarkdown>Cloud revenue grew 22%</custommarkdown>",
            status="completed",
        )

        messages = await self.repo.get_messages("t_2")
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1]["status"], "completed")
        self.assertEqual(messages[1]["content"], "<custommarkdown>Cloud revenue grew 22%</custommarkdown>")

        # Delete thread and verify cascade deletion of messages
        deleted = await self.repo.delete_thread("t_2", session_a)
        self.assertTrue(deleted)

        remaining_messages = await self.repo.get_messages("t_2")
        self.assertEqual(len(remaining_messages), 0)

    async def test_checkpointer_integration(self):
        """Verify checkpointer checkpoint creation and adelete_thread."""
        thread_id = "t_check_1"
        config = {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}
        checkpoint = {
            "v": 1,
            "id": "cp_1",
            "ts": "2026-11-17T00:00:00Z",
            "channel_values": {"messages": ["test"]},
            "channel_versions": {"messages": 1},
            "versions_seen": {},
        }
        metadata = {"source": "input", "step": 1, "writes": {}}

        # Store checkpoint
        saved_config = await self.checkpointer.aput(config, checkpoint, metadata, {})
        self.assertIsNotNone(saved_config)

        # Retrieve checkpoint
        loaded = await self.checkpointer.aget(config)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["channel_values"]["messages"], ["test"])

        # Delete checkpoints for thread
        await delete_thread_checkpoints(thread_id)
        deleted_loaded = await self.checkpointer.aget(config)
        self.assertIsNone(deleted_loaded)


if __name__ == "__main__":
    unittest.main()
