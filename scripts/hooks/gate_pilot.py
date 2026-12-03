#!/usr/bin/env python3
"""시범 통과 전에는 서브에이전트가 시범 학생 3명 외의 제출물에 접근하지 못하게 하는 훅
(PreToolUse, Read|Grep|Glob|Write|Edit).
허용: 시범 학생 3명의 원본·해제본·output/시범/<폴더명>. 플젝 폴더는 전부 차단.
통과 = _state.json 의 pilot_passed 가 true 이거나 pilot 이 "생략". 기록이 없으면 통과 전으로 본다."""
import json, os, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SUBS = {"ppt-analyst", "ppt-analyst-visual", "code-analyst", "scorer", "evidence-verifier"}
NFC = lambda s: unicodedata.normalize("NFC", s)
AREAS = (("input",), ("output", "_unzip"), ("output", "시범"))


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def gate_open(cohort_dir):
    try:
        st = json.loads((cohort_dir / "output" / "플젝 폴더" / "_state.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    return st.get("pilot_passed") is True or st.get("pilot") == "생략"


def pilot_names(cohort):
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
        v = cfg.get("pilot_students_" + cohort[:-1])
        return [NFC(n.strip()) for n in str(v).split(",") if n.strip()] if v else []
    except Exception:
        return []


def check(path):
    root = Path(NFC(str(ROOT)))
    p = Path(NFC(os.path.normpath(os.path.join(str(root), NFC(path)))))
    if p != root and root not in p.parents:
        return
    parts = p.relative_to(root).parts
    if not parts:  # 프로젝트 전체 검색
        if any(re.fullmatch(r"\d+기", NFC(d.name)) and (d / "output").exists() and not gate_open(d)
               for d in ROOT.iterdir()):
            block("시범 통과 전에는 프로젝트 전체를 검색할 수 없습니다. path에 맡은 작업 폴더를 지정하세요")
        return
    cohort = parts[0]
    if not re.fullmatch(r"\d+기", cohort) or gate_open(ROOT / cohort):
        return
    rest = parts[1:]
    if rest in ((), ("output",)):
        block(f"시범 통과 전에는 {cohort} 전체를 열 수 없습니다. 맡은 작업 폴더만 지정하세요")
    if rest[:2] == ("output", "플젝 폴더"):
        block(f"시범 통과 전({cohort})에는 플젝 폴더에 접근할 수 없습니다. 시범 작업 폴더를 쓰세요: {p}")
    names = pilot_names(cohort)
    for area in AREAS:
        if rest[:len(area)] == area:
            if any(n in part for n in names for part in rest[len(area):]):
                return
            block(f"시범 통과 전({cohort})에는 시범 학생 3명 외의 제출물에 접근할 수 없습니다: {p}")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if data.get("agent_type") not in SUBS:
        return
    ti = data.get("tool_input") or {}
    tool = data.get("tool_name", "")
    if tool in ("Grep", "Glob"):
        target = ti.get("path") or "."
        pat = ti.get("pattern", "") if tool == "Glob" else ""
        if os.path.isabs(pat):
            target = os.path.dirname(re.split(r"[*?\[{]", pat)[0]) if re.search(r"[*?\[{]", pat) else pat
        check(target)
    elif ti.get("file_path"):
        check(ti["file_path"])


main()
