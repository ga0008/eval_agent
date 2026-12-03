#!/usr/bin/env python3
"""구축 규칙(.claude/dev.md)을 메인 대화에 넣는 훅 (SessionStart: 시작, 재개, /clear, 압축 후) — D45.
SessionStart는 메인 세션에서만 실행되므로 채점 서브에이전트에는 들어가지 않는다."""
import json
from pathlib import Path

p = Path(__file__).resolve().parent.parent.parent / ".claude" / "dev.md"
try:
    text = p.read_text(encoding="utf-8")
except Exception:
    text = ""
if text:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}, ensure_ascii=False))
