#!/usr/bin/env python3
"""N기/input 아래 쓰기 차단 훅 (PreToolUse)."""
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
for i, part in enumerate(parts):
    if part == "input" and i > 0 and re.match(r"^\d+기$", parts[i - 1]):
        print(f"원본 폴더(N기/input)는 수정할 수 없습니다: {p}", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
