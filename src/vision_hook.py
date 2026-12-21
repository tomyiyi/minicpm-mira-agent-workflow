#!/usr/bin/env python3
"""按需视觉验收钩子：将 MiniCPM-V 检查结果转为 Task Ledger 证据包。"""
from __future__ import annotations

import json


def build_evidence(task_id: str, check_result: dict, model: str = "MiniCPM-V-4.7-35B-A3B") -> dict:
    passed = not (check_result.get("truncated") or check_result.get("overlap") or check_result.get("has_error_badge"))
    return {
        "task_id": task_id,
        "model": model,
        "passed": passed,
        "checks": {
            "truncated": bool(check_result.get("truncated", False)),
            "overlap": bool(check_result.get("overlap", False)),
            "has_error_badge": bool(check_result.get("has_error_badge", False)),
        },
        "reason": str(check_result.get("reason", ""))[:80],
    }


def format_evidence_summary(ev: dict) -> str:
    flag = "PASS" if ev.get("passed") else "NEEDS_REVIEW"
    return f"[{flag}] model={ev.get('model')} task={ev.get('task_id')} checks={json.dumps(ev.get('checks'), ensure_ascii=False)}"
