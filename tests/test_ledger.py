import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ledger import LedgerError, TaskLedger, sanitize_for_group  # noqa: E402


class TestTaskLedgerRedlines(unittest.TestCase):
    def setUp(self):
        self.ledger = TaskLedger(":memory:")

    def test_zero_crosstalk_origin_binding(self):
        t1 = self.ledger.create_task("k1", "chat_A", "msg_101", "检查 UI 卡片 A")
        t2 = self.ledger.create_task("k2", "chat_B", "msg_202", "检查 UI 卡片 B")
        self.assertEqual((t1.chat_id, t1.message_id), ("chat_A", "msg_101"))
        self.assertEqual((t2.chat_id, t2.message_id), ("chat_B", "msg_202"))
        self.assertNotEqual(t1.task_id, t2.task_id)

    def test_idempotency_deduplication(self):
        t1 = self.ledger.create_task("evt_dup_1", "chat_A", "msg_1", "执行巡检")
        t2 = self.ledger.create_task("evt_dup_1", "chat_A", "msg_1", "执行巡检")
        self.assertFalse(t1.deduplicated)
        self.assertTrue(t2.deduplicated)
        self.assertEqual(t1.task_id, t2.task_id)

    def test_independent_verifier_required(self):
        t = self.ledger.create_task("k_ver", "chat_A", "msg_9", "跑评测")
        lease = self.ledger.claim(t.task_id, worker_id="mira-worker")
        self.ledger.submit_for_verify(t.task_id, lease, {"ok": True}, "done")
        with self.assertRaises(LedgerError) as ctx:
            self.ledger.verify(t.task_id, verifier_id="mira-worker", approved=True)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(ctx.exception.code, "independent_verifier_required")

        verified = self.ledger.verify(t.task_id, verifier_id="dot2-verifier", approved=True)
        self.assertEqual(verified.status, "Done")
        self.assertEqual(verified.verifier_id, "dot2-verifier")

    def test_group_sanitization(self):
        raw = "联系 user@example.com，key=sk-1234567890abcdef，路径 /Users/demo/secret.txt"
        out = sanitize_for_group(raw)
        self.assertNotIn("user@example.com", out)
        self.assertNotIn("sk-1234567890abcdef", out)
        self.assertNotIn("/Users/demo/secret.txt", out)


if __name__ == "__main__":
    unittest.main()
