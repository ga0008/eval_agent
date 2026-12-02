#!/usr/bin/env python3
"""시범 채점 확인 자료. 사용: visualize.py <기수> <ppt|code|score|extract> <폴더명...>"""
import json, re, sys, unicodedata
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


def main(cohort, stage, folders):
    import yaml
    rub = yaml.safe_load((ROOT / "rubrics" / f"{cohort}.yaml").read_text(encoding="utf-8"))
    for f in folders:
        f = unicodedata.normalize("NFC", f); d = ROOT / cohort / "output/작업" / f
        out = ROOT / cohort / "output/시범" / f; out.mkdir(parents=True, exist_ok=True)
        try:
            body = {"extract": extract_md, "ppt": ppt_md, "code": code_md}.get(stage, lambda d: score_md(d, rub))(d)
        except FileNotFoundError as e:
            body = [f"결과 파일 없음: {e}"]
        (out / f"{stage}.md").write_text("\n".join(body) + "\n", encoding="utf-8")
        print(f"작성: {out / (stage + '.md')}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
