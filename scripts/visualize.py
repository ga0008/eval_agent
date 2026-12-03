#!/usr/bin/env python3
"""시범 채점 확인 자료. 사용: visualize.py <기수> <ppt|code|score|extract> <폴더명...>"""
import json, re, shutil, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from schemas import validate_file
ROOT = Path(__file__).resolve().parent.parent
J = lambda p: json.loads(p.read_text(encoding="utf-8"))
nid = lambda s: "n" + str(abs(hash(s)) % 10**8)
esc = lambda s: re.sub(r'["\n]', " ", str(s))[:60]


def flow(nodes, edges):
    L = ["```mermaid", "flowchart TD"]
    for n in nodes: L.append(f'  {nid(n)}["{esc(n)}"]')
    for a, b, certain in edges:
        L.append(f"  {nid(a)} {'-->' if certain else '-.->'} {nid(b)}")
    return L + ["```"]


def extract_md(d):
    L = ["# 스크립트 추출 결과 (diagrams.json, 호출 관계)", ""]
    dg = J(d / "ppt/diagrams.json") if (d / "ppt/diagrams.json").exists() else {}
    for n, v in dg.items():
        if not v["edges"]: continue
        names = {b["id"]: b["text"] for b in v["boxes"]}
        L += [f"## 슬라이드 {n} 도식", *flow(set(names[e[k]] for e in v["edges"] for k in ("from", "to") if e[k] in names),
              [(names[e["from"]], names[e["to"]], e["certain"]) for e in v["edges"] if e["from"] in names and e["to"] in names]), ""]
    ci = J(d / "code_index.json")
    L += ["## 코드 진입점·도달 가능 파일", f"- 진입점: {ci['entry_points']}", f"- 도달 가능 파일: {len(ci['reachable_files'])}개"]
    L += ["- 도달 불가 함수(도구 판단, 참고): " + ", ".join(f"{f['file']}:{f['name']}" for f in ci["functions"] if not f["reachable"])[:1500]]
    return L


def ppt_md(d):
    f = J(d / "ppt_features.json"); slides = (d / "ppt/slides.md").read_text(encoding="utf-8")
    flat = re.sub(r"\s+", "", slides)
    L = ["# PPT 분석 확인", "", f"## 워크플로우 (슬라이드 {f['workflow']['slides']})",
         *flow(f["workflow"]["nodes"], [(e["from"], e["to"], e["certain"]) for e in f["workflow"]["edges"]]), "", "## 기능-슬라이드 대조",
         "| 기능 | 슬라이드 | 인용 확인 |", "| --- | --- | --- |"]
    used = set(f["workflow"]["slides"]) | {s["slide"] for s in f["screens"]} | {t["slide"] for t in f["tests"]}
    for ft in f["features"]:
        q = re.sub(r"\s+", "", ft["quote"] or ft["name"]); used |= set(ft["slides"])
        L.append(f"| {ft['name']} | {ft['slides']} | {'있음' if q and q in flat else '슬라이드에서 못 찾음'} |")
    allsl = set(int(x) for x in re.findall(r"## 슬라이드 (\d+)", slides))
    L += ["", f"## 미사용 슬라이드: {sorted(allsl - used)}", ""] + extract_md(d)
    return L


def check_ev(d, ev):
    p = d / "src" / ev["file"]
    if not p.exists(): return "파일 없음"
    n = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
    m = re.findall(r"\d+", str(ev["lines"]))
    return "줄 범위 밖" if m and int(max(m, key=int)) > n else "있음"


def code_md(d):
    c = J(d / "code_findings.json"); f = J(d / "ppt_features.json")
    L = ["# 코드 분석 확인", "", "## LangGraph", *flow(c["langgraph"]["nodes"], [tuple(x.split("->", 1)) + (True,) for x in c["langgraph"]["edges"] if "->" in x]),
         "", "### PPT 워크플로우 (비교용)", *flow(f["workflow"]["nodes"], [(e["from"], e["to"], e["certain"]) for e in f["workflow"]["edges"]]),
         "", "### workflow_diff", *[f"- {x}" for x in c["workflow_diff"]], "", "## 기능별 판정", "| feature | implemented | connected | call_path |", "| --- | --- | --- | --- |"]
    L += [f"| {x['feature_id']} | {x['implemented']} | {x['connected']} | {x['call_path']} |" for x in c["features"]]
    L += ["", "## 근거 위치 확인", "| 파일 | 줄 | 결과 |", "| --- | --- | --- |"]
    for x in c["features"]:
        for e in x["evidence"]: L.append(f"| {e['file']} | {e['lines']} | {check_ev(d, e)} |")
    return L + [""] + extract_md(d)


