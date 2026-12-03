#!/usr/bin/env python3
"""준비: 제출물 풀기(중첩 zip·폴더) → 프로젝트 나누기 → 분류 → PPT 추출 → 코드 인덱스 → 행 매칭.
압축 풀기는 항상 전원. 시범 통과 전에는 추출 이후를 시범 학생 3명만 하고 결과를 output/시범/<폴더명>/작업/ 에 둔다.
통과(또는 생략) 후에는 시범 학생을 포함한 전원을 output/플젝 폴더/ 에 새로 만든다(D43).
사용: prepare.py <기수> [--all-for-selection]   (plan.md 5.1, D38~D40, D43)"""
import json, shutil, subprocess, sys, unicodedata, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from paths import pilot_root, project_dirs
PY = str(ROOT / ".venv/bin/python")
SKIP = {"__MACOSX", ".DS_Store", "__pycache__", ".git", ".venv", "venv", "node_modules"}
OTHER_ARCH = (".7z", ".rar", ".tar", ".tar.gz", ".tgz", ".gz", ".bz2", ".xz")
MAX_DEPTH = 5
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


def unsafe(name):
    p = Path(name)
    return p.is_absolute() or ".." in p.parts or name.startswith(("/", "\\"))


def unzip_to(zpath, dest, skipped):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = fix_name(info)
            if unsafe(name):
                skipped.append(name); continue
            parts = Path(name).parts
            if not parts or set(parts) & SKIP or name.endswith("/"):
                continue
            out = dest / name
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as s, open(out, "wb") as t:
                shutil.copyfileobj(s, t)


def expand_inner(root, info):
    """안쪽 zip을 그 자리에 zip 이름 폴더로 풀고 zip 파일은 지운다. 반복. 5단계 초과 시 False."""
    level = {}
    while True:
        zips = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".zip"]
        if not zips:
            return True
        for z in zips:
            depth = level.get(str(z), 1)
            if depth > MAX_DEPTH:
                return False
            dest = z.with_suffix("")
            if dest.exists():
                dest = z.parent / (z.stem + "__zip")
            try:
                unzip_to(z, dest, info["skipped"])
                z.unlink()
                for q in dest.rglob("*.zip"):
                    level[str(q)] = depth + 1
            except Exception as e:
                info["unzip_errors"].append(f"{z.name}: {e}")
                z.rename(z.with_suffix(".zip.failed"))  # 반복에서 빠지도록 이름만 바꿔 남김


def unwrap(root):
    kids = [k for k in root.iterdir() if k.name not in SKIP]
    if len(kids) == 1 and kids[0].is_dir():
        inner = kids[0]
        for k in list(inner.iterdir()):
            shutil.move(str(k), str(root / k.name))
        inner.rmdir()


def submissions(inp):
    """input 바로 아래 항목 → 학생 제출물 목록. (제출물 경로 리스트, 감쌈 폴더 여부)"""
    items = [p for p in sorted(inp.iterdir()) if p.name not in SKIP and not NFC(p.name).endswith("_평가시트.xlsx") and not p.name.startswith("~$")]
    folders = [p for p in items if p.is_dir()]
    wrapper = None
    if len(folders) == 1 and not [p for p in items if p.is_file()]:
        kids = [k for k in sorted(folders[0].iterdir()) if k.name not in SKIP]
        if not any(k.suffix.lower() == ".pptx" for k in kids) and len(kids) >= 2:
            items, wrapper = kids, folders[0].name
    return items, wrapper


def classify(src):
    pptx = [p for p in src.rglob("*.pptx") if not p.name.startswith("~$")]
    code = [p for p in src.rglob("*.py") if "site-packages" not in p.parts]
    other = [{"path": str(p.relative_to(src)), "size": p.stat().st_size} for p in src.rglob("*")
             if p.is_file() and p.suffix.lower() not in (".py", ".pptx")]
    lines = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in code)
    return pptx, code, other, lines


