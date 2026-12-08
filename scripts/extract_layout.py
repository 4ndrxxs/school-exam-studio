#!/usr/bin/env python3
"""
Programmatic layout & structured text extractor for Korean school exam papers.
Supports: .hwpx (OWPML XML), .docx (OOXML), .pdf (vector PyMuPDF + scanned OpenCV), .hwp (via guarded COM->HWPX), and images.

Outputs:
  1. layout_profile.json (exact or calibrated margins, B4/A4, 2-col gap/divider, fonts, sizes, line spacing, padding)
  2. extracted_content.json (column-ordered text with inline underline/bold hints, tables, footers, raw measurements)

Usage:
  python extract_layout.py --input "exam.pdf" --out-layout "layout_profile.json" --out-content "extracted_content.json" --level middle
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import statistics
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import cv2
import fitz  # PyMuPDF
import numpy as np
from lxml import etree

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MIDDLE = SKILL_DIR / "resources" / "sample_configs" / "default_layout_middle_b4.json"
DEFAULT_HIGH = SKILL_DIR / "resources" / "sample_configs" / "default_layout_high_b4.json"

HWPUNIT_PER_MM = 283.464567
PT_TO_MM = 25.4 / 72.0
TWIP_TO_MM = 25.4 / 1440.0


PDF_FONT_ALIASES = {
    "HCRBatang": "함초롬바탕",
    "HCRDotum": "함초롬돋움",
    "HANBatang": "함초롬바탕",
    "HANDotum": "함초롬돋움",
    "MalgunGothic": "맑은 고딕",
    "Batang": "바탕",
    "Gulim": "굴림",
    "Dotum": "돋움",
    "HYMyeongJo": "HY신명조",
    "HYGothic": "HY중고딕",
}


def normalize_pdf_font(ps_name: str) -> str:
    clean = ps_name.split("+")[-1].split("-")[0].strip()
    for k, v in PDF_FONT_ALIASES.items():
        if clean.lower().startswith(k.lower()):
            return v
    return clean


def load_baseline(level: str) -> dict:
    p = DEFAULT_MIDDLE if level == "middle" else DEFAULT_HIGH
    return json.loads(p.read_text(encoding="utf-8"))


def classify_paper(w_mm: float, h_mm: float) -> str:
    short_s, long_s = sorted([w_mm, h_mm])
    if abs(short_s - 257.0) < 12 and abs(long_s - 364.0) < 15:
        return "B4"
    if abs(short_s - 210.0) < 10 and abs(long_s - 297.0) < 12:
        return "A4"
    if abs(short_s - 182.0) < 10 and abs(long_s - 257.0) < 12:
        return "B5"
    return f"CUSTOM_{round(w_mm)}x{round(h_mm)}"


def convert_hwp_to_hwpx_com(hwp_path: Path, hwpx_out: Path, timeout_sec: int = 18) -> tuple[bool, str]:
    code = (
        "import sys, pyhwpx\n"
        "src, dst = sys.argv[1], sys.argv[2]\n"
        "hwp = pyhwpx.Hwp(visible=False)\n"
        "try:\n"
        "    hwp.open(src)\n"
        "    hwp.save_as(dst, format='HWPX')\n"
        "finally:\n"
        "    hwp.quit()\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code, str(hwp_path.resolve()), str(hwpx_out.resolve())],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        if proc.returncode == 0 and hwpx_out.exists():
            return True, "ok"
        return False, (proc.stderr or proc.stdout or "COM HWP->HWPX failed").strip()[:300]
    except subprocess.TimeoutExpired:
        return False, f"Hancom COM timed out after {timeout_sec}s"
    except Exception as exc:
        return False, str(exc)


def extract_from_hwpx(path: Path, level: str) -> tuple[dict, dict]:
    layout = load_baseline(level)
    layout["measurement_source"] = f"hwpx_xml_exact:{path.name}"
    layout["confidence"] = "exact_xml"

    ns = {
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hs": "http://www.hancom.co.kr/hwpml/2011/section",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    content = {
        "source_file": str(path),
        "format": "hwpx",
        "is_scanned": False,
        "paragraphs": [],
        "tables": [],
        "footers": [],
        "raw_stats": {},
    }

    with zipfile.ZipFile(path, "r") as z:
        header_root = etree.fromstring(z.read("Contents/header.xml"))

        # Fonts by lang -> id -> face
        fonts: dict[str, dict[str, str]] = {}
        for ff in header_root.findall(".//hh:fontface", ns):
            lang = ff.get("lang", "")
            fonts[lang] = {}
            for f in ff.findall("hh:font", ns):
                fonts[lang][f.get("id", "0")] = f.get("face", "")

        # charPr map
        char_prs: dict[str, dict] = {}
        for cp in header_root.findall(".//hh:charPr", ns):
            cid = cp.get("id", "0")
            height_pt = round(int(cp.get("height", "1000")) / 100.0, 2)
            fref = cp.find("hh:fontRef", ns)
            h_fid = fref.get("hangul", "0") if fref is not None else "0"
            l_fid = fref.get("latin", "0") if fref is not None else "0"
            ratio_el = cp.find("hh:ratio", ns)
            spacing_el = cp.find("hh:spacing", ns)
            ul_el = cp.find("hh:underline", ns)
            char_prs[cid] = {
                "size_pt": height_pt,
                "hangul_font": fonts.get("HANGUL", {}).get(h_fid, ""),
                "latin_font": fonts.get("LATIN", {}).get(l_fid, ""),
                "bold": cp.find("hh:bold", ns) is not None,
                "italic": cp.find("hh:italic", ns) is not None,
                "underline": (ul_el is not None and ul_el.get("type", "NONE") != "NONE"),
                "ratio": int(ratio_el.get("hangul", "100")) if ratio_el is not None else 100,
                "spacing": int(spacing_el.get("hangul", "0")) if spacing_el is not None else 0,
            }

        # paraPr map
        para_prs: dict[str, dict] = {}
        for pp in header_root.findall(".//hh:paraPr", ns):
            pid = pp.get("id", "0")
            ls_el = pp.find(".//hh:lineSpacing", ns)
            ls_val = int(ls_el.get("value", "160")) if ls_el is not None else 160
            ls_type = ls_el.get("type", "PERCENT") if ls_el is not None else "PERCENT"
            margin_el = pp.find(".//hh:margin", ns)
            indent_pt = 0.0
            left_pt = 0.0
            next_pt = 0.0
            if margin_el is not None:
                i_el = margin_el.find("hc:intent", ns)
                l_el = margin_el.find("hc:left", ns)
                n_el = margin_el.find("hc:next", ns)
                if i_el is not None:
                    indent_pt = round(int(i_el.get("value", "0")) / 100.0, 2)
                if l_el is not None:
                    left_pt = round(int(l_el.get("value", "0")) / 100.0, 2)
                if n_el is not None:
                    next_pt = round(int(n_el.get("value", "0")) / 100.0, 2)
            para_prs[pid] = {
                "line_spacing": ls_val,
                "line_spacing_type": ls_type,
                "indent_pt": indent_pt,
                "left_pt": left_pt,
                "next_pt": next_pt,
            }

        # Parse section files
        sec_files = sorted(n for n in z.namelist() if n.startswith("Contents/section") and n.endswith(".xml"))
        char_usage = Counter()
        para_usage = Counter()

        for sf in sec_files:
            sec_root = etree.fromstring(z.read(sf))

            # Page dimensions & margins
            page_pr = sec_root.find(".//hp:pagePr", ns)
            if page_pr is not None:
                w_mm = round(int(page_pr.get("width", "59528")) / HWPUNIT_PER_MM, 2)
                h_mm = round(int(page_pr.get("height", "84186")) / HWPUNIT_PER_MM, 2)
                layout["page"]["width_mm"] = w_mm
                layout["page"]["height_mm"] = h_mm
                layout["page"]["paper_size"] = classify_paper(w_mm, h_mm)
                layout["page"]["orientation"] = "landscape" if w_mm > h_mm else "portrait"
                m_el = page_pr.find("hp:margin", ns)
                if m_el is not None:
                    for key in ("top", "bottom", "left", "right", "header", "footer"):
                        if m_el.get(key) is not None:
                            layout["page"]["margins_mm"][key] = round(int(m_el.get(key)) / HWPUNIT_PER_MM, 2)

            # Column definitions (pick highest colCount > 1 if present)
            col_prs = sec_root.findall(".//hp:colPr", ns)
            best_col = None
            for cp in col_prs:
                cnt = int(cp.get("colCount", "1"))
                if best_col is None or cnt > int(best_col.get("colCount", "1")):
                    best_col = cp
            if best_col is not None:
                layout["columns"]["count"] = int(best_col.get("colCount", "1"))
                gap_hu = int(best_col.get("sameGap", "0"))
                if gap_hu > 0:
                    layout["columns"]["gap_mm"] = round(gap_hu / HWPUNIT_PER_MM, 2)
                col_line = best_col.find("hp:colLine", ns)
                if col_line is not None and col_line.get("type", "NONE") != "NONE":
                    layout["columns"]["separator_line"] = True
                    layout["columns"]["separator_color"] = col_line.get("color", "#000000")

            # Footers
            for ftr in sec_root.findall(".//hp:footer", ns):
                txt = "".join(ftr.xpath(".//hp:t/text()", namespaces=ns)).strip()
                if txt:
                    content["footers"].append(txt)

            # Tables
            for tbl in sec_root.findall(".//hp:tbl", ns):
                rows_data = []
                for tr in tbl.findall("hp:tr", ns):
                    row_cells = []
                    for tc in tr.findall("hp:tc", ns):
                        ctext = "\n".join(
                            "".join(p.xpath(".//hp:t/text()", namespaces=ns)).strip()
                            for p in tc.findall(".//hp:p", ns)
                        ).strip()
                        row_cells.append(ctext)
                    rows_data.append(row_cells)
                content["tables"].append({"rows": len(rows_data), "data": rows_data})

            # Top-level paragraphs (direct children of hs:sec)
            for p in sec_root.findall("hp:p", ns):
                pid = p.get("paraPrIDRef", "0")
                parts = []
                for run in p.findall("hp:run", ns):
                    cid = run.get("charPrIDRef", "0")
                    t_chunks = [t.text for t in run.findall("hp:t", ns) if t.text]
                    if not t_chunks:
                        continue
                    chunk = "".join(t_chunks)
                    char_usage[cid] += len(chunk)
                    cinfo = char_prs.get(cid, {})
                    if cinfo.get("underline"):
                        chunk = f"__{chunk}__"
                    if cinfo.get("bold"):
                        chunk = f"**{chunk}**"
                    parts.append(chunk)
                line_text = "".join(parts).strip()
                if line_text:
                    para_usage[pid] += 1
                    content["paragraphs"].append({"para_pr": pid, "text": line_text})

        # Populate dominant typography from actual character frequency
        if char_usage:
            dom_cid = char_usage.most_common(1)[0][0]
            dom_c = char_prs.get(dom_cid, {})
            if dom_c.get("hangul_font"):
                layout["typography"]["body_hangul_font"] = dom_c["hangul_font"]
            if dom_c.get("latin_font"):
                layout["typography"]["body_latin_font"] = dom_c["latin_font"]
            if dom_c.get("size_pt"):
                layout["typography"]["passage_size_pt"] = dom_c["size_pt"]
                layout["typography"]["question_stem_size_pt"] = dom_c["size_pt"]
                layout["typography"]["choice_size_pt"] = max(8.0, round(dom_c["size_pt"] - 0.5, 1))
            layout["typography"]["char_ratio_percent"] = dom_c.get("ratio", 100)
            layout["typography"]["char_spacing_percent"] = dom_c.get("spacing", 0)

        if para_usage:
            dom_pid = para_usage.most_common(1)[0][0]
            dom_p = para_prs.get(dom_pid, {})
            if dom_p.get("line_spacing_type") == "PERCENT":
                layout["typography"]["line_spacing_percent"] = dom_p["line_spacing"]
                layout["typography"]["passage_line_spacing_percent"] = dom_p["line_spacing"]

        content["raw_stats"] = {
            "top_char_styles": [
                {"charPrID": cid, "chars": cnt, **char_prs.get(cid, {})}
                for cid, cnt in char_usage.most_common(8)
            ],
            "top_para_styles": [
                {"paraPrID": pid, "paras": cnt, **para_prs.get(pid, {})}
                for pid, cnt in para_usage.most_common(6)
            ],
        }

    return layout, content


def extract_from_docx(path: Path, level: str) -> tuple[dict, dict]:
    from docx import Document

    layout = load_baseline(level)
    layout["measurement_source"] = f"docx_ooxml_exact:{path.name}"
    layout["confidence"] = "exact_xml"

    doc = Document(str(path))
    content = {
        "source_file": str(path),
        "format": "docx",
        "is_scanned": False,
        "paragraphs": [],
        "tables": [],
        "footers": [],
        "raw_stats": {},
    }

    w_ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    if doc.sections:
        sec = doc.sections[-1]
        if sec.page_width and sec.page_height:
            w_mm = round(sec.page_width.mm, 2)
            h_mm = round(sec.page_height.mm, 2)
            layout["page"]["width_mm"] = w_mm
            layout["page"]["height_mm"] = h_mm
            layout["page"]["paper_size"] = classify_paper(w_mm, h_mm)
            layout["page"]["orientation"] = "landscape" if w_mm > h_mm else "portrait"
        for attr, key in [
            ("top_margin", "top"),
            ("bottom_margin", "bottom"),
            ("left_margin", "left"),
            ("right_margin", "right"),
            ("header_distance", "header"),
            ("footer_distance", "footer"),
        ]:
            val = getattr(sec, attr, None)
            if val is not None:
                layout["page"]["margins_mm"][key] = round(val.mm, 2)

        for s in doc.sections:
            cols_el = s._sectPr.find("w:cols", w_ns)
            if cols_el is not None:
                num = int(cols_el.get(f"{{{w_ns['w']}}}num", "1"))
                if num >= layout["columns"]["count"] or num > 1:
                    layout["columns"]["count"] = num
                    sp = cols_el.get(f"{{{w_ns['w']}}}space")
                    if sp:
                        layout["columns"]["gap_mm"] = round(int(sp) * TWIP_TO_MM, 2)
                    sep = cols_el.get(f"{{{w_ns['w']}}}sep")
                    layout["columns"]["separator_line"] = sep in ("1", "true", "on")
            if s.footer:
                ft = " ".join(p.text.strip() for p in s.footer.paragraphs if p.text.strip())
                if ft and ft not in content["footers"]:
                    content["footers"].append(ft)

    font_counter = Counter()
    size_counter = Counter()
    ls_values = []

    for p in doc.paragraphs:
        parts = []
        if p.paragraph_format.line_spacing and isinstance(p.paragraph_format.line_spacing, float):
            if 0.8 <= p.paragraph_format.line_spacing <= 3.0:
                ls_values.append(round(p.paragraph_format.line_spacing * 100))
        for r in p.runs:
            txt = r.text
            if not txt:
                continue
            fname = r.font.name
            if fname:
                font_counter[fname] += len(txt)
            if r.font.size:
                size_counter[round(r.font.size.pt, 1)] += len(txt)
            if r.underline:
                txt = f"__{txt}__"
            if r.bold:
                txt = f"**{txt}**"
            parts.append(txt)
        joined = "".join(parts).strip()
        if joined:
            content["paragraphs"].append({"style": p.style.name if p.style else "", "text": joined})

    for tbl in doc.tables:
        rows_data = [[c.text.strip() for c in row.cells] for row in tbl.rows]
        content["tables"].append({"rows": len(rows_data), "data": rows_data})

    if font_counter:
        dom_font = font_counter.most_common(1)[0][0]
        layout["typography"]["body_hangul_font"] = dom_font
        layout["typography"]["body_latin_font"] = dom_font
    if size_counter:
        dom_sz = size_counter.most_common(1)[0][0]
        layout["typography"]["passage_size_pt"] = dom_sz
        layout["typography"]["question_stem_size_pt"] = dom_sz
        layout["typography"]["choice_size_pt"] = max(8.0, round(dom_sz - 0.5, 1))
    if ls_values:
        med_ls = int(round(statistics.median(ls_values)))
        layout["typography"]["line_spacing_percent"] = med_ls
        layout["typography"]["passage_line_spacing_percent"] = med_ls

    content["raw_stats"] = {
        "top_fonts": font_counter.most_common(8),
        "top_sizes_pt": size_counter.most_common(8),
    }
    return layout, content


def estimate_scan_geometry_from_image(img_bgr: np.ndarray, w_mm: float, h_mm: float) -> dict:
    """Measure margins & 2-column split on a scanned exam page using OpenCV projection profiles."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    h_px, w_px = gray.shape
    _, bw = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY_INV)

    row_ink = bw.sum(axis=1) / 255.0
    col_ink = bw.sum(axis=0) / 255.0

    # Ignore 1% outer scan borders
    b_x, b_y = max(5, int(w_px * 0.015)), max(5, int(h_px * 0.015))
    valid_x = np.where(col_ink[b_x : w_px - b_x] > h_px * 0.004)[0] + b_x
    valid_y = np.where(row_ink[b_y : h_px - b_y] > w_px * 0.004)[0] + b_y

    mm_per_px_x = w_mm / w_px
    mm_per_px_y = h_mm / h_px

    margins = {
        "left": round(float(valid_x[0]) * mm_per_px_x, 1) if len(valid_x) else 13.0,
        "right": round(float(w_px - valid_x[-1]) * mm_per_px_x, 1) if len(valid_x) else 13.0,
        "top": round(float(valid_y[0]) * mm_per_px_y, 1) if len(valid_y) else 15.0,
        "bottom": round(float(h_px - valid_y[-1]) * mm_per_px_y, 1) if len(valid_y) else 14.0,
    }

    # Detect central column gutter or vertical divider line in middle 42%..58% band (below top 22% header)
    body_bw = bw[int(h_px * 0.22) : int(h_px * 0.90), :]
    mid_l, mid_r = int(w_px * 0.44), int(w_px * 0.56)
    mid_col = body_bw[:, mid_l:mid_r].sum(axis=0) / 255.0
    body_h = body_bw.shape[0]
    has_divider = bool(mid_col.max() > body_h * 0.55) if len(mid_col) else False
    # Check low-ink gutter around center (excluding a thin divider line of <= 6px)
    low_cols = int((mid_col < body_h * 0.03).sum())
    is_two_col = has_divider or (low_cols * mm_per_px_x >= 4.0)

    return {
        "margins_mm": margins,
        "columns_detected": 2 if is_two_col else 1,
        "separator_line_detected": has_divider,
        "estimated_gap_mm": round(max(6.0, min(14.0, low_cols * mm_per_px_x)), 1) if is_two_col else 0.0,
    }


