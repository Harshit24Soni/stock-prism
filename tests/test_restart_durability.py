import os
import shutil
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk
from main import app
from StockPrism.storage.database import SqliteDatabaseManager
from StockPrism.storage.migrator import run_migrations
from StockPrism.storage.checkpointer import init_checkpointer, close_checkpointer
from StockPrism.storage.repository import StorageRepository


class TestRestartDurabilityAndRecovery(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "durable_restart_test.db")
        self.token = "f" * 64

    async def asyncTearDown(self):
        await close_checkpointer()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch("main.is_agent_configured", return_value=True)
    async def test_backend_restart_durability(self, mock_is_configured):
        """
        Simulate backend restart:
        Turn 1: send prompt and receive analysis.
        Shutdown: close database and checkpointer.
        Restart: open new manager on same file and verify conversation restored.
        """
        headers = {"X-Session-Token": self.token}

        # --- INSTANCE 1: RUN FIRST TURN ---
        manager1 = SqliteDatabaseManager(db_path=self.db_path)
        await manager1.initialize()
        await run_migrations(manager1)
        checkpointer1 = await init_checkpointer(manager1)

        with patch("StockPrism.api.threads.db_manager", manager1), \
             patch("main.db_manager", manager1):

            client1 = TestClient(app)

            async def mock_astream(*args, **kwargs):
                yield AIMessageChunk(content="Reliance Q3 EBITDA grew 14%"), None

            with patch("main.agent.astream", side_effect=mock_astream):
                payload = {
                    "prompt": {"content": "Analyze Reliance Q3 earnings", "id": "msg_u_restart", "role": "user"},
                    "threadId": "th_durable_restart",
                    "responseId": "resp_a_restart",
                }
                res = client1.post("/api/chat", json=payload, headers=headers)
                self.assertEqual(res.status_code, 200)
                self.assertIn("Reliance Q3 EBITDA grew 14%", res.text)

        # --- SHUTDOWN SIMULATION ---
        await close_checkpointer()
        await manager1.close()

        # --- INSTANCE 2: RESTART ON SAME DATABASE FILE ---
        manager2 = SqliteDatabaseManager(db_path=self.db_path)
        await manager2.initialize()
        await run_migrations(manager2)
        checkpointer2 = await init_checkpointer(manager2)

        with patch("StockPrism.api.threads.db_manager", manager2), \
             patch("main.db_manager", manager2):

            client2 = TestClient(app)
            # Retrieve thread details after restart
            res = client2.get("/api/threads/th_durable_restart", headers=headers)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["thread_id"], "th_durable_restart")
            messages = data["messages"]
            self.assertEqual(len(messages), 2)
            self.assertEqual(messages[0]["content"], "Analyze Reliance Q3 earnings")
            self.assertIn("Reliance Q3 EBITDA grew 14%", messages[1]["content"])
            self.assertEqual(messages[1]["status"], "completed")

        await close_checkpointer()
        await manager2.close()

    async def test_interruption_recovery_status(self):
        """Verify that interrupted stream saves partial response with status='interrupted'."""
        manager = SqliteDatabaseManager(db_path=self.db_path)
        await manager.initialize()
        await run_migrations(manager)
        repo = StorageRepository(manager)

        session_hash = "f" * 64
        await repo.create_thread("th_interrupted_test", session_hash, "Interrupted Analysis")

        # Simulate initial streaming message
        await repo.create_message(
            message_id="msg_asst_partial",
            thread_id="th_interrupted_test",
            role="assistant",
            content="",
            status="streaming",
        )

        # Update with interrupted content and closed XML tag
        interrupted_content = "<custommarkdown>Partial data collected\n\n*(Analysis stopped)*</custommarkdown>"
        await repo.update_message(
            message_id="msg_asst_partial",
            content=interrupted_content,
            status="interrupted",
        )

        messages = await repo.get_messages("th_interrupted_test")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["status"], "interrupted")
        self.assertTrue(messages[0]["content"].startswith("<custommarkdown>"))
        self.assertTrue(messages[0]["content"].endswith("</custommarkdown>"))

        await manager.close()


if __name__ == "__main__":
    unittest.main()
