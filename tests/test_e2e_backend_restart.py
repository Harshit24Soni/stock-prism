import os
import sys
import time
import socket
import tempfile
import shutil
import unittest
import subprocess
import uuid
import hashlib
import requests

PYTHON_EXE = sys.executable


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_server(url: str, timeout: float = 15.0) -> bool:
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(url, timeout=1.0)
            if r.status_code == 200:
                return True
        except Exception:
            time.sleep(0.3)
    return False


class TestE2EBackendProcessRestart(unittest.TestCase):
    """
    End-to-end validation of durable backend process restarts.
    Launches actual 'python main.py' operating system processes, executes multi-turn
    conversations across hard process termination, and validates conversation recovery.
    """

    def setUp(self):
        self.port = get_free_port()
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, f"e2e_restart_{uuid.uuid4().hex[:8]}.db")
        self.token = hashlib.sha256(str(uuid.uuid4()).encode()).hexdigest()
        self.env = os.environ.copy()
        self.env["PORT"] = str(self.port)
        self.env["SQLITE_DB_PATH"] = self.db_path
        self.env["PYTHONUNBUFFERED"] = "1"
        self.proc = None

    def tearDown(self):
        if self.proc is not None:
            self._kill_process(self.proc)
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _start_backend(self) -> subprocess.Popen:
        proc = subprocess.Popen(
            [PYTHON_EXE, "main.py"],
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        ready = wait_for_server(f"http://127.0.0.1:{self.port}/health", timeout=20.0)
        self.assertTrue(ready, "Backend server failed to start within timeout.")
        return proc

    def _kill_process(self, proc: subprocess.Popen):
        try:
            if proc.stdout:
                proc.stdout.close()
            proc.kill()
            proc.wait(timeout=5.0)
        except Exception:
            pass

        # Wait until server is no longer responding
        start = time.time()
        while time.time() - start < 5.0:
            try:
                requests.get(f"http://127.0.0.1:{self.port}/health", timeout=0.5)
                time.sleep(0.3)
            except Exception:
                break

    def test_live_backend_restart_and_conversation_persistence(self):
        headers = {
            "Content-Type": "application/json",
            "X-Session-Token": self.token,
        }
        thread_id = f"th_e2e_{uuid.uuid4().hex[:12]}"

        # ---------------------------------------------------------
        # STEP 1: Launch Process 1 & Send Turn 1
        # ---------------------------------------------------------
        self.proc = self._start_backend()

        payload = {
            "threadId": thread_id,
            "prompt": {
                "id": f"msg_u_{uuid.uuid4().hex[:8]}",
                "role": "user",
                "content": "<content thesys=\"true\">What is the ticker for Reliance Industries?</content>",
            },
            "responseId": f"msg_a_{uuid.uuid4().hex[:8]}",
        }

        chat_url = f"http://127.0.0.1:{self.port}/api/chat"
        res1 = requests.post(chat_url, json=payload, headers=headers, stream=True, timeout=30.0)
        self.assertEqual(res1.status_code, 200)

        # Consume the stream
        body1 = "".join([chunk.decode("utf-8") for chunk in res1.iter_content(chunk_size=512) if chunk])
        self.assertTrue(len(body1) > 0, "Expected non-empty streaming response from Turn 1.")
        self.assertIn("<custommarkdown>", body1)

        # Allow finalization write
        time.sleep(1.0)

        # Verify thread exists in list
        threads_url = f"http://127.0.0.1:{self.port}/api/threads"
        res_list1 = requests.get(threads_url, headers=headers, timeout=5.0)
        self.assertEqual(res_list1.status_code, 200)
        threads1 = res_list1.json().get("threads", [])
        self.assertEqual(len(threads1), 1)
        self.assertEqual(threads1[0]["id"], thread_id)
        self.assertEqual(threads1[0]["message_count"], 2)

        # ---------------------------------------------------------
        # STEP 2: Kill the actual running backend OS process
        # ---------------------------------------------------------
        self._kill_process(self.proc)
        self.proc = None
        time.sleep(1.0)

        # ---------------------------------------------------------
        # STEP 3: Launch Process 2 on the SAME Database File
        # ---------------------------------------------------------
        self.proc = self._start_backend()

        # Query threads list after restart
        res_list2 = requests.get(threads_url, headers=headers, timeout=5.0)
        self.assertEqual(res_list2.status_code, 200)
        threads2 = res_list2.json().get("threads", [])
        self.assertEqual(len(threads2), 1)
        self.assertEqual(threads2[0]["id"], thread_id)
        # Message count must remain exactly 2
        self.assertEqual(threads2[0]["message_count"], 2)

        # Fetch thread details
        detail_url = f"http://127.0.0.1:{self.port}/api/threads/{thread_id}"
        res_detail = requests.get(detail_url, headers=headers, timeout=5.0)
        self.assertEqual(res_detail.status_code, 200)
        detail_data = res_detail.json()
        messages = detail_data.get("messages", [])
        self.assertEqual(len(messages), 2)

        user_msg = messages[0]
        asst_msg = messages[1]

        self.assertEqual(user_msg["role"], "user")
        self.assertIn("What is the ticker for Reliance Industries?", user_msg["content"])
        self.assertEqual(user_msg["status"], "completed")

        self.assertEqual(asst_msg["role"], "assistant")
        self.assertTrue(asst_msg["content"].startswith("<custommarkdown>"))
        self.assertTrue(asst_msg["content"].endswith("</custommarkdown>"))
        self.assertEqual(asst_msg["status"], "completed")

        # ---------------------------------------------------------
        # STEP 4: Send Turn 2 on the restarted server in same thread
        # ---------------------------------------------------------
        payload_t2 = {
            "threadId": thread_id,
            "prompt": {
                "id": f"msg_u_{uuid.uuid4().hex[:8]}",
                "role": "user",
                "content": "<content thesys=\"true\">Thank you. What is its market sector?</content>",
            },
            "responseId": f"msg_a_{uuid.uuid4().hex[:8]}",
        }

        res2 = requests.post(chat_url, json=payload_t2, headers=headers, stream=True, timeout=30.0)
        self.assertEqual(res2.status_code, 200)
        body2 = "".join([chunk.decode("utf-8") for chunk in res2.iter_content(chunk_size=512) if chunk])
        self.assertTrue(len(body2) > 0)

        # Allow finalization write
        time.sleep(1.0)

        # Verify thread now has exactly 4 messages
        res_detail2 = requests.get(detail_url, headers=headers, timeout=5.0)
        self.assertEqual(res_detail2.status_code, 200)
        messages_t2 = res_detail2.json().get("messages", [])
        self.assertEqual(len(messages_t2), 4)

        # Clean shutdown
        self._kill_process(self.proc)
        self.proc = None


if __name__ == "__main__":
    unittest.main()
