#!/usr/bin/env python3
"""결과 JSON 검증 CLI. 사용: validate.py <파일...>. 통과 exit 0, 실패 exit 1."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from schemas import validate_file

bad = 0
for f in sys.argv[1:]:
    if not Path(f).exists():
        print(f"{f}: 파일 없음"); bad = 1; continue
    errs = validate_file(f)
    for e in errs:
        print(e)
    bad |= bool(errs)
    if not errs:
        print(f"{f}: 통과")
sys.exit(1 if bad else 0)
