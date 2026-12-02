#!/usr/bin/env python3
"""학생 README 읽기 차단 훅 (PreToolUse, Read) — 채점 원칙 2, D40."""
import json, os, re, sys, unicodedata

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
fp = (data.get("tool_input") or {}).get("file_path")
if not fp:
    sys.exit(0)
p = unicodedata.normalize("NFC", os.path.abspath(fp))
parts = p.split(os.sep)
if any(re.match(r"^\d+기$", x) for x in parts) and parts[-1].lower().startswith("readme"):
    print(f"README는 채점에 쓰지 않습니다(채점 원칙 2): {p}", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
