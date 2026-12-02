#!/usr/bin/env python3
"""_state.json 읽기·쓰기. 사용: state.py <기수> <show|set|archive|clear|pilot-pass|pilot-skip> [옵션]"""
import argparse, json, shutil, sys, unicodedata
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGES = ["ppt", "code", "score", "verify", "finalize"]
FILES = {"ppt": ["ppt_features.json", "code_findings.json", "score.json", "verify.json"],
         "code": ["code_findings.json", "score.json", "verify.json"],
         "score": ["score.json", "verify.json"],
         "verify": ["verify.json"], "finalize": []}


def pilot_problems(cohort, work):
    """시범 학생 3명의 단계별 결과가 모두 있고 형식 검사를 통과하는지 확인."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from schemas import validate_file
    from check_config import load, pilot
    NFC = lambda s: unicodedata.normalize("NFC", s)
    names = pilot(load()[0], cohort)
    if len(names) != 3:
        return ["config.yaml에 시범 학생 3명이 없습니다"]
    out = []
    for i, n in enumerate(names, 1):
        folders = [d for d in work.iterdir() if d.is_dir() and NFC(n) in NFC(d.name)] if work.exists() else []
        if not folders:
            out.append(f"시범{i}: 작업 폴더 없음")
        for d in folders:
            for f in ("ppt_features.json", "code_findings.json", "score.json"):
                if not (d / f).exists():
                    out.append(f"시범{i}: {f} 없음")
                elif validate_file(d / f):
                    out.append(f"시범{i}: {f} 형식 검사 실패")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cohort"); ap.add_argument("cmd", choices=["show", "set", "archive", "clear", "pilot-pass", "pilot-skip"])
    ap.add_argument("--round"); ap.add_argument("--pilot", choices=["필수", "선택", "생략"])
    ap.add_argument("--restart", choices=STAGES); ap.add_argument("--pending-regrade", action="store_true")
    a = ap.parse_args()
    work = ROOT / a.cohort / "output" / "플젝 폴더"
    sf = work / "_state.json"
    st = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    if a.cmd == "show":
        print(json.dumps(st, ensure_ascii=False, indent=2)); return
    if a.cmd == "set":
        st.update({"round": a.round, "pilot": a.pilot, "restart_stage": a.restart,
                   "pending_regrade": a.pending_regrade, "pilot_passed": False, "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    elif a.cmd == "pilot-pass":
        problems = pilot_problems(a.cohort, work)
        if problems:
            print("시범 통과로 기록할 수 없습니다:\n" + "\n".join(problems)); sys.exit(1)
        st.update({"pilot_passed": True, "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    elif a.cmd == "pilot-skip":
        st.update({"pilot": "생략", "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    elif a.cmd == "clear":
        st["pending_regrade"] = False
        st["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    elif a.cmd == "archive":
        stage = st.get("restart_stage"); rnd = st.get("round", "R?")
        if not stage:
            print("restart_stage 없음"); return
        for d in work.iterdir():
            if not d.is_dir():
                continue
            names = list(FILES[stage])
            dest = d / "_이전" / rnd
            moved = []
            for n in names:
                if (d / n).exists():
                    dest.mkdir(parents=True, exist_ok=True); shutil.move(str(d / n), str(dest / n)); moved.append(n)
            if stage == "ppt":
                for n in ["ppt", "callgraph.json", "code_index.json"]:
                    if (d / n).exists():
                        dest.mkdir(parents=True, exist_ok=True); shutil.move(str(d / n), str(dest / n)); moved.append(n)
        vt = work / "_verify_targets.json"
        if stage in ("verify", "score", "code", "ppt") and vt.exists():
            vt.unlink()
        print(f"archive 완료 (시작 단계: {stage})"); return
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(st, ensure_ascii=False))


if __name__ == "__main__":
    main()
