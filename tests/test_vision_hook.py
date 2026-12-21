import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vision_hook import build_evidence, format_evidence_summary  # noqa: E402


class TestVisionHook(unittest.TestCase):
    def test_pass_case(self):
        ev = build_evidence("t1", {"truncated": False, "overlap": False, "has_error_badge": False, "reason": "ok"})
        self.assertTrue(ev["passed"])
        self.assertIn("[PASS]", format_evidence_summary(ev))

    def test_fail_case(self):
        ev = build_evidence("t2", {"truncated": True, "overlap": False, "has_error_badge": False, "reason": "clipped"})
        self.assertFalse(ev["passed"])
        self.assertIn("[NEEDS_REVIEW]", format_evidence_summary(ev))


if __name__ == "__main__":
    unittest.main()