def score_md(d, rub):
    s = J(d / "score.json"); v = J(d / "verify.json") if (d / "verify.json").exists() else None
    ch = {c["target"]: c for c in v["changes"]} if v else {}
    slides = set(int(x) for x in re.findall(r"## 슬라이드 (\d+)", (d / "ppt/slides.md").read_text(encoding="utf-8")))
    L = ["# 채점 확인", "", "| 항목 | 단계 | 검증 | 근거 | 근거 확인 | reason |", "| --- | --- | --- | --- | --- | --- |"]
    for x in s["subitems"] + s["bonus"]:
        evs, chk = [], []
        for e in x["evidence"]:
            if e["source"] == "ppt": evs.append(f"슬라이드 {e['slide']}"); chk.append("있음" if e["slide"] in slides else "슬라이드 없음")
            else: evs.append(f"{e['file']}:{e['lines']}"); chk.append(check_ev(d, e))
        L.append(f"| {x['id']} | {x['level']} | {ch[x['id']]['level_after'] if x['id'] in ch else '-'} | {', '.join(evs)} | {', '.join(chk)} | {x['reason'].replace('|','/')} |")
    return L


def copy_review_files(d, out, cohort, stage):
    """그 단계를 확인할 때 보는 파일의 사본을 단계 폴더에 둔다. 원본은 같은 학생의 작업/ 폴더에 있고, 다시 실행하면 사본을 덮어쓴다."""
    man = J(d / "manifest.json") if (d / "manifest.json").exists() else {}
    rubric = [(ROOT / "rubrics" / f"{cohort}.yaml", out / f"{cohort}.yaml")]
    code = [(d / "src" / c, out / "src" / c) for c in man.get("code", [])]
    same = lambda *names: [(d / n, out / n) for n in names]
    if stage == "ppt":
        pairs = same("ppt_features.json") + [(d / "ppt", out)] + rubric
        if man.get("pptx"):
            pairs.append((d / "src" / man["pptx"], out / Path(man["pptx"]).name))
    elif stage == "code":
        pairs = same("code_findings.json", "code_index.json", "callgraph.json", "ppt_features.json") + code + evidence_files(d, out, "code_findings.json")
    elif stage == "score":
        pairs = same("score.json", "verify.json", "ppt_features.json", "code_findings.json") + rubric + code + evidence_files(d, out, "score.json")
    else:
        pairs = [(d / "ppt", out)] + same("code_index.json", "callgraph.json")
    for a, b in pairs:
        if a.is_dir():
            shutil.copytree(a, b, dirs_exist_ok=True)
        elif a.is_file():
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a, b)


def evidence_files(d, out, name):
    """결과 JSON의 근거로 적힌 src/ 파일."""
    if not (d / name).exists():
        return []
    data, base, pairs = J(d / name), (d / "src").resolve(), []
    items = data.get("features", []) + data.get("code_only_features", []) + data.get("subitems", []) + data.get("bonus", [])
    for x in items:
        for e in x.get("evidence", []):
            if e.get("file"):
                src = (base / e["file"]).resolve()
                if src.is_relative_to(base):
                    pairs.append((src, out / "src" / src.relative_to(base)))
    return pairs


def table(rows):
    c = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    return ["| 순위 | 확인할 것 | 대상과 이유 | 볼 파일 |", "| --- | --- | --- | --- |"] + \
           [f"| {i} | **{c(a)}** | {c(b)} | {c(f)} |" for i, (a, b, f) in enumerate(rows, 1)]


def names_of(xs, limit=8):
    return ", ".join(xs[:limit]) + (f" 외 {len(xs) - limit}개" if len(xs) > limit else "")


def checklist_ppt(d, rub, cohort):
    f = J(d / "ppt_features.json")
    count = lambda k: sum(k in x["rubric_subitems"] for x in f["features"])
    subs = [(s["id"], s["question"]) for it in rub["items"] for s in it["subitems"]]
    zero = [f"`{k}`({q}) 0개" for k, q in subs if count(k) == 0]
    one = [f"`{k}`" for k, _ in subs if count(k) == 1]
    gap = "; ".join(zero) if zero else "연결 0개인 세부항목 없음"
    if one:
        gap += f". 1개뿐: {', '.join(one)}"
    bz = [b["name"] for b in rub["bonus"]["items"] if count(b["id"]) == 0]
    imgs = sorted(p.name for p in (d / "ppt/images").glob("*"))
    shown = " ".join(str(s["image"]) for s in f["screens"])
    unused = [n for n in imgs if n.rsplit(".", 1)[0] not in shown]
    nolink = sum(not x["rubric_subitems"] for x in f["features"])
    w = f["workflow"]
    return [
        ("빠진 설명", f"{gap}. 원본 PPT에 설명이 있는지 확인", "원본 pptx, ppt_features.json의 features"),
        ("가산점 0건", f"{', '.join(bz)}: PPT에 정말 없는지" if bz else "연결 0건인 가산점 없음", "원본 pptx"),
        ("테스트", f"{len(f['tests'])}건. " + ("PPT에 테스트 설명이 정말 없는지" if not f["tests"] else "적힌 슬라이드의 내용과 맞는지"), "ppt_features.json의 tests, 원본 pptx"),
        ("흐름도", f"슬라이드 {w['slides']}: 박스 {len(w['nodes'])}개, 연결 {len(w['edges'])}개. 박스 누락, 화살표 방향, 분기 비교", "ppt.md, 원본 pptx, diagrams.json, rendered/"),
        ("그림 해석", f"screens {len(f['screens'])}건의 설명이 그림과 맞는지. screens에 안 쓰인 그림 {len(unused)}/{len(imgs)}개" + (f"({names_of(unused)})에 중요한 내용이 있는지" if unused else ""), "ppt_features.json의 screens, images/"),
        ("평가 항목 연결", f"기능 {len(f['features'])}개 중 연결 없음 {nolink}개. rubric_subitems가 적절한지 몇 건 표본 확인", f"ppt_features.json, {cohort}.yaml의 question"),
    ]