def split_projects(root, pptx):
    """(프로젝트 목록 [(번호|None, 루트경로)], 사유) 반환. 불가하면 ([], 사유)."""
    if not pptx:
        return [], "PPT 없음"
    if len(pptx) == 1:
        return [(None, root)], None
    tops = []
    for p in pptx:
        rel = p.relative_to(root).parts
        tops.append(rel[0] if len(rel) > 1 else None)
    if None in tops or len(set(tops)) != len(tops) or any(c.is_file() and c.suffix == ".py" for c in root.iterdir()):
        return [], f"프로젝트 구분 불가: PPT {len(pptx)}개"
    return [(i, root / t) for i, t in enumerate(sorted(tops), 1)], None


def copy_src(srcdir, dest):
    def ign(d, names):
        return [n for n in names if n in SKIP or n.lower().startswith("readme")]
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(srcdir, dest, ignore=ign)


def process_project(d, root, base_info, student_folder, project):
    pptx, code, other, lines = classify(d / "src")
    readme = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p.name.lower().startswith("readme")]
    man = dict(base_info, student_folder=student_folder, project=project, project_root=str(root.relative_to(root.parent.parent)) if False else str(root.name),
               pptx=str(pptx[0].relative_to(d / "src")) if pptx else None, readme=readme,
               code=[str(p.relative_to(d / "src")) for p in code], other=other, code_lines=lines)
    if len(pptx) != 1:
        return man, f"PPT 파일 수 이상: {len(pptx)}개"
    r = subprocess.run([PY, str(ROOT / "scripts/extract_ppt.py"), str(pptx[0]), str(d / "ppt")], capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        return man, f"PPT 추출 실패: {r.stderr[-300:]}"
    info = json.loads(r.stdout.strip().splitlines()[-1])
    man.update(ppt_slides=info["slides"], ppt_chars=info["chars"], ppt_need_render=info["need_render"], ppt_rendered=info["rendered"])
    r = subprocess.run([PY, str(ROOT / "scripts/index_code.py"), str(d / "src"), str(d)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        return man, f"코드 인덱스 실패: {r.stderr[-300:]}"
    return man, None


def pilot_scope(cohort, work, all_for_selection):
    """추출할 대상: None=전원, []=없음(압축 풀기만), [이름 3개]=시범 학생만."""
    try:
        st = json.loads((work / "_state.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("pilot_passed") is True or st.get("pilot") == "생략":
        return None
    from check_config import load, pilot
    names = [NFC(n) for n in pilot(load()[0], cohort)]
    if names:
        return names
    return None if all_for_selection else []


def main(cohort, all_for_selection=False):
    base = ROOT / cohort
    inp, work = base / "input", base / "output" / "플젝 폴더"
    work.mkdir(parents=True, exist_ok=True)
    unz = base / "output" / "_unzip"
    unz.mkdir(exist_ok=True)
    items, wrapper = submissions(inp)
    targets, excluded, notes, deferred = [], [], [], []
    scope = pilot_scope(cohort, work, all_for_selection)
    in_pilot = bool(scope)
    outroot = pilot_root(base) if in_pilot else work
    outroot.mkdir(parents=True, exist_ok=True)
    found = project_dirs(base, in_pilot)
    proj = lambda name: outroot / name / "작업" if in_pilot else work / name
    if scope:
        notes.append("시범 통과 전: 압축 풀기는 전원, 추출은 시범 학생 3명만 합니다 (결과: output/시범/<폴더명>/작업/)")
        print("안내:", notes[-1])
    elif scope == []:
        notes.append("시범 학생이 정해지지 않아 압축 풀기만 합니다. 후보 선정을 위해 전원 추출이 필요하면 사용자 승인 후 --all-for-selection 으로 다시 실행하세요")
        print("안내:", notes[-1])
    if wrapper:
        notes.append(f"input/{wrapper} 폴더를 감싸는 폴더로 보고 그 안의 항목 {len(items)}개를 학생 제출물로 처리했습니다")
        print("안내:", notes[-1])
    for item in items:
        folder = NFC(item.stem if item.is_file() and item.suffix.lower() == ".zip" else item.name)
        done = sorted(n for n, p in found.items() if (n == folder or n.startswith(folder + "__P"))
                      and (p / "code_index.json").exists() and (p / "ppt" / "slides.md").exists())
        if done:
            targets += done; continue
        if item.is_file() and item.suffix.lower() != ".zip":
            excluded.append({"folder": folder, "reason": f"제출물 형식 아님: {item.name}"}); continue
        udir = unz / folder
        if udir.exists():
            shutil.rmtree(udir)
        info = {"skipped": [], "unzip_errors": [], "other_archives": []}
        try:
            if item.is_dir():
                shutil.copytree(item, udir, ignore=lambda d, n: [x for x in n if x in SKIP])
            else:
                unzip_to(item, udir, info["skipped"])
            ok = expand_inner(udir, info)
        except Exception as e:
            excluded.append({"folder": folder, "reason": f"zip 해제 실패: {e}"}); continue
        if not ok:
            excluded.append({"folder": folder, "reason": "압축 단계가 5단계를 넘음"}); continue
        unwrap(udir)
        if scope is not None and not any(n in folder for n in scope):
            deferred.append(folder); continue
        info["other_archives"] = [str(p.relative_to(udir)) for p in udir.rglob("*") if p.is_file() and p.name.lower().endswith(OTHER_ARCH)]
        info["unzip_errors"] += [f"{p.name}: 해제 실패(원본 보존)" for p in udir.rglob("*.zip.failed")]
        pptx = [p for p in udir.rglob("*.pptx") if not p.name.startswith("~$")]
        projects, why = split_projects(udir, pptx)
        if why:
            excluded.append({"folder": folder, "reason": why + f" (해제본: {udir})"}); continue
        for num, proot in projects:
            name = folder if num is None else f"{folder}__P{num}"
            d = proj(name)
            d.mkdir(parents=True, exist_ok=True)
            copy_src(proot, d / "src")
            man, err = process_project(d, proot, info, folder, num)
            (d / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
            if err:
                excluded.append({"folder": name, "reason": err})
            else:
                targets.append(name)
    subprocess.run([PY, str(ROOT / "scripts/match_rows.py"), cohort] + (["--pilot"] if in_pilot else []), check=True)
    final_t, unmatched = [], []
    for f in targets:
        m = json.loads((proj(f) / "match.json").read_text(encoding="utf-8"))
        (final_t if m["status"] in ("matched", "needs_topic_check") else unmatched).append((f, m))
    arch = []
    for f in targets:
        man = json.loads((proj(f) / "manifest.json").read_text(encoding="utf-8"))
        if man.get("other_archives"):
            arch.append({"folder": f, "files": man["other_archives"]})
    summary = {"notes": notes, "deferred": deferred, "targets": [f for f, _ in final_t],
               "needs_topic_check": [f for f, m in final_t if m["status"] == "needs_topic_check"],
               "excluded": excluded + [{"folder": f, "reason": m.get("reason")} for f, m in unmatched],
               "other_archives": arch}
    (outroot / "_prepare.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"대상 {len(summary['targets'])}개 프로젝트 (동명이인 확인 필요 {len(summary['needs_topic_check'])}), 제외 {len(summary['excluded'])}")
    if deferred:
        print(f"  압축만 풀고 추출은 미룬 제출물: {len(deferred)}개")
    for e in summary["excluded"]:
        print(f"  제외: {e['folder']} — {e['reason']}")
    for a in arch:
        print(f"  풀지 않은 압축 파일 있음: {a['folder']} {a['files']}")


if __name__ == "__main__":
    main(sys.argv[1], "--all-for-selection" in sys.argv[2:])
