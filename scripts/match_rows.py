#!/usr/bin/env python3
"""엑셀 행 매칭. 사용: match_rows.py <기수> [--pilot]   (전원 또는 시범 작업 폴더의 match.json 생성)
모듈로도 사용: load_sheet(path) -> (ws, header_row, cols, student_rows)"""
import json, re, sys, unicodedata
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from paths import project_dirs


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", str(s))) if s is not None else ""


def load_sheet(path, data_only=False):
    wb = openpyxl.load_workbook(path, data_only=data_only)
    ws = wb.worksheets[0]
    hr = None
    for r in range(1, 11):
        for c in range(1, ws.max_column + 1):
            if norm(ws.cell(r, c).value) == "이름":
                hr = r; break
        if hr: break
    if hr is None:
        raise ValueError("헤더 행('이름')을 10행 안에서 찾지 못했습니다")
    merged = {}
    for rng in ws.merged_cells.ranges:
        for row in ws.iter_rows(min_row=rng.min_row, max_row=rng.max_row, min_col=rng.min_col, max_col=rng.max_col):
            for cell in row:
                merged[cell.coordinate] = ws.cell(rng.min_row, rng.min_col).value
    cols = {}
    for c in range(1, ws.max_column + 1):
        parts = []
        for r in range(max(1, hr - 2), hr + 3):
            cell = ws.cell(r, c)
            v = cell.value if cell.value is not None else merged.get(cell.coordinate)
            if v is not None and not isinstance(v, (int, float)):
                parts.append(norm(v))
        cols[c] = "".join(parts)
    # 이름 열
    name_col = next(c for c in range(1, ws.max_column + 1) if norm(ws.cell(hr, c).value) == "이름")
    rows = []
    for r in range(hr + 1, ws.max_row + 1):
        v = ws.cell(r, name_col).value
        if v is not None and norm(v) and not isinstance(v, (int, float)):
            rows.append(r)
    return wb, ws, hr, cols, rows


def find_col(cols, header, exact_start=False):
    h = norm(header)
    hits = [c for c, t in cols.items() if h and h in t]
    return hits


def main(cohort, pilot=False):
    base = ROOT / cohort
    xl = base / "input" / f"{cohort}_평가시트.xlsx"
    wb, ws, hr, cols, rows = load_sheet(xl)
    name_c = find_col(cols, "이름")[0]; pos_c = find_col(cols, "직급")[0]; top_c = find_col(cols, "주제")[0]
    people = [{"row": r, "name": norm(ws.cell(r, name_c).value), "position": norm(ws.cell(r, pos_c).value),
               "topic": str(ws.cell(r, top_c).value or "")} for r in rows]
    used = {}
    for folder, d in project_dirs(base, pilot).items():
        if not (d / "manifest.json").exists():
            continue
        nm = None
        m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        hdr = ""
        if (d / "ppt/header.json").exists():
            hdr = norm(json.loads((d / "ppt/header.json").read_text(encoding="utf-8")).get("raw", ""))
        # 폴더명에서 이름 찾기: 시트 이름 중 폴더명 앞 3글자 우선, 없으면 폴더명 안에 포함된 이름
        sf = unicodedata.normalize("NFC", m.get("student_folder") or folder)
        key = norm(sf)[:3]
        cand = [p for p in people if p["name"] == key]
        method = "name"
        if not cand:
            cand = [p for p in people if p["name"] and p["name"] in norm(sf)]
            if len(cand) > 1:
                cand = []
        res = {"multi_project": False, "student_folder": sf, "status": None, "row": None, "method": None, "candidates": [p["row"] for p in cand], "reason": None, "note": None}
        if len(cand) == 1:
            res.update(status="matched", row=cand[0]["row"], method=method)
        elif not cand:
            res.update(status="unmatched", reason="시트에 이름 없음")
        else:
            f = [p for p in cand if p["position"] and p["position"] in hdr]
            if len(f) > 1:
                longest = max(f, key=lambda p: len(p["position"]))
                if all(p["position"] in longest["position"] for p in f):
                    f = [longest]
            if len(f) == 1:
                res.update(status="matched", row=f[0]["row"], method="position")
            else:
                res.update(status="needs_topic_check", note="후보: " + "; ".join(f"행{p['row']}={p['topic']}" for p in cand))
        (d / "match.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        if res["status"] == "matched":
            used.setdefault(res["row"], []).append(d)
    # 같은 행에 여러 프로젝트: 같은 zip의 __Pn은 정상. 다른 zip은 직급이 모두 header에 있을 때만 같은 학생(D38)
    pos_by_row = {p["row"]: p["position"] for p in people}
    name_by_row = {p["row"]: p["name"] for p in people}
    for row, ds in used.items():
        if len(ds) < 2:
            continue
        sfs = {json.loads((x / "match.json").read_text(encoding="utf-8"))["student_folder"] for x in ds}
        ok = True
        if len(sfs) > 1:
            for x in ds:
                hp = x / "ppt/header.json"
                hdr = norm(json.loads(hp.read_text(encoding="utf-8")).get("raw", "")) if hp.exists() else ""
                ok &= (bool(pos_by_row[row]) and pos_by_row[row] in hdr) or (bool(name_by_row[row]) and name_by_row[row] in hdr)
        for x in ds:
            m = json.loads((x / "match.json").read_text(encoding="utf-8"))
            if ok:
                m["multi_project"] = True
            else:
                m.update(status="unmatched", row=None, reason="같은 행에 중복 매칭", candidates=[row])
            (x / "match.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"매칭 완료: 시트 학생 {len(people)}명")


if __name__ == "__main__":
    main(sys.argv[1], "--pilot" in sys.argv[2:])
