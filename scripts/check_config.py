#!/usr/bin/env python3
"""config.yaml 점검. 사용: check_config.py [N기] | --set-pilot N기 "이름1, 이름2, 이름3" """
import json, re, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "config.yaml"
NUM_KEYS = ["verify_range_min", "verify_range_max", "feedback_threshold", "feedback_max_lines"]


def fail(msg):
    print(msg)
    sys.exit(1)


def line_of(text, key):
    for i, ln in enumerate(text.splitlines(), 1):
        if ln.startswith(key):
            return i
    return 0


def load():
    if not CFG.exists():
        fail("config.yaml이 없습니다. config.example.yaml을 복사해 config.yaml을 만드세요.")
    try:
        text = CFG.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        fail("파일을 UTF-8로 저장해 주세요.")
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        ln = f"{mark.line + 1}번째 줄: " if mark else ""
        fail(f"{ln}형식 오류입니다. 콜론 뒤 띄어쓰기를 확인하세요.")
    # 콜론 뒤 띄어쓰기 누락 검사
    for i, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if s and not s.startswith("#") and re.match(r"^[A-Za-z_0-9]+:\S", s):
            fail(f"{i}번째 줄: 콜론 뒤 띄어쓰기를 확인하세요.")
    for k in NUM_KEYS:
        v = data.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            fail(f"{line_of(text, k)}번째 줄: 숫자가 들어가야 합니다 ({k})")
    if data["verify_range_min"] > data["verify_range_max"]:
        fail(f"{line_of(text, 'verify_range_min')}번째 줄: verify_range_min이 verify_range_max보다 클 수 없습니다")
    for k, v in data.items():
        if re.match(r"^pilot_students_\d+$", k) and v not in (None, ""):
            names = [n.strip() for n in str(v).split(",") if n.strip()]
            if len(names) != 3:
                fail(f"{line_of(text, k)}번째 줄: 이름 3명을 쉼표로 구분해 적어 주세요")
    return data, text


def pilot(data, cohort):
    m = re.match(r"^(\d+)기$", cohort)
    key = f"pilot_students_{m.group(1)}" if m else None
    v = data.get(key) if key else None
    return [n.strip() for n in str(v).split(",") if n.strip()] if v else []


def main():
    args = sys.argv[1:]
    if args and args[0] == "--set-pilot":
        if len(args) != 3:
            fail("사용: --set-pilot N기 \"이름1, 이름2, 이름3\"")
        cohort, names = args[1], args[2]
        data, text = load()
        if len([n for n in names.split(",") if n.strip()]) != 3:
            fail("이름 3명을 쉼표로 구분해 적어 주세요")
        key = "pilot_students_" + re.match(r"^(\d+)기$", cohort).group(1)
        lines = text.splitlines()
        new = f"{key}: {', '.join(n.strip() for n in names.split(','))}"
        for i, ln in enumerate(lines):
            if ln.startswith(key + ":"):
                lines[i] = new
                break
        else:
            lines.append(new)
        CFG.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"저장: {new}")
        return
    data, _ = load()
    if args:
        print(json.dumps({"cohort": args[0], "pilot_students": pilot(data, args[0])}, ensure_ascii=False))
    else:
        print("config.yaml 정상")


if __name__ == "__main__":
    main()
