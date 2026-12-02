"""에이전트 결과 JSON 스키마와 검증 (훅·validate.py 공유)."""
import json, sys
import unicodedata
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent

S = {"type": "string"}
SN = {"type": ["string", "null"]}
EVID = {"type": "object", "required": ["file", "lines", "note"],
        "properties": {"file": S, "lines": {"type": ["string", "integer"]}, "note": S}}
SRC_EVID = {"type": "object", "required": ["source"],
            "properties": {"source": {"enum": ["ppt", "code"]}, "slide": {"type": "integer"},
                           "file": S, "lines": {"type": ["string", "integer"]}}}
SUSP_PPT = {"type": "array", "items": {"type": "object", "required": ["slide", "text"],
                                       "properties": {"slide": {"type": "integer"}, "text": S}}}
SUSP_CODE = {"type": "array", "items": {"type": "object", "required": ["file", "text"],
                                        "properties": {"file": S, "lines": {"type": ["string", "integer"]}, "text": S}}}

PPT_FEATURES = {
    "type": "object", "required": ["student", "features", "workflow", "screens", "tests", "suspicious_text"],
    "properties": {
        "student": S,
        "features": {"type": "array", "items": {
            "type": "object", "required": ["id", "name", "description", "quote", "slides", "problem", "reason", "rubric_subitems"],
            "properties": {"id": S, "name": S, "description": S, "quote": S,
                           "slides": {"type": "array", "items": {"type": "integer"}},
                           "problem": SN, "reason": SN,
                           "rubric_subitems": {"type": "array", "items": S}}}},
        "workflow": {"type": "object", "required": ["slides", "nodes", "edges", "branches"],
                     "properties": {"slides": {"type": "array", "items": {"type": "integer"}},
                                    "nodes": {"type": "array", "items": S},
                                    "edges": {"type": "array", "items": {
                                        "type": "object", "required": ["from", "to", "certain"],
                                        "properties": {"from": S, "to": S, "certain": {"type": "boolean"}}}},
                                    "branches": {"type": "array", "items": S}}},
        "screens": {"type": "array", "items": {"type": "object", "required": ["slide", "image", "shows"],
                                               "properties": {"slide": {"type": "integer"}, "image": S, "shows": S}}},
        "tests": {"type": "array", "items": {"type": "object", "required": ["slide", "description"],
                                             "properties": {"slide": {"type": "integer"}, "description": S}}},
        "suspicious_text": SUSP_PPT}}

CODE_FINDINGS = {
    "type": "object",
    "required": ["student", "entry_points", "features", "code_only_features", "langgraph", "workflow_diff",
                 "design_facts", "referenced_files", "suspicious_text"],
    "properties": {
        "student": S, "entry_points": {"type": "array", "items": S},
        "features": {"type": "array", "items": {
            "type": "object", "required": ["feature_id", "implemented", "connected", "call_path", "evidence", "note"],
            "properties": {"feature_id": S, "implemented": {"type": "boolean"}, "connected": {"type": "boolean"},
                           "call_path": S, "evidence": {"type": "array", "items": EVID}, "note": S}}},
        "code_only_features": {"type": "array", "items": {
            "type": "object", "required": ["name", "rubric_subitems", "connected", "evidence"],
            "properties": {"name": S, "rubric_subitems": {"type": "array", "items": S},
                           "connected": {"type": "boolean"}, "evidence": {"type": "array", "items": EVID}}}},
        "langgraph": {"type": "object", "required": ["nodes", "edges", "conditional_edges", "entry"],
                      "properties": {"nodes": {"type": "array", "items": S}, "edges": {"type": "array", "items": S},
                                     "conditional_edges": {"type": "array", "items": S}, "entry": S}},
        "workflow_diff": {"type": "array", "items": S},
        "design_facts": {"type": "array", "items": {
            "type": "object", "required": ["topic", "fact", "evidence"],
            "properties": {"topic": S, "fact": S, "evidence": {"type": "array", "items": EVID}}}},
        "referenced_files": {"type": "array", "items": {
            "type": "object", "required": ["path", "read", "reason"],
            "properties": {"path": S, "read": {"type": "boolean"}, "reason": S}}},
        "suspicious_text": SUSP_CODE}}

SCORE = {
    "type": "object", "required": ["student", "subitems", "bonus", "ambiguous"],
    "properties": {
        "student": S,
        "subitems": {"type": "array", "items": {
            "type": "object", "required": ["id", "level", "reason", "evidence", "mismatch", "deduction"],
            "properties": {"id": S, "level": {"enum": ["full", "half", "zero", "not_needed"]}, "reason": S,
                           "evidence": {"type": "array", "items": SRC_EVID}, "mismatch": SN, "deduction": SN}}},
        "bonus": {"type": "array", "items": {
            "type": "object", "required": ["id", "level", "reason", "evidence"],
            "properties": {"id": S, "level": {"enum": ["implemented_connected", "planned_only", "code_only", "none"]},
                           "reason": S, "evidence": {"type": "array", "items": SRC_EVID}}}},
        "ambiguous": {"type": "array", "items": {"type": "object", "required": ["target", "note"],
                                                 "properties": {"target": S, "note": S}}}}}

