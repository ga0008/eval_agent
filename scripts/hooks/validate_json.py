#!/usr/bin/env python3
"""결과 JSON 형식 검사 훅 (PostToolUse, Write)."""
import json, os, re, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from schemas import SCHEMAS, validate_file

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
fp = (data.get("tool_input") or {}).get("file_path")
if not fp:
    sys.exit(0)
p = unicodedata.normalize("NFC", os.path.abspath(fp))
if os.path.basename(p) not in SCHEMAS or not re.search(r"/output/(플젝 폴더/|시범/[^/]+/작업/)", p):
    sys.exit(0)
errs = validate_file(p)
if errs:
    print("\n".join(errs), file=sys.stderr)
    sys.exit(2)
sys.exit(0)
