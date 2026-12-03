#!/usr/bin/env python3
"""finalize.py <기수> [--plan [--pilot]] --mode <new|normal|regrade>
--plan: 검증 대상 선정(_verify_targets.json). --pilot: 시범 작업 폴더 대상(--plan 전용).
기본: 플젝 폴더의 결과로 엑셀·monitoring 생성. 시범 결과는 쓰지 않는다."""
import argparse, json, re, shutil, statistics, sys, unicodedata
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import openpyxl
import yaml
from openpyxl.utils import get_column_letter, column_index_from_string, range_boundaries
from openpyxl.styles import Alignment

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match_rows import load_sheet, find_col, norm
from schemas import validate_file
from paths import pilot_root, project_dirs, work_root

ROOT = Path(__file__).resolve().parent.parent


def die(msg):
    print(msg); sys.exit(1)


def r1(x):
    return float(Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def load_cfg():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def levels_ratio(rub):
    return {k: v["ratio"] for k, v in rub["levels"].items()}


def final_judgement(score, verify):
    """세부항목·가산점의 최종 단계/deduction (검증 반영)."""
    sub = {s["id"]: {"level": s["level"], "deduction": s["deduction"], "orig": s["level"], "reason": s["reason"], "evidence": s["evidence"]} for s in score["subitems"]}
    bon = {b["id"]: {"level": b["level"], "orig": b["level"], "reason": b["reason"], "evidence": b["evidence"]} for b in score["bonus"]}
    changed = []
    if verify:
        for c in verify["changes"]:
            t = c["target"]
            tgt = sub if t in sub else bon
            if t in tgt:
                tgt[t]["level"] = c["level_after"]
                if t in sub:
                    sub[t]["deduction"] = c.get("deduction")
                tgt[t]["verify_reason"] = c["reason"]
                changed.append(t)
    return sub, bon, changed


def compute(rub, sub, bon):
    ratio = levels_ratio(rub)
    item_pts = {}
    for it in rub["items"]:
        n = len(it["subitems"]); per = it["points"] / n
        item_pts[it["id"]] = r1(sum(per * ratio[sub[s["id"]]["level"]] for s in it["subitems"]))
    bpts = {b["id"]: rub["bonus"]["levels"][bon[b["id"]]["level"]]["points"] for b in rub["bonus"]["items"]}
    return item_pts, bpts


# ---------- 수식 계산 ----------
def eval_cell(ws, coord, depth=0):
    if depth > 20:
        die("수식 순환 참조")
    v = ws[coord].value
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str) and v.startswith("="):
        return eval_formula(ws, v[1:], depth + 1)
    try:
        return float(v)
    except Exception:
        return 0


def eval_formula(ws, f, depth=0):
    f = f.replace("$", "")
    def sumrepl(m):
        c1, r1_, c2, r2 = range_boundaries(m.group(1))
        tot = 0
        for r in range(r1_, r2 + 1):
            for c in range(c1, c2 + 1):
                tot += eval_cell(ws, f"{get_column_letter(c)}{r}", depth)
        return repr(tot)
    f = re.sub(r"SUM\(([A-Z]+\d+:[A-Z]+\d+)\)", sumrepl, f, flags=re.I)
    f = re.sub(r"\b([A-Z]{1,3}\d+)\b", lambda m: repr(eval_cell(ws, m.group(1), depth)), f)
    if not re.fullmatch(r"[0-9eE+\-*/(). ]*", f):
        die(f"지원하지 않는 수식입니다: ={f}")
    return eval(f)


# ---------- 엑셀 ----------
def pick_base(out, cohort):
    nums = []
    for p in out.glob(f"{cohort}_평가 완료_*.xlsx"):
        m = re.search(r"_(\d+)\.xlsx$", p.name)
        if m: nums.append(int(m.group(1)))
    return max(nums) if nums else 0


