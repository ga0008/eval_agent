#!/usr/bin/env python3
"""서브에이전트가 자기 단계 결과 파일만 쓰게 하는 훅 (PreToolUse, Write|Edit) — D40.
훅 입력의 agent_type = 서브에이전트 name (메인 대화에서는 없음)."""
import json, os, re, sys, unicodedata

OWNERS = {"ppt_features.json": {"ppt-analyst", "ppt-analyst-visual"},
          "code_findings.json": {"code-analyst"},
          "score.json": {"scorer"},
          "verify.json": {"evidence-verifier"}}
SUBS = {"ppt-analyst", "ppt-analyst-visual", "code-analyst", "scorer", "evidence-verifier"}

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
fp = (data.get("tool_input") or {}).get("file_path")
if not fp:
    sys.exit(0)
name = os.path.basename(fp)
agent = data.get("agent_type")
if name in OWNERS and re.search(r"/output/(플젝 폴더/|시범/[^/]+/작업/)", unicodedata.normalize("NFC", os.path.abspath(fp))):
    if agent not in OWNERS[name]:
        print(f"{name}은 {', '.join(sorted(OWNERS[name]))}만 쓸 수 있습니다", file=sys.stderr)
        sys.exit(2)
elif agent in SUBS:
    print(f"{agent}는 자기 단계 결과 파일만 쓸 수 있습니다: {fp}", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
