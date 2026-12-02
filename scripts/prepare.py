#!/usr/bin/env python3
"""전원 준비: zip 해제 → 분류 → PPT 추출 → 코드 인덱스 → 행 매칭. 사용: prepare.py <기수>"""
import json, shutil, subprocess, sys, unicodedata, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv/bin/python")
SKIP = {"__MACOSX", ".DS_Store", "__pycache__", ".git", ".venv", "venv", "node_modules"}
NFC = lambda s: unicodedata.normalize("NFC", s)


def fix_name(info):
    n = info.filename
    if not (info.flag_bits & 0x800):
        try:
            n = n.encode("cp437").decode("cp949")
        except Exception:
            try:
                n = n.encode("cp437").decode("utf-8")
            except Exception:
                pass
    return NFC(n)


def extract(zpath, dest, depth=0):
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = fix_name(info)
            parts = Path(name).parts
            if not parts or set(parts) & SKIP or name.endswith("/"):
                continue
            out = dest / name
            if not str(out.resolve()).startswith(str(dest.resolve())):
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as s, open(out, "wb") as t:
                shutil.copyfileobj(s, t)
            if out.suffix.lower() == ".zip" and depth < 8:  # 중첩 zip: 같은 위치에 재귀로 풀고, 풀린 zip은 삭제
                sub = out.with_suffix("")
                try:
                    extract(out, sub, depth + 1)
                    out.unlink()
                except Exception:
                    pass
    # 최상위 폴더 하나로 감싸진 경우 루트로 올림
    if depth == 0:
        kids = [k for k in dest.iterdir()]
        if len(kids) == 1 and kids[0].is_dir():
            inner = kids[0]
            for k in list(inner.iterdir()):
                shutil.move(str(k), str(dest / k.name))
            inner.rmdir()


def find_zips(inp):
    return sorted(p for p in inp.rglob("*.zip") if not (set(p.parts) & SKIP))


def classify(src):
    pptx = [p for p in src.rglob("*.pptx") if not p.name.startswith("~$") and not (set(p.parts) & SKIP)]
    readme = [str(p.relative_to(src)) for p in src.rglob("*") if p.name.lower() == "readme.md"]
    code = [p for p in src.rglob("*.py") if not (set(p.relative_to(src).parts) & SKIP) and "site-packages" not in p.parts]
    other = [{"path": str(p.relative_to(src)), "size": p.stat().st_size} for p in src.rglob("*")
             if p.is_file() and p.suffix.lower() not in (".py", ".pptx", ".zip") and p.name.lower() != "readme.md"
             and not (set(p.relative_to(src).parts) & SKIP)]
    lines = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in code)
    return pptx, readme, code, other, lines


def process(work, folder, targets, excluded, queue):
    """src가 이미 풀려 있는 작업 폴더 하나를 분류·추출·인덱스."""
    d = work / folder
    pptx, readme, code, other, lines = classify(d / "src")
    if len(pptx) > 1:  # 프로젝트 2개 이상 제출: 프로젝트별 변형 폴더로 나눠 각각 채점 (finalize가 높은 점수 선택)
        for px in pptx:
            name = f"{folder}__{NFC(px.stem)}"
            vd = work / name
            if vd.exists():
                shutil.rmtree(vd)
            shutil.copytree(px.parent, vd / "src")
            (vd / "group.json").write_text(json.dumps({"group": folder}, ensure_ascii=False), encoding="utf-8")
            queue.append(name)
        shutil.rmtree(d)
        return
    if len(pptx) != 1:
        excluded.append({"folder": folder, "reason": f"PPT 파일 수 이상: {len(pptx)}개"})
        (d / "manifest.json").write_text(json.dumps({"pptx": []}, ensure_ascii=False), encoding="utf-8")
        return
    man = {"pptx": str(pptx[0].relative_to(d / "src")), "readme": readme,
           "code": [str(p.relative_to(d / "src")) for p in code], "other": other, "code_lines": lines}
    try:
        r = subprocess.run([PY, str(ROOT / "scripts/extract_ppt.py"), str(pptx[0]), str(d / "ppt")], capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-300:])
        info = json.loads(r.stdout.strip().splitlines()[-1])
        man.update(ppt_slides=info["slides"], ppt_chars=info["chars"], ppt_need_render=info["need_render"], ppt_rendered=info["rendered"])
    except Exception as e:
        excluded.append({"folder": folder, "reason": f"PPT 추출 실패: {e}"})
        (d / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
        return
    (d / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    r = subprocess.run([PY, str(ROOT / "scripts/index_code.py"), str(d / "src"), str(d)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        excluded.append({"folder": folder, "reason": f"코드 인덱스 실패: {r.stderr[-300:]}"}); return
    targets.append(folder)


def main(cohort):
    base = ROOT / cohort
    inp, work = base / "input", base / "output" / "작업"
    work.mkdir(parents=True, exist_ok=True)
    targets, excluded, queue = [], [], []
    for z in find_zips(inp):
        folder = NFC(z.stem)
        d = work / folder
        if (d / "manifest.json").exists() and (d / "code_index.json").exists() and (d / "ppt" / "slides.md").exists():
            targets.append(folder); continue
        if (work / f"_group_{folder}.json").exists():  # 다중 프로젝트로 이미 분리됨
            names = json.loads((work / f"_group_{folder}.json").read_text(encoding="utf-8"))
            if all((work / n / "code_index.json").exists() for n in names):
                targets += names; continue
        try:
            if (d / "src").exists():
                shutil.rmtree(d / "src")
            (d / "src").mkdir(parents=True, exist_ok=True)
            extract(z, d / "src")  # 중첩 zip은 재귀로 모두 해제
        except Exception as e:
            excluded.append({"folder": folder, "reason": f"zip 해제 실패: {e}"}); continue
        q = []
        process(work, folder, targets, excluded, q)
        if q:
            (work / f"_group_{folder}.json").write_text(json.dumps(q, ensure_ascii=False), encoding="utf-8")
        for name in q:
            process(work, name, targets, excluded, [])
    subprocess.run([PY, str(ROOT / "scripts/match_rows.py"), cohort], check=True)
    final_t, unmatched = [], []
    for f in targets:
        m = json.loads((work / f / "match.json").read_text(encoding="utf-8"))
        (final_t if m["status"] in ("matched", "needs_topic_check") else unmatched).append((f, m))
    summary = {"targets": [f for f, _ in final_t],
               "needs_topic_check": [f for f, m in final_t if m["status"] == "needs_topic_check"],
               "excluded": excluded + [{"folder": f, "reason": m.get("reason")} for f, m in unmatched]}
    (work / "_prepare.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"대상 {len(summary['targets'])}명 (동명이인 확인 필요 {len(summary['needs_topic_check'])}), 제외 {len(summary['excluded'])}")
    for e in summary["excluded"]:
        print(f"  제외: {e['folder']} — {e['reason']}")


if __name__ == "__main__":
    main(sys.argv[1])
