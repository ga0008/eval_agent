#!/usr/bin/env python3
"""PPT 추출: slides.md, diagrams.json, images/, header.json, rendered/ (필요한 슬라이드만).
사용: extract_ppt.py <pptx> <출력 ppt 폴더>"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PIC_RATIO, MIN_CHARS, NEAR_IN = 0.30, 30, 0.15
SOFFICE = ["soffice", "/Applications/LibreOffice.app/Contents/MacOS/soffice"]


def walk(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(sh.shapes)


def abs_pos(sh, off=(0, 0)):
    return (sh.left or 0) + off[0], (sh.top or 0) + off[1]


def collect(slide):
    boxes, conns, texts, pics, smart = [], [], [], [], False
    for sh in walk(slide.shapes):
        el = sh._element
        tag = el.tag.split("}")[1]
        if tag == "cxnSp":
            st = el.find(f".//{NS_A}stCxn"); en = el.find(f".//{NS_A}endCxn")
            conns.append({"sid": int(st.get("id")) if st is not None else None,
                          "eid": int(en.get("id")) if en is not None else None,
                          "x1": sh.begin_x if hasattr(sh, "begin_x") else None, "y1": sh.begin_y if hasattr(sh, "begin_y") else None,
                          "x2": sh.end_x if hasattr(sh, "end_x") else None, "y2": sh.end_y if hasattr(sh, "end_y") else None})
            continue
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            pics.append(sh); continue
        if b"dgm" in el.xml.encode()[:2000] and tag == "graphicFrame":
            smart = True
        txt = ""
        if sh.has_text_frame:
            txt = "\n".join(p.text for p in sh.text_frame.paragraphs).strip()
        elif getattr(sh, "has_table", False) and sh.has_table:
            txt = "\n".join(" | ".join(c.text.strip() for c in r.cells) for r in sh.table.rows)
        if txt:
            texts.append((sh.top or 0, sh.left or 0, txt))
            if sh.has_text_frame:
                boxes.append({"id": sh.shape_id, "text": " ".join(txt.split()), "x": sh.left or 0, "y": sh.top or 0,
                              "w": sh.width or 0, "h": sh.height or 0})
    return boxes, conns, texts, pics, smart


def nearest(boxes, x, y, tol):
    best, bd = None, None
    for b in boxes:
        dx = max(b["x"] - x, 0, x - (b["x"] + b["w"])); dy = max(b["y"] - y, 0, y - (b["y"] + b["h"]))
        d = (dx * dx + dy * dy) ** 0.5
        if bd is None or d < bd:
            best, bd = b, d
    return best, (bd is not None and bd <= tol)


def find_soffice():
    for c in SOFFICE:
        if shutil.which(c) or Path(c).exists():
            return shutil.which(c) or c
    return None


def render(pptx, slides, out):
    soffice = find_soffice()
    if not soffice:
        return "LibreOffice(soffice) 없음: 이미지 변환 생략"
    tmp = Path(tempfile.mkdtemp())
    try:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(pptx)],
                       check=True, capture_output=True, timeout=300)
        pdf = next(tmp.glob("*.pdf"))
        out.mkdir(parents=True, exist_ok=True)
        try:
            import fitz  # PyMuPDF (pip 설치, pdftoppm 불필요)
            doc = fitz.open(pdf)
            for n in slides:
                if n <= len(doc):
                    doc[n - 1].get_pixmap(dpi=110).save(str(out / f"s{n:02d}.png"))
        except ImportError:
            if not shutil.which("pdftoppm"):
                return "PyMuPDF·pdftoppm 없음: 이미지 변환 생략"
            for n in slides:
                subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", str(n), "-l", str(n), "-singlefile", str(pdf), str(out / f"s{n:02d}")], check=True, capture_output=True)
        return None
    except Exception as e:
        return f"이미지 변환 실패: {e}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(pptx, outdir):
    pptx, outdir = Path(pptx), Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "images").mkdir(exist_ok=True)
    prs = Presentation(str(pptx))
    W, H = prs.slide_width, prs.slide_height
    md, diagrams, need_render, total_chars = [], {}, [], 0
    inch = Emu(914400)
    for n, slide in enumerate(prs.slides, 1):
        boxes, conns, texts, pics, smart = collect(slide)
        texts.sort(key=lambda t: (t[0], t[1]))
        body = "\n".join(t[2] for t in texts)
        notes = slide.notes_slide.notes_text_frame.text.strip() if slide.has_notes_slide and slide.notes_slide.notes_text_frame else ""
        if notes:
            body += f"\n[노트] {notes}"
        total_chars += len(body.replace("\n", "").replace(" ", ""))
        by_id = {b["id"]: b for b in boxes}
        edges, uncertain = [], 0
        tol = int(NEAR_IN * 914400)
        for c in conns:
            frm, to, certain = by_id.get(c["sid"]), by_id.get(c["eid"]), True
            if frm is None or to is None:
                if c["x1"] is None:
                    continue
                f2, ok1 = nearest(boxes, c["x1"], c["y1"], tol); t2, ok2 = nearest(boxes, c["x2"], c["y2"], tol)
                frm, to, certain = frm or f2, to or t2, bool(ok1 and ok2)
            if frm and to:
                edges.append({"from": frm["id"], "to": to["id"], "certain": certain})
                uncertain += (not certain)
        if boxes or edges:
            diagrams[n] = {"boxes": boxes, "edges": edges, "smartart": smart}
        pic_lines, big_pic = [], False
        for k, p in enumerate(pics, 1):
            try:
                ext = p.image.ext
                fn = outdir / "images" / f"s{n:02d}_{k}.{ext}"
                fn.write_bytes(p.image.blob)
                ratio = ((p.width or 0) * (p.height or 0)) / (W * H)
                big_pic |= ratio >= PIC_RATIO
                pic_lines.append(f"그림: ppt/images/{fn.name} (슬라이드 면적의 {ratio*100:.0f}%)")
            except Exception:
                pass
        reason = uncertain > 0 or (big_pic and len(body) < MIN_CHARS) or smart
        if reason:
            need_render.append(n)
        lines = [f"## 슬라이드 {n}", body]
        if boxes or edges:
            lines.append(f"도식: 박스 {len(boxes)}개, 연결 {len(edges)}개 (불확실 {uncertain}) → diagrams.json")
        lines += pic_lines
        if reason:
            lines.append(f"이미지 변환: ppt/rendered/s{n:02d}.png")
        md.append("\n".join(lines))
        if n == 1:
            hdr = [t[2] for t in texts if t[1] >= W * 0.5 and t[0] <= H * 0.3]
            (outdir / "header.json").write_text(json.dumps({"raw": " ".join(hdr)}, ensure_ascii=False), encoding="utf-8")
    note = render(pptx, need_render, outdir / "rendered") if need_render else None
    rendered_ok = (outdir / "rendered").exists() and any((outdir / "rendered").glob("*.png"))
    if not rendered_ok:  # 변환 못 했으면 md의 변환 안내 줄을 제거하고 사유를 남김
        md = [m.replace("\n이미지 변환: ppt/rendered/", "\n(이미지 변환 필요, 도구 없음) ppt/rendered/") for m in md]
    (outdir / "slides.md").write_text("\n\n".join(md) + "\n", encoding="utf-8")
    (outdir / "diagrams.json").write_text(json.dumps(diagrams, ensure_ascii=False, indent=1), encoding="utf-8")
    info = {"slides": len(prs.slides), "chars": total_chars, "need_render": need_render, "rendered": rendered_ok, "render_note": note}
    (outdir / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