def checklist_code(d, rub, cohort):
    c = J(d / "code_findings.json"); f = J(d / "ppt_features.json"); ci = J(d / "code_index.json")
    name = {x["id"]: x["name"] for x in f["features"]}
    off = [name.get(x["feature_id"], x["feature_id"]) for x in c["features"] if not (x["implemented"] and x["connected"])]
    bad = sum(check_ev(d, e) != "있음" for x in c["features"] for e in x["evidence"])
    unreach = [f"{x['file']}:{x['name']}" for x in ci["functions"] if not x["reachable"]]
    return [
        ("미구현·미연결 판정", f"{len(off)}건" + (f": {names_of(off)}. 정말 없거나 호출되지 않는지" if off else ""), "code_findings.json의 features, src/"),
        ("근거 위치", f"파일이 없거나 줄 범위 밖 {bad}건. 몇 건은 직접 열어 내용 확인", "code.md의 근거 위치 확인, src/"),
        ("도달 불가 함수", f"도구 판단 {len(unreach)}개" + (f"({names_of(unreach, 5)}). 하나 이상 열어 정말 안 쓰이는지" if unreach else ""), "code_index.json, src/"),
        ("흐름 비교", f"PPT 흐름과 다른 점 {len(c['workflow_diff'])}건이 맞는지", "code.md의 도식, code_findings.json의 workflow_diff"),
        ("PPT에 없는 코드 기능", f"{len(c['code_only_features'])}건이 실제로 있고 PPT에 없는지", "code_findings.json의 code_only_features"),
        ("의심 문장", f"{len(c['suspicious_text'])}건", "code_findings.json의 suspicious_text"),
    ]


def checklist_score(d, rub, cohort):
    s = J(d / "score.json"); v = J(d / "verify.json") if (d / "verify.json").exists() else None
    ids = lambda lv: [x["id"] for x in s["subitems"] if x["level"] == lv]
    mis = [x["id"] for x in s["subitems"] if x["mismatch"]]
    return [
        ("근거 위치", "5개 이상을 직접 열어 실제로 있고 그 단계를 뒷받침하는지", "score.md, src/, ppt_features.json"),
        ("0점 항목", f"{', '.join(ids('zero')) or '없음'}: 정말 한쪽에 없거나 연결되지 않았는지", "score.json, code_findings.json"),
        ("절반 항목", f"{', '.join(ids('half')) or '없음'}: 부족하다고 본 이유(deduction)가 타당한지", f"score.json, {cohort}.yaml"),
        ("PPT·코드 불일치", ", ".join(mis) or "없음", "score.json의 mismatch"),
        ("애매한 판단", names_of([x["target"] for x in s["ambiguous"]]) or "없음", "score.json의 ambiguous"),
        ("가산점", ", ".join(f"{x['id']}={x['level']}" for x in s["bonus"]), "score.json의 bonus"),
        ("검증 수정", f"{len(v['changes'])}건" if v else "검증 결과 없음(대상이 아니거나 아직 실행 전)", "verify.json"),
    ]


def main(cohort, stage, folders):
    import yaml
    rub = yaml.safe_load((ROOT / "rubrics" / f"{cohort}.yaml").read_text(encoding="utf-8"))
    for f in folders:
        f = unicodedata.normalize("NFC", f); base = ROOT / cohort / "output/시범" / f; d = base / "작업"
        if not d.is_dir():
            print(f"시범 작업 폴더가 없습니다: {d}"); sys.exit(1)
        out = base / stage; out.mkdir(parents=True, exist_ok=True)
        checklist = {"ppt": checklist_ppt, "code": checklist_code, "score": checklist_score}.get(stage)
        try:
            body = {"extract": extract_md, "ppt": ppt_md, "code": code_md}.get(stage, lambda d: score_md(d, rub))(d)
            if checklist:
                head = [f"# 확인 필요: {stage} 단계", "", "다시 실행하면 이 파일과 사본을 덮어쓴다. 사본을 고쳐도 채점에는 반영되지 않는다.", ""]
                (out / "확인 필요.md").write_text("\n".join(head + table(checklist(d, rub, cohort))) + "\n", encoding="utf-8")
        except FileNotFoundError as e:
            body = [f"결과 파일 없음: {e}"]
        (out / f"{stage}.md").write_text("\n".join(body) + "\n", encoding="utf-8")
        copy_review_files(d, out, cohort, stage)
        print(f"작성: {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