def student_data(dirs, rub):
    data = {}
    for name, d in dirs.items():
        mj = d / "match.json"
        if not mj.exists():
            continue
        m = json.loads(mj.read_text(encoding="utf-8"))
        if m["status"] != "matched" or not (d / "score.json").exists() or (d / "failed.json").exists():
            continue
        if validate_file(d / "score.json"):
            continue
        score = json.loads((d / "score.json").read_text(encoding="utf-8"))
        verify = None
        if (d / "verify.json").exists() and not validate_file(d / "verify.json"):
            verify = json.loads((d / "verify.json").read_text(encoding="utf-8"))
        data[name] = {"dir": d, "row": m["row"], "score": score, "verify": verify, "match": m}
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cohort"); ap.add_argument("--plan", action="store_true"); ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--mode", default="new", choices=["new", "normal", "regrade"])
    a = ap.parse_args()
    cohort = a.cohort
    if a.pilot and not a.plan:
        die("--pilot은 --plan과 함께만 씁니다")
    base = ROOT / cohort; inp = base / "input"; out = base / "output"; work = work_root(base)
    cfg = load_cfg(); rub = yaml.safe_load((ROOT / "rubrics" / f"{cohort}.yaml").read_text(encoding="utf-8"))
    students = student_data(project_dirs(base, a.pilot), rub)
    last = pick_base(out, cohort)
    if a.mode == "normal" and last:
        basefile = out / f"{cohort}_평가 완료_{last}.xlsx"
    else:
        basefile = inp / rub["excel"]["input_file"]
    wb, ws, hr, cols, rows = load_sheet(basefile)

    # 컬럼 찾기
    colmap = {}
    for it in rub["items"]:
        hits = find_col(cols, it["excel_header"])
        if len(hits) != 1: die(f"엑셀에서 컬럼을 찾지 못함/중복: {it['excel_header']} {hits}")
        colmap[it["id"]] = hits[0]
    for b in rub["bonus"]["items"]:
        hits = find_col(cols, b["excel_header"])
        if len(hits) != 1: die(f"엑셀에서 컬럼을 찾지 못함/중복: {b['excel_header']} {hits}")
        colmap[b["id"]] = hits[0]
    total_col = find_col(cols, rub["excel"]["columns"]["total"])[0]
    name_col = find_col(cols, "이름")[0]
    fb_hits = find_col(cols, rub["excel"]["columns"]["feedback"])
    fb_col = fb_hits[-1] if fb_hits else None

    # 이력 시트
    log_name = rub["instructor_log"]["sheet_name"]
    log_entries = set()
    if log_name in wb.sheetnames:
        for r in wb[log_name].iter_rows(min_row=2, values_only=True):
            if r and r[0] and r[1]:
                log_entries.add((norm(r[0]), norm(r[1])))

    plan = {}
    results = {}
    dropped, extras = {}, {}
    for f, s in students.items():
        sub, bon, changed = final_judgement(s["score"], None if a.plan else s["verify"])
        ip, bp = compute(rub, sub, bon)
        results[f] = {"sub": sub, "bon": bon, "item_pts": ip, "bonus_pts": bp, "changed": changed}

    def total_for(f, row, ws_):
        # 임시 값으로 종합 점수 계산
        saved = {}
        for it_id, c in colmap.items():
            v = results[f]["item_pts"].get(it_id, results[f]["bonus_pts"].get(it_id))
            saved[(row, c)] = ws_.cell(row, c).value
            ws_.cell(row, c).value = v
        t = eval_cell(ws_, f"{get_column_letter(total_col)}{row}")
        for (r, c), v in saved.items():
            ws_.cell(r, c).value = v
        return t

    # 한 학생의 여러 프로젝트(D38): 행별로 (평가항목 합 + 가산점)이 가장 높은 프로젝트만 기입 대상
    groups, group_notes = {}, []
    for f, s_ in students.items():
        if s_["match"].get("multi_project"):
            groups.setdefault(s_["row"], []).append(f)
    for row, fs in groups.items():
        if len(fs) < 2:
            continue
        sc = {f: (sum(results[f]["item_pts"].values()), sum(results[f]["bonus_pts"].values())) for f in fs}
        best = sorted(fs, key=lambda f: (-(sc[f][0] + sc[f][1]), -sc[f][0], f))[0]
        group_notes.append({"name": norm(ws.cell(row, name_col).value), "row": row, "chosen": best, "scores": sc})
        for f in fs:
            if f != best:
                dropped[f] = best
                extras[f] = students.pop(f)
                extras[f]["name"] = norm(ws.cell(row, name_col).value)

    if a.plan:
        tg = []
        for f, s in students.items():
            t = total_for(f, s["row"], ws)
            reasons = []
            if cfg["verify_range_min"] <= t <= cfg["verify_range_max"]:
                reasons.append("boundary")
            if any(v["level"] == "zero" for v in results[f]["sub"].values()):
                reasons.append("zero")
            if s["score"]["ambiguous"]:
                reasons.append("ambiguous")
            if reasons:
                tg.append({"folder": f, "reasons": reasons, "total": t})
        ((pilot_root(base) if a.pilot else work) / "_verify_targets.json").write_text(json.dumps(tg, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"검증 대상 {len(tg)}명 / 채점 완료 {len(students)}명")
        return

    # ---- 기본 실행 ----
    new = last + 1
    out_x = out / f"{cohort}_평가 완료_{new}.xlsx"
    shutil.copy2(basefile, out_x)
    wb, ws, hr, cols, rows = load_sheet(out_x)
    if log_name not in wb.sheetnames:
        lw = wb.create_sheet(log_name)
        lw.append(rub["instructor_log"]["columns"])
    kept, fb_count, mod_students, summary = [], 0, [], []
    plan_targets = {}
    p = work / "_verify_targets.json"
    if p.exists():
        plan_targets = {t["folder"]: t for t in json.loads(p.read_text(encoding="utf-8"))}
    for f, s in students.items():
        r = results[f]; row = s["row"]
        pre_sub, pre_bon, _ = final_judgement(s["score"], None)
        pre_ip, pre_bp = compute(rub, pre_sub, pre_bon)
        nm = norm(ws.cell(row, name_col).value)
        for it_id, c in colmap.items():
            new_v = r["item_pts"].get(it_id, r["bonus_pts"].get(it_id))
            label = next((x["name"] for x in rub["items"] + rub["bonus"]["items"] if x["id"] == it_id), it_id)
            if a.mode == "normal" and (nm, norm(label)) in log_entries:
                kept.append((nm, label, ws.cell(row, c).value, new_v)); continue
            ws.cell(row, c).value = new_v
        total = eval_cell(ws, f"{get_column_letter(total_col)}{row}")
        pre_total = total_for(f, row, ws) if False else None
        fb = ""
        if fb_col and total < cfg["feedback_threshold"]:
            ded = []
            order = {x["id"]: i for i, it in enumerate(rub["items"]) for x in it["subitems"]}
            for it in rub["items"]:
                per = it["points"] / len(it["subitems"])
                for sb in it["subitems"]:
                    j = r["sub"][sb["id"]]
                    if j["level"] not in ("full", "not_needed") and j["deduction"]:
                        ded.append((per * (1 - levels_ratio(rub)[j["level"]]), order[sb["id"]], it["name"], j["deduction"]))
            ded.sort(key=lambda x: (-x[0], x[1]))
            lines = [f"{i}. [{n}] {d}" for i, (_, _, n, d) in enumerate(ded[:cfg["feedback_max_lines"]], 1)]
            fb = "\n".join(lines)
            ws.cell(row, fb_col).value = fb
            ws.cell(row, fb_col).alignment = Alignment(wrap_text=True, vertical="top")
            fb_count += 1
        # 검증 전 총점
        s["pre_total"] = None
        if s["verify"] and r["changed"]:
            pre_vals = {}
            for it_id, c in colmap.items():
                pre_vals[c] = ws.cell(row, c).value
                ws.cell(row, c).value = pre_ip.get(it_id, pre_bp.get(it_id))
            s["pre_total"] = eval_cell(ws, f"{get_column_letter(total_col)}{row}")
            for c, v in pre_vals.items():
                ws.cell(row, c).value = v
            mod_students.append((nm, f, r["changed"], s["pre_total"], total))
        s["total"] = total; s["fb"] = fb; s["name"] = nm
    wb.save(out_x)

    # 분포·편향
    dist = {}
    for it in rub["items"]:
        for sb in it["subitems"]:
            c = {"full": 0, "half": 0, "zero": 0, "not_needed": 0}
            for f in students: c[results[f]["sub"][sb["id"]]["level"]] += 1
            dist[sb["id"]] = c
    uniform = [k for k, c in dist.items() if students and sum(1 for v in c.values() if v) == 1]
    corr = {}
    for key, label in [("ppt_chars", "PPT 글자 수"), ("code_lines", "코드 줄 수")]:
        xs, ys = [], []
        for f, s in students.items():
            man = json.loads((s["dir"] / "manifest.json").read_text(encoding="utf-8"))
            if man.get(key) is not None:
                xs.append(man[key]); ys.append(sum(results[f]["item_pts"].values()))
        try:
            corr[label] = round(statistics.correlation(xs, ys), 2) if len(xs) >= 2 else "계산 불가"
        except Exception:
            corr[label] = "계산 불가"
    # 미평가
    excluded = []
    pj = work / "_prepare.json"
    if pj.exists():
        excluded += [(e["folder"], e["reason"]) for e in json.loads(pj.read_text(encoding="utf-8"))["excluded"]]
    for d in sorted(x for x in work.iterdir() if x.is_dir()):
        if d.name in students: continue
        if (d / "failed.json").exists():
            fj = json.loads((d / "failed.json").read_text(encoding="utf-8")); excluded.append((d.name, f"분석 실패 ({fj.get('stage')}: {fj.get('reason')})"))
        elif d.name in dropped:
            continue  # 같은 학생의 다른 프로젝트가 선택됨 (1-2절에 기록)
        elif not any(e[0] == d.name for e in excluded):
            excluded.append((d.name, "채점 결과 없음(score.json 없음 또는 형식 오류)"))
    # regrade 비교
    diffs = []
    if a.mode == "regrade" and last:
        pw = openpyxl.load_workbook(out / f"{cohort}_평가 완료_{last}.xlsx")
        if log_name in pw.sheetnames:
            for r_ in pw[log_name].iter_rows(min_row=2, values_only=True):
                if r_ and r_[0]:
                    diffs.append(r_)
    # monitoring
    L = [f"# {cohort} 채점 모니터링 (_{new})", f"생성: {datetime.now():%Y-%m-%d %H:%M} · 모드: {a.mode} · 기준 파일: {basefile.name}", "",
         "## 1. 채점하지 않은 폴더", "| 폴더명 | 이유 |", "| --- | --- |"] + [f"| {f} | {r} |" for f, r in excluded]
    if group_notes:
        L += ["", "## 1-2. 여러 프로젝트를 낸 학생 (D38)", "| 이름 | 행 | 프로젝트(폴더) | 평가항목 합 | 가산점 | 엑셀 기입 |", "| --- | --- | --- | --- | --- | --- |"]
        for g in group_notes:
            for f, (ip_, bp_) in g["scores"].items():
                L.append(f"| {g['name']} | {g['row']} | {f} | {ip_:g} | {bp_:g} | {'✓' if f == g['chosen'] else ''} |")
        L.append("\n각 프로젝트의 상세는 7절에 프로젝트별로 따로 적는다.")
    L += ["", "## 2. 검증으로 수정된 학생", "| 이름 | 수정된 항목 수 | 종합 점수 (검증 전 → 후) | 수정 항목 |", "| --- | --- | --- | --- |"]
    L += [f"| {n} | {len(ch)} | {pt:g} → {t:g} | {', '.join(ch)} |" for n, f, ch, pt, t in mod_students]
    L += ["", "## 3. 강사 검토 권장", "| 이름 | 이유 | 종합 점수 |", "| --- | --- | --- |"]
    for f, s in students.items():
        rs = []
        if f in plan_targets and "boundary" in plan_targets[f]["reasons"]: rs.append("경계 점수")
        if results[f]["changed"]: rs.append("검증 수정")
        if (s["verify"] and s["verify"]["remaining_ambiguous"]) or (not s["verify"] and s["score"]["ambiguous"]): rs.append("애매한 판단 남음")
        if rs: L.append(f"| {s['name']} | {' / '.join(rs)} | {s['total']:g} |")
    L += ["", "## 4. 분포·편향 점검", f"- 전원 같은 단계인 세부항목: {', '.join(uniform) or '없음'}",
          "- 분량-점수 상관: " + ", ".join(f"{k} r={v}" for k, v in corr.items()) + " (기준값 없음, 참고용)",
          "| 세부항목 | full | half | zero | not_needed |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {k} | {c['full']} | {c['half']} | {c['zero']} | {c['not_needed']} |" for k, c in dist.items()]
    L += ["", "## 5. 강사 점수 관련"]
    if a.mode == "normal":
        L += ["- 강사 점수를 유지한 칸:"] + [f"  - {n}, {l}, 강사 점수 {o}, 에이전트 새 점수 {nv}" for n, l, o, nv in kept] if kept else ["- 유지한 칸 없음"]
    elif a.mode == "regrade":
        L += ["- 직전 강사 수정 이력(새 점수와 비교 필요):"] + [f"  - {d}" for d in diffs] if diffs else ["- 직전 강사 수정 이력 없음"]
    else:
        L += ["- 해당 없음"]
    L += ["", "## 6. 요약", "| 이름 | 행 | " + " | ".join(i["name"] for i in rub["items"]) + " | 가산점 | 종합 | 피드백 |",
          "| --- | --- | " + " | ".join("---" for _ in rub["items"]) + " | --- | --- | --- |"]
    for f, s in students.items():
        r = results[f]
        L.append(f"| {s['name']} | {s['row']} | " + " | ".join(f"{r['item_pts'][i['id']]:g}" for i in rub["items"]) +
                 f" | {sum(r['bonus_pts'].values()):g} | {s['total']:g} | {'O' if s['fb'] else '-'} |")
    L += ["", "## 7. 학생별 상세"]
    for f, s in list(students.items()) + list(extras.items()):
        r = results[f]
        L += [f"### {s['name']} (폴더: {f}, 시트 {s['row']}행)", "#### 채점 결과", "| 세부항목 | 단계 | 점수 | 근거 | 판단 이유 |", "| --- | --- | --- | --- | --- |"]
        for it in rub["items"]:
            per = it["points"] / len(it["subitems"])
            for sb in it["subitems"]:
                j = r["sub"][sb["id"]]
                ev = ", ".join(f"슬라이드 {e['slide']}" if e["source"] == "ppt" else f"{e.get('file')}:{e.get('lines')}" for e in j["evidence"]) or "-"
                L.append(f"| {sb['id']} | {j['level']} | {per*levels_ratio(rub)[j['level']]:g} | {ev} | {j['reason'].replace('|','/')} |")
        if s["verify"]:
            L += ["#### 검증 결과", f"- 검증 이유: {', '.join(s['verify']['reasons'])}", "| 항목 | 채점 | 검증 | 이유 |", "| --- | --- | --- | --- |"]
            L += [f"| {c['target']} | {c['level_before']} | {c['level_after']} | {c['reason'].replace('|','/')} |" for c in s["verify"]["changes"]] or ["| (변경 없음) | | | |"]
        L += ["#### 가산점", "| 항목 | 단계 | 점수 | 근거 |", "| --- | --- | --- | --- |"]
        for b in rub["bonus"]["items"]:
            j = r["bon"][b["id"]]
            ev = ", ".join(f"슬라이드 {e['slide']}" if e["source"] == "ppt" else f"{e.get('file')}:{e.get('lines')}" for e in j["evidence"]) or "-"
            L.append(f"| {b['name']} | {j['level']} | {r['bonus_pts'][b['id']]:g} | {ev} |")
        mm = [(x["id"], x["mismatch"]) for x in s["score"]["subitems"] if x["mismatch"]]
        if mm:
            L += ["#### PPT-코드 불일치"] + [f"- {i}: {m}" for i, m in mm]
        amb = s["score"]["ambiguous"]
        if amb:
            L += ["#### 애매한 판단"] + [f"- {x['target']}: {x['note']}" for x in amb]
        L.append("")
    mon = out / f"{cohort}_monitoring_{new}.md"
    mon.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"만든 파일: {out_x.name}, {mon.name}")
    print(f"기입 학생 {len(students)}명, 피드백 기입 {fb_count}, 미평가 {len(excluded)}, 검증 수정 학생 {len(mod_students)}")
    if not fb_col:
        print("주의: 엑셀에 '피드백' 컬럼이 없어 피드백을 기입하지 못했습니다 (맨 끝에 '피드백' 컬럼을 추가하세요)")


if __name__ == "__main__":
    main()