VERIFY = {
    "type": "object", "required": ["student", "reasons", "checked", "changes", "remaining_ambiguous", "suspicious_text"],
    "properties": {
        "student": S,
        "reasons": {"type": "array", "items": {"enum": ["boundary", "zero", "ambiguous"]}},
        "checked": {"type": "array", "items": S},
        "changes": {"type": "array", "items": {
            "type": "object", "required": ["target", "level_before", "level_after", "reason", "evidence"],
            "properties": {"target": S, "level_before": S, "level_after": S, "reason": S,
                           "evidence": {"type": "array", "items": SRC_EVID}, "deduction": SN}}},
        "remaining_ambiguous": {"type": "array", "items": {"type": "object", "required": ["target", "note"],
                                                           "properties": {"target": S, "note": S}}},
        "suspicious_text": {"type": "array"}}}

SCHEMAS = {"ppt_features.json": PPT_FEATURES, "code_findings.json": CODE_FINDINGS,
           "score.json": SCORE, "verify.json": VERIFY}


def load_rubric(cohort):
    return yaml.safe_load((ROOT / "rubrics" / f"{cohort}.yaml").read_text(encoding="utf-8"))


def cohort_of(path: Path):
    for part in path.parts:
        p = unicodedata.normalize("NFC", part)
        if p.endswith("기") and p[:-1].isdigit():
            return p
    return None


def validate_file(path):
    """오류 문자열 리스트 반환 (비어 있으면 통과)."""
    path = Path(path).resolve()
    name = path.name
    if name not in SCHEMAS:
        return [f"{name}: 검증 대상이 아닌 파일"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"{name}: JSON 파싱 실패 ({e})"]
    errs = []
    for e in sorted(Draft202012Validator(SCHEMAS[name]).iter_errors(data), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in e.path) or "(최상위)"
        errs.append(f"{name}: {loc}: {e.message}")
    if errs:
        return errs
    cohort = cohort_of(path)
    try:
        rub = load_rubric(cohort) if cohort else None
    except Exception:
        rub = None
    if rub:
        subs = {s["id"]: s for it in rub["items"] for s in it["subitems"]}
        bonus_ids = [b["id"] for b in rub["bonus"]["items"]]
        if name == "score.json":
            ids = [s["id"] for s in data["subitems"]]
            if sorted(ids) != sorted(subs):
                errs.append(f"score.json: 세부항목 id가 루브릭과 정확히 일치해야 합니다 (필요: {sorted(subs)}, 현재: {sorted(ids)})")
            bids = [b["id"] for b in data["bonus"]]
            if sorted(bids) != sorted(bonus_ids):
                errs.append(f"score.json: 가산점 id가 루브릭과 정확히 일치해야 합니다 (필요: {sorted(bonus_ids)}, 현재: {sorted(bids)})")
            for s in data["subitems"]:
                if s["level"] in ("zero", "half") and not s["deduction"]:
                    errs.append(f"score.json: {s['id']}: level이 {s['level']}이면 deduction 필수")
                if s["mismatch"] and s["level"] != "zero":
                    errs.append(f"score.json: {s['id']}: mismatch가 있으면 level은 zero여야 합니다")
                if s["level"] == "not_needed" and not subs.get(s["id"], {}).get("optional"):
                    errs.append(f"score.json: {s['id']}: not_needed는 optional 세부항목에만 허용")
        if name == "verify.json":
            for c in data["changes"]:
                if c["target"] not in subs and c["target"] not in bonus_ids:
                    errs.append(f"verify.json: changes target '{c['target']}'이 루브릭 id가 아닙니다")
                allowed = ["full", "half", "zero", "not_needed"] if c["target"] in subs else \
                    ["implemented_connected", "planned_only", "code_only", "none"]
                if c["level_after"] not in allowed:
                    errs.append(f"verify.json: {c['target']}: level_after '{c['level_after']}' 허용 값 아님 {allowed}")
                if c["level_after"] in ("zero", "half") and not c.get("deduction"):
                    errs.append(f"verify.json: {c['target']}: level_after가 {c['level_after']}이면 deduction 필수")
    if not errs:
        if name == "ppt_features.json":
            for f in data["features"]:
                if not f["slides"]:
                    errs.append(f"ppt_features.json: 기능 {f['id']}: slides가 1개 이상이어야 합니다")
        if name == "code_findings.json":
            for f in data["features"]:
                if f["implemented"] and not f["evidence"]:
                    errs.append(f"code_findings.json: {f['feature_id']}: implemented=true이면 evidence 필수")
            for f in data["code_only_features"]:
                if not f["evidence"]:
                    errs.append(f"code_findings.json: code_only_features '{f['name']}': evidence 필수")
        if name == "score.json":
            for x in data["subitems"]:
                if x["level"] in ("full", "half") and not x["evidence"]:
                    errs.append(f"score.json: {x['id']}: level={x['level']}이면 evidence 1개 이상 필수")
                if x["level"] == "zero" and not x["evidence"] and not x["reason"].strip():
                    errs.append(f"score.json: {x['id']}: zero이면 evidence 또는 reason 필수")
            for b in data["bonus"]:
                if b["level"] != "none" and not b["evidence"]:
                    errs.append(f"score.json: {b['id']}: level={b['level']}이면 evidence 1개 이상 필수")
        if name == "verify.json":
            for c in data["changes"]:
                if not c["evidence"]:
                    errs.append(f"verify.json: changes {c['target']}: evidence 1개 이상 필수")
    return errs