def extract_from_pdf(path: Path, level: str) -> tuple[dict, dict]:
    layout = load_baseline(level)
    doc = fitz.open(str(path))

    first_rect = doc[0].rect
    w_mm = round(first_rect.width * PT_TO_MM, 2)
    h_mm = round(first_rect.height * PT_TO_MM, 2)
    layout["page"]["width_mm"] = w_mm
    layout["page"]["height_mm"] = h_mm
    layout["page"]["paper_size"] = classify_paper(w_mm, h_mm)
    layout["page"]["orientation"] = "landscape" if w_mm > h_mm else "portrait"

    total_chars = sum(len(p.get_text("text").strip()) for p in doc)
    avg_chars = total_chars / max(1, len(doc))
    is_scanned = avg_chars < 80

    content = {
        "source_file": str(path),
        "format": "pdf",
        "page_count": len(doc),
        "is_scanned": is_scanned,
        "avg_chars_per_page": round(avg_chars, 1),
        "pages": [],
        "raw_stats": {},
    }

    if is_scanned:
        layout["measurement_source"] = f"pdf_scanned_cv_estimated:{path.name}"
        layout["confidence"] = "estimated_from_scan"
        geom_samples = []
        for idx, page in enumerate(doc):
            if idx < 4:  # sample up to 4 pages for robust geometry estimate
                pix = page.get_pixmap(dpi=150, alpha=False)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                geom_samples.append(estimate_scan_geometry_from_image(bgr, w_mm, h_mm))
            content["pages"].append({
                "page": idx + 1,
                "text": page.get_text("text").strip(),
                "note": "Scanned page — MUST inspect rendered PNG visually with read_file for exact text & typography.",
            })
        if geom_samples:
            for k in ("left", "right", "top", "bottom"):
                layout["page"]["margins_mm"][k] = round(statistics.median(g["margins_mm"][k] for g in geom_samples), 1)
            layout["columns"]["count"] = 2 if sum(g["columns_detected"] == 2 for g in geom_samples) >= len(geom_samples) / 2 else 1
            layout["columns"]["separator_line"] = any(g["separator_line_detected"] for g in geom_samples)
            gaps = [g["estimated_gap_mm"] for g in geom_samples if g["estimated_gap_mm"] > 0]
            if gaps:
                layout["columns"]["gap_mm"] = round(statistics.median(gaps), 1)
        content["raw_stats"] = {"scan_geometry_samples": geom_samples}
        doc.close()
        return layout, content

    # Vector PDF: exact span, drawing, column, and baseline spacing analysis
    layout["measurement_source"] = f"pdf_vector_pymupdf:{path.name}"
    layout["confidence"] = "high_vector_pdf"

    font_counter = Counter()
    size_counter = Counter()
    line_ratios = []
    min_x, max_x, min_y, max_y = first_rect.width, 0.0, first_rect.height, 0.0
    two_col_votes = 0
    sep_line_votes = 0
    col_gaps_pt = []

    for p_idx, page in enumerate(doc):
        pw, ph = page.rect.width, page.rect.height
        mid_x = pw / 2.0

        # Detect vertical center divider line and horizontal underline segments from vector drawings
        underlines = []
        has_center_vline = False
        for d in page.get_drawings():
            r = d.get("rect")
            if r is None:
                continue
            dw, dh = r.width, r.height
            if dw < 2.5 and dh > ph * 0.35 and abs((r.x0 + r.x1) / 2.0 - mid_x) < pw * 0.05:
                has_center_vline = True
            if dh < 2.2 and 6.0 <= dw <= pw * 0.42:
                underlines.append(r)
        if has_center_vline:
            sep_line_votes += 1

        tdict = page.get_text("dict")
        left_lines, right_lines, full_lines = [], [], []
        left_max_x, right_min_x = 0.0, pw

        for blk in tdict.get("blocks", []):
            if blk.get("type", 0) != 0:
                continue
            for ln in blk.get("lines", []):
                lb = ln["bbox"]
                spans = ln.get("spans", [])
                if not spans:
                    continue
                # Build formatted line text
                pieces = []
                line_sizes = []
                for sp in spans:
                    st = sp.get("text", "")
                    if not st:
                        continue
                    fname = sp.get("font", "")
                    fsz = round(sp.get("size", 10.0), 1)
                    flags = sp.get("flags", 0)
                    is_bold = bool(flags & 16) or ("bold" in fname.lower())
                    font_counter[fname] += len(st)
                    size_counter[fsz] += len(st)
                    line_sizes.append(fsz)

                    sb = fitz.Rect(sp["bbox"])
                    is_ul = any(
                        abs(u.y0 - sb.y1) <= 3.5 and min(u.x1, sb.x1) - max(u.x0, sb.x0) >= max(4.0, sb.width * 0.5)
                        for u in underlines
                    )
                    seg = st
                    if is_ul and st.strip():
                        seg = f"__{seg}__"
                    if is_bold and st.strip():
                        seg = f"**{seg}**"
                    pieces.append(seg)

                text = "".join(pieces).strip()
                if not text:
                    continue
                min_x = min(min_x, lb[0])
                max_x = max(max_x, lb[2])
                min_y = min(min_y, lb[1])
                max_y = max(max_y, lb[3])

                entry = {"y0": lb[1], "y1": lb[3], "x0": lb[0], "x1": lb[2], "size": statistics.median(line_sizes), "text": text}
                # Classify line into full-width (header/footer), left col, or right col
                if lb[0] < mid_x - 10 and lb[2] > mid_x + 10:
                    full_lines.append(entry)
                elif (lb[0] + lb[2]) / 2.0 < mid_x:
                    left_lines.append(entry)
                    if lb[1] > ph * 0.14 and lb[3] < ph * 0.92:
                        left_max_x = max(left_max_x, lb[2])
                else:
                    right_lines.append(entry)
                    if lb[1] > ph * 0.14 and lb[3] < ph * 0.92:
                        right_min_x = min(right_min_x, lb[0])

        if len(left_lines) >= 5 and len(right_lines) >= 5:
            two_col_votes += 1
            if right_min_x > left_max_x > 0:
                col_gaps_pt.append(right_min_x - left_max_x)

        # Compute calibrated line spacing percentages within each column
        # (Word/Hangul 100% single line height for Korean fonts is ~1.30 * font_pt)
        for col in (left_lines, right_lines):
            col.sort(key=lambda e: e["y0"])
            for a, b in zip(col, col[1:]):
                dy = b["y0"] - a["y0"]
                if a["size"] > 6 and 1.15 * a["size"] <= dy <= 2.4 * a["size"]:
                    calibrated = int(round((dy / (a["size"] * 1.32)) * 100))
                    if 115 <= calibrated <= 190:
                        line_ratios.append(calibrated)

        full_lines.sort(key=lambda e: e["y0"])
        header_lines = [e["text"] for e in full_lines if e["y0"] < ph * 0.25]
        footer_lines = [e["text"] for e in full_lines if e["y0"] >= ph * 0.85]
        body_ordered = (
            header_lines
            + ["[LEFT COLUMN]"]
            + [e["text"] for e in left_lines]
            + ["[RIGHT COLUMN]"]
            + [e["text"] for e in right_lines]
            + (["[FOOTER]"] + footer_lines if footer_lines else [])
        )
        content["pages"].append({
            "page": p_idx + 1,
            "has_center_divider": has_center_vline,
            "ordered_text": "\n".join(body_ordered),
        })

    if min_x < max_x:
        layout["page"]["margins_mm"]["left"] = round(max(6.0, min_x * PT_TO_MM), 1)
        layout["page"]["margins_mm"]["right"] = round(max(6.0, (first_rect.width - max_x) * PT_TO_MM), 1)
    if min_y < max_y:
        layout["page"]["margins_mm"]["top"] = round(max(6.0, min_y * PT_TO_MM), 1)
        layout["page"]["margins_mm"]["bottom"] = round(max(6.0, (first_rect.height - max_y) * PT_TO_MM), 1)

    layout["columns"]["count"] = 2 if two_col_votes > 0 else 1
    layout["columns"]["separator_line"] = sep_line_votes > 0
    if col_gaps_pt:
        layout["columns"]["gap_mm"] = round(max(5.0, min(18.0, statistics.median(col_gaps_pt) * PT_TO_MM)), 1)

    if font_counter:
        dom_font = normalize_pdf_font(font_counter.most_common(1)[0][0])
        layout["typography"]["body_hangul_font"] = dom_font
        layout["typography"]["body_latin_font"] = dom_font
    if size_counter:
        dom_sz = size_counter.most_common(1)[0][0]
        layout["typography"]["passage_size_pt"] = dom_sz
        layout["typography"]["question_stem_size_pt"] = dom_sz
        layout["typography"]["choice_size_pt"] = max(8.0, round(dom_sz - 0.5, 1))
    if line_ratios:
        med_ls = int(round(statistics.median(line_ratios)))
        layout["typography"]["line_spacing_percent"] = med_ls
        layout["typography"]["passage_line_spacing_percent"] = med_ls

    content["raw_stats"] = {
        "top_fonts": font_counter.most_common(10),
        "top_sizes_pt": size_counter.most_common(10),
        "median_line_spacing_pct": int(round(statistics.median(line_ratios))) if line_ratios else None,
        "two_col_pages": two_col_votes,
        "separator_line_pages": sep_line_votes,
    }
    doc.close()
    return layout, content


