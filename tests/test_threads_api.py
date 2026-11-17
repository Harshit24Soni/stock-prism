import os
import shutil
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk
from main import app
from StockPrism.storage.database import SqliteDatabaseManager, db_manager
from StockPrism.storage.migrator import run_migrations
from StockPrism.storage.checkpointer import init_checkpointer, close_checkpointer


class TestThreadsAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Create a clean temp database for API tests
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_api_threads.db")
        
        # Point global db_manager to test db
        self.orig_manager = db_manager
        self.test_manager = SqliteDatabaseManager(db_path=self.db_path)
        await self.test_manager.initialize()
        await run_migrations(self.test_manager)
        await init_checkpointer(self.test_manager)

        # Patch db_manager in threads and main
        self.patcher1 = patch("StockPrism.api.threads.db_manager", self.test_manager)
        self.patcher2 = patch("main.db_manager", self.test_manager)
        self.patcher1.start()
        self.patcher2.start()

        self.client = TestClient(app)
        self.token_a = "a" * 64
        self.token_b = "b" * 64

    async def asyncTearDown(self):
        self.patcher1.stop()
        self.patcher2.stop()
        await close_checkpointer()
        await self.test_manager.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_unauthorized_when_missing_or_invalid_token(self):
        """Endpoints under /api/threads require a valid 64-character hex token."""
        # Missing token
        res = self.client.get("/api/threads")
        self.assertEqual(res.status_code, 401)

        # Invalid token (not 64 chars hex)
        res = self.client.get("/api/threads", headers={"X-Session-Token": "invalid_token"})
        self.assertEqual(res.status_code, 401)

    def test_thread_crud_and_session_isolation(self):
        """Create, list, retrieve, update, and delete thread with session isolation."""
        headers_a = {"X-Session-Token": self.token_a}
        headers_b = {"X-Session-Token": self.token_b}

        # 1. User A creates a thread
        res = self.client.post(
            "/api/threads",
            json={"id": "th_a1", "title": "AAPL Analysis"},
            headers=headers_a,
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["id"], "th_a1")
        self.assertEqual(data["title"], "AAPL Analysis")

        # 2. User A can see the thread in list
        res = self.client.get("/api/threads", headers=headers_a)
        self.assertEqual(res.status_code, 200)
        threads = res.json()["threads"]
        self.assertEqual(len(threads), 1)
        self.assertEqual(threads[0]["id"], "th_a1")

        # 3. User B cannot see User A's thread
        res = self.client.get("/api/threads", headers=headers_b)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.json()["threads"]), 0)

        # 4. User B cannot get detail of User A's thread
        res = self.client.get("/api/threads/th_a1", headers=headers_b)
        self.assertEqual(res.status_code, 404)

        # 5. User A can get detail
        res = self.client.get("/api/threads/th_a1", headers=headers_a)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["thread_id"], "th_a1")

        # 6. User A renames the thread
        res = self.client.patch(
            "/api/threads/th_a1",
            json={"title": "Apple Deep Dive"},
            headers=headers_a,
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["title"], "Apple Deep Dive")

        # 7. User B cannot rename User A's thread
        res = self.client.patch(
            "/api/threads/th_a1",
            json={"title": "Hacked"},
            headers=headers_b,
        )
        self.assertEqual(res.status_code, 404)

        # 8. User A deletes the thread
        res = self.client.delete("/api/threads/th_a1", headers=headers_a)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["success"])

        # 9. Verify thread is gone
        res = self.client.get("/api/threads/th_a1", headers=headers_a)
        self.assertEqual(res.status_code, 404)

    @patch("main.is_agent_configured", return_value=True)
    def test_chat_persistence_and_retrieval(self, mock_is_configured):
        """Verify chat stream records messages in DB and GET /api/threads/{id} restores them."""
        async def mock_astream(*args, **kwargs):
            yield AIMessageChunk(content="Apple market cap is $3.5T"), None

        headers = {"X-Session-Token": self.token_a}
        with patch("main.agent.astream", side_effect=mock_astream):
            payload = {
                "prompt": {"content": "What is AAPL market cap?", "id": "msg_u1", "role": "user"},
                "threadId": "th_chat_persist",
                "responseId": "resp_a1",
            }
            res = self.client.post("/api/chat", json=payload, headers=headers)
            self.assertEqual(res.status_code, 200)
            self.assertIn("Apple market cap is $3.5T", res.text)

        # Now fetch thread details via /api/threads/th_chat_persist
        res = self.client.get("/api/threads/th_chat_persist", headers=headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["thread_id"], "th_chat_persist")
        messages = data["messages"]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[0]["content"], "What is AAPL market cap?")
        self.assertEqual(messages[1]["role"], "assistant")
        self.assertEqual(messages[1]["content"], "<custommarkdown>Apple market cap is $3.5T</custommarkdown>")
        self.assertEqual(messages[1]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