def extract_from_image(path: Path, level: str) -> tuple[dict, dict]:
    layout = load_baseline(level)
    layout["measurement_source"] = f"image_cv_estimated:{path.name}"
    layout["confidence"] = "estimated_from_scan"
    data = np.fromfile(str(path), dtype=np.uint8)
    bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
    geom = estimate_scan_geometry_from_image(bgr, layout["page"]["width_mm"], layout["page"]["height_mm"])
    for k in ("left", "right", "top", "bottom"):
        layout["page"]["margins_mm"][k] = geom["margins_mm"][k]
    layout["columns"]["count"] = geom["columns_detected"]
    layout["columns"]["separator_line"] = geom["separator_line_detected"]
    if geom["estimated_gap_mm"] > 0:
        layout["columns"]["gap_mm"] = geom["estimated_gap_mm"]
    content = {
        "source_file": str(path),
        "format": "image",
        "is_scanned": True,
        "note": "Image input — MUST inspect visually with read_file to transcribe and analyze every question.",
        "raw_stats": geom,
    }
    return layout, content


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract exact layout metrics & text from Korean school exams")
    parser.add_argument("--input", required=True, help="Exam file path (.hwpx, .hwp, .docx, .pdf, image)")
    parser.add_argument("--out-layout", required=True, help="Output layout_profile.json path")
    parser.add_argument("--out-content", required=True, help="Output extracted_content.json path")
    parser.add_argument("--level", choices=["middle", "high"], default="middle", help="School level baseline")
    parser.add_argument("--use-com", action="store_true", help="Allow Hancom COM conversion for legacy .hwp")
    args = parser.parse_args()

    src = Path(args.input).expanduser().resolve()
    if not src.exists():
        print(json.dumps({"error": f"File not found: {src}"}, ensure_ascii=False))
        return 1

    ext = src.suffix.lower()
    if ext == ".hwpx":
        layout, content = extract_from_hwpx(src, args.level)
    elif ext == ".docx":
        layout, content = extract_from_docx(src, args.level)
    elif ext == ".pdf":
        layout, content = extract_from_pdf(src, args.level)
    elif ext == ".hwp":
        if args.use_com:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_hwpx = Path(tmp) / f"{src.stem}.hwpx"
                ok, msg = convert_hwp_to_hwpx_com(src, tmp_hwpx)
                if ok:
                    layout, content = extract_from_hwpx(tmp_hwpx, args.level)
                    layout["measurement_source"] = f"hwp_via_com_hwpx:{src.name}"
                else:
                    layout = load_baseline(args.level)
                    layout["confidence"] = "fallback_default"
                    content = {"source_file": str(src), "format": "hwp", "error": msg}
        else:
            layout = load_baseline(args.level)
            layout["confidence"] = "fallback_default"
            content = {
                "source_file": str(src),
                "format": "hwp",
                "warning": "Pass --use-com (when Hangul is active) or save as .hwpx/.pdf for exact XML extraction.",
            }
    elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"):
        layout, content = extract_from_image(src, args.level)
    else:
        print(json.dumps({"error": f"Unsupported file extension: {ext}"}, ensure_ascii=False))
        return 1

    out_layout = Path(args.out_layout).expanduser().resolve()
    out_content = Path(args.out_content).expanduser().resolve()
    out_layout.parent.mkdir(parents=True, exist_ok=True)
    out_content.parent.mkdir(parents=True, exist_ok=True)

    out_layout.write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    out_content.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "status": "ok",
        "measurement_source": layout.get("measurement_source"),
        "confidence": layout.get("confidence"),
        "paper_size": layout["page"]["paper_size"],
        "columns": layout["columns"]["count"],
        "separator_line": layout["columns"]["separator_line"],
        "body_font": layout["typography"]["body_hangul_font"],
        "passage_size_pt": layout["typography"]["passage_size_pt"],
        "line_spacing_percent": layout["typography"]["line_spacing_percent"],
        "is_scanned": content.get("is_scanned", False),
        "out_layout": str(out_layout),
        "out_content": str(out_content),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
