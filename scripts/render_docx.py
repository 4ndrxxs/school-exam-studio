#!/usr/bin/env python3
"""
Production-grade editable MS Word (.docx) renderer for school-exam-studio.
Supports ALL 4 deliverables:
  --mode exam               : Student exam paper (exact B4/A4, 2-col + divider, header table, boxes, underlines, academy footer)
  --mode answer_key         : Teacher answer key + detailed explanations + examiner intent + modification notes
  --mode prediction_report  : New scope prediction matrix & priority writing targets report
  --mode school_report      : School historical exam analysis comprehensive report (for teachers/parents)

Usage:
  python render_docx.py --mode exam --input exam_paper.json --layout layout_profile.json --out out.docx
  python render_docx.py --mode answer_key --input exam_paper.json --layout layout_profile.json --out ans.docx
  python render_docx.py --mode prediction_report --input prediction_report.json --layout layout_profile.json --out pred.docx
  python render_docx.py --mode school_report --input school_report.json --layout layout_profile.json --out school.docx
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt, RGBColor

CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
TOKEN_RE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\^\^[^^]+\^\^|\*[^*\n]+\*)")


def mm_to_twip(mm: float) -> int:
    return int(round(mm * 1440.0 / 25.4))


def set_run_font(
    run,
    hangul_font: str,
    latin_font: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    superscript: bool = False,
    color_hex: str | None = None,
) -> None:
    run.font.name = latin_font or hangul_font
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    run.font.superscript = superscript
    if color_hex:
        c = color_hex.lstrip("#")
        run.font.color.rgb = RGBColor(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), latin_font or hangul_font)
    rFonts.set(qn("w:hAnsi"), latin_font or hangul_font)
    rFonts.set(qn("w:eastAsia"), hangul_font)
    rFonts.set(qn("w:cs"), latin_font or hangul_font)


def add_formatted_text(
    para,
    text: str,
    hangul_font: str,
    latin_font: str,
    size_pt: float,
    base_bold: bool = False,
    color_hex: str | None = None,
) -> None:
    pos = 0
    for m in TOKEN_RE.finditer(text):
        if m.start() > pos:
            r = para.add_run(text[pos : m.start()])
            set_run_font(r, hangul_font, latin_font, size_pt, bold=base_bold, color_hex=color_hex)
        tok = m.group(0)
        b, it, ul, sup = base_bold, False, False, False
        inner = tok
        if tok.startswith("**") and tok.endswith("**"):
            inner = tok[2:-2]
            b = True
        elif tok.startswith("__") and tok.endswith("__"):
            inner = tok[2:-2]
            ul = True
        elif tok.startswith("^^") and tok.endswith("^^"):
            inner = tok[2:-2]
            sup = True
        elif tok.startswith("*") and tok.endswith("*"):
            inner = tok[1:-1]
            it = True
        # Support nested underline inside bold or bold inside underline
        if inner.startswith("__") and inner.endswith("__"):
            inner = inner[2:-2]
            ul = True
        elif inner.startswith("**") and inner.endswith("**"):
            inner = inner[2:-2]
            b = True
        r = para.add_run(inner)
        set_run_font(r, hangul_font, latin_font, size_pt, bold=b, italic=it, underline=ul, superscript=sup, color_hex=color_hex)
        pos = m.end()
    if pos < len(text):
        r = para.add_run(text[pos:])
        set_run_font(r, hangul_font, latin_font, size_pt, bold=base_bold, color_hex=color_hex)


def set_cell_shading(cell, fill_hex: str) -> None:
    color = fill_hex.lstrip("#")
    if color.upper() in ("FFFFFF", "NONE", ""):
        return
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top_mm: float, bottom_mm: float, left_mm: float, right_mm: float) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top_mm), ("bottom", bottom_mm), ("left", left_mm), ("right", right_mm)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(mm_to_twip(val)))
        el.set(qn("w:type"), "dxa")
        tcMar.append(el)
    tcPr.append(tcMar)


def set_table_borders(table, border_val: str = "single", sz: str = "4", color: str = "000000") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="{border_val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_table_outer_box(table, sz: str = "6", color: str = "000000") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="none"/>'
        f'<w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_table_borderless(table) -> None:
    set_table_borders(table, border_val="none", sz="0", color="auto")


def set_table_width_pct(table, pct_fifths: int = 5000) -> None:
    tblPr = table._tbl.tblPr
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(pct_fifths))
    tblW.set(qn("w:type"), "pct")
    tblPr.append(tblW)


def set_section_columns(section, count: int, gap_mm: float, sep: bool) -> None:
    sectPr = section._sectPr
    old = sectPr.find(qn("w:cols"))
    if old is not None:
        sectPr.remove(old)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(count))
    cols.set(qn("w:space"), str(mm_to_twip(gap_mm)))
    if sep and count > 1:
        cols.set(qn("w:sep"), "1")
    sectPr.append(cols)


def add_field_run(para, field_name: str, hangul_font: str, latin_font: str, size_pt: float) -> None:
    run = para.add_run()
    set_run_font(run, hangul_font, latin_font, size_pt)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def configure_page_setup(section, page_cfg: dict) -> None:
    section.page_width = Mm(float(page_cfg.get("width_mm", 257.0)))
    section.page_height = Mm(float(page_cfg.get("height_mm", 364.0)))
    m = page_cfg.get("margins_mm") or {}
    section.top_margin = Mm(float(m.get("top", 15.0)))
    section.bottom_margin = Mm(float(m.get("bottom", 14.0)))
    section.left_margin = Mm(float(m.get("left", 13.0)))
    section.right_margin = Mm(float(m.get("right", 13.0)))
    section.header_distance = Mm(float(m.get("header", 8.0)))
    section.footer_distance = Mm(float(m.get("footer", 9.0)))


def attach_academy_footer(section, layout: dict, meta: dict) -> None:
    typo = layout["typography"]
    h_font = typo["body_hangul_font"]
    l_font = typo["body_latin_font"]
    f_size = float(typo.get("footer_size_pt", 8.5))
    ftr_cfg = layout.get("footer_layout") or {}

    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(0)

    if ftr_cfg.get("show_top_rule", True):
        pPr = p._p.get_or_add_pPr()
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:top w:val="single" w:sz="4" w:space="3" w:color="555555"/></w:pBdr>')
        pPr.append(pBdr)

    academy = (meta.get("academy_name") or "").strip() or "학원"
    tpl = ftr_cfg.get("academy_footer_template") or "{academy_name}  |  {school_name} {grade} {subject} 실전 대비"
    brand_line = tpl.format(
        academy_name=academy,
        school_name=meta.get("school_name", ""),
        grade=meta.get("grade", ""),
        subject=meta.get("subject", "영어"),
    )

    if ftr_cfg.get("show_page_number", True):
        r1 = p.add_run("- ")
        set_run_font(r1, h_font, l_font, f_size)
        add_field_run(p, "PAGE", h_font, l_font, f_size)
        r2 = p.add_run(" / ")
        set_run_font(r2, h_font, l_font, f_size)
        add_field_run(p, "NUMPAGES", h_font, l_font, f_size)
        r3 = p.add_run(" -     |     ")
        set_run_font(r3, h_font, l_font, f_size)

    r_brand = p.add_run(brand_line)
    set_run_font(r_brand, typo.get("header_font", h_font), l_font, f_size, bold=True, color_hex="#222222")


def add_exam_header(doc: Document, layout: dict, meta: dict) -> None:
    typo = layout["typography"]
    hdr_cfg = layout.get("header_layout") or {}
    h_font = typo.get("header_font", typo["body_hangul_font"])
    b_font = typo["body_hangul_font"]
    l_font = typo["body_latin_font"]

    tbl = doc.add_table(rows=3, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width_pct(tbl, 5000)
    set_table_borders(tbl, border_val="single", sz="6", color="000000")

    # Row 0: Full-width Title (merged)
    c_title = tbl.cell(0, 0).merge(tbl.cell(0, 1))
    set_cell_shading(c_title, "#F4F6F8")
    set_cell_margins(c_title, 2.5, 2.5, 3.0, 3.0)
    p0 = c_title.paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(2)
    title_str = f"{meta.get('year', '')}학년도 {meta.get('semester', '')} {meta.get('exam_type', '정기고사')}"
    r_sch = p0.add_run(f"{meta.get('school_name', '')}  ")
    set_run_font(r_sch, h_font, l_font, float(typo.get("title_size_pt", 14.5)), bold=True)
    r_tit = p0.add_run(title_str)
    set_run_font(r_tit, h_font, l_font, float(typo.get("title_size_pt", 14.5)), bold=True)

    # Row 1: Subject info (left) + Student info (right)
    c_left = tbl.cell(1, 0)
    c_right = tbl.cell(1, 1)
    set_cell_margins(c_left, 1.8, 1.8, 3.0, 3.0)
    set_cell_margins(c_right, 1.8, 1.8, 3.0, 3.0)

    p_l = c_left.paragraphs[0]
    p_l.paragraph_format.space_after = Pt(0)
    subj_str = (
        f"과목: {meta.get('subject', '영어')} ({meta.get('grade', '')})   |   "
        f"시험시간: {meta.get('duration_min', 45)}분"
    )
    if meta.get("subject_code"):
        subj_str += f"   |   과목코드: {meta['subject_code']}"
    r_l = p_l.add_run(subj_str)
    set_run_font(r_l, h_font, l_font, float(typo.get("subtitle_size_pt", 9.5)), bold=True)

    p_r = c_right.paragraphs[0]
    p_r.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_r.paragraph_format.space_after = Pt(0)
    r_r = p_r.add_run("학년 (     )   반 (     )   번호 (     )   성명 (            )")
    set_run_font(r_r, h_font, l_font, float(typo.get("subtitle_size_pt", 9.5)))

    # Row 2: Score summary & notice (merged)
    c_not = tbl.cell(2, 0).merge(tbl.cell(2, 1))
    set_cell_margins(c_not, 1.5, 1.5, 3.0, 3.0)
    p_n = c_not.paragraphs[0]
    p_n.paragraph_format.space_after = Pt(0)
    obj_n = meta.get("objective_count", "")
    subj_n = meta.get("subjective_count", "")
    tot_p = meta.get("total_points", 100)
    summary_str = f"총 문항: 선택형 {obj_n}문항 + 서술형 {subj_n}문항 (총점 {tot_p}점)"
    if meta.get("scope_summary"):
        summary_str += f"   |   범위: {meta['scope_summary']}"
    r_n1 = p_n.add_run(summary_str + "\n")
    set_run_font(r_n1, b_font, l_font, 8.5, bold=True)
    notice = hdr_cfg.get("notice_text") or "※ 문항에 따라 배점이 다르니 각 물음의 끝에 표시된 배점을 참고하시오."
    r_n2 = p_n.add_run(notice)
    set_run_font(r_n2, b_font, l_font, 8.5)

    # Double separator rule spacer below header
    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(2)
    p_sp.paragraph_format.space_after = Pt(4)
    pPr = p_sp._p.get_or_add_pPr()
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="double" w:sz="6" w:space="1" w:color="000000"/></w:pBdr>')
    pPr.append(pBdr)


def choose_choice_columns(item: dict, conv: dict) -> int:
    if item.get("choice_columns"):
        return int(item["choice_columns"])
    choices = item.get("choices") or []
    if not choices:
        return 1
    max_len = max(len(re.sub(r"\*\*|__|\^\^|\*", "", str(c))) for c in choices)
    if max_len <= int(conv.get("short_choice_max_chars_for_5col", 8)):
        return 5
    if max_len <= int(conv.get("short_choice_max_chars_for_2col", 22)):
        return 2
    return int(conv.get("default_choice_columns", 1))


def format_choice_text(sym: str, ch: str) -> str:
    s = str(ch).strip()
    if s in CHOICE_SYMBOLS or (len(s) >= 1 and s[0] in CHOICE_SYMBOLS):
        return s
    return f"{sym} {s}"


def add_bordered_box(
    doc: Document,
    lines: list[str],
    layout: dict,
    title: str | None = None,
    fill_hex: str = "#FFFFFF",
    dialogue_bold_speaker: bool = False,
    force_left_align: bool = False,
    font_size_pt: float | None = None,
    keep_with_next: bool = True,
) -> None:
    typo = layout["typography"]
    sp = layout["spacing"]
    pad = sp.get("box_padding_mm") or {"top": 2.0, "bottom": 2.0, "left": 2.8, "right": 2.8}
    h_font = typo.get("box_font", typo["body_hangul_font"])
    l_font = typo["body_latin_font"]
    sz = float(font_size_pt or typo.get("passage_size_pt", 9.5))
    ls_mult = float(typo.get("passage_line_spacing_percent", 142)) / 100.0

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width_pct(tbl, 5000)
    set_table_outer_box(tbl, sz="6", color="000000")

    cell = tbl.cell(0, 0)
    set_cell_shading(cell, fill_hex)
    set_cell_margins(cell, pad["top"], pad["bottom"], pad["left"], pad["right"])

    # Prevent table row from splitting across columns/pages
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))

    first_para = True
    if title:
        p = cell.paragraphs[0]
        first_para = False
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        set_run_font(r, typo.get("header_font", h_font), l_font, sz, bold=True)

    for idx, line in enumerate(lines):
        p = cell.paragraphs[0] if first_para else cell.add_paragraph()
        first_para = False
        has_blank_or_arrow = ("___" in line) or ("→" in line) or ("<보기>" in line)
        use_left = force_left_align or dialogue_bold_speaker or has_blank_or_arrow
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if use_left else WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5 if idx < len(lines) - 1 else 0)
        p.paragraph_format.line_spacing = ls_mult
        if keep_with_next:
            p.paragraph_format.keep_with_next = True

        # Bold speaker label in dialogue lines (e.g., "G:", "M:", "Jinho:")
        m_spk = re.match(r"^([A-Za-z가-힣0-9 ]{1,12}:)\s*(.*)$", line) if dialogue_bold_speaker else None
        if m_spk:
            r_s = p.add_run(m_spk.group(1) + " ")
            set_run_font(r_s, h_font, l_font, sz, bold=True)
            add_formatted_text(p, m_spk.group(2), h_font, l_font, sz)
        else:
            add_formatted_text(p, line, h_font, l_font, sz)


def render_exam_docx(data: dict, layout: dict, out_path: Path) -> None:
    doc = Document()
    meta = data["meta"]
    items = data["items"]
    typo = layout["typography"]
    sp = layout["spacing"]
    conv = layout["question_conventions"]
    col_cfg = layout["columns"]

    h_font = typo["body_hangul_font"]
    l_font = typo["body_latin_font"]
    hdr_font = typo.get("header_font", h_font)
    stem_sz = float(typo.get("question_stem_size_pt", 9.5))
    pass_sz = float(typo.get("passage_size_pt", 9.5))
    choice_sz = float(typo.get("choice_size_pt", 9.0))
    fn_sz = float(typo.get("footnote_size_pt", 8.0))
    ls_stem = float(typo.get("line_spacing_percent", 148)) / 100.0
    ls_choice = float(typo.get("choice_line_spacing_percent", 135)) / 100.0

    # Section 0: 1-column full-width exam header on Page 1
    sec0 = doc.sections[0]
    configure_page_setup(sec0, layout["page"])
    set_section_columns(sec0, 1, 0, False)
    attach_academy_footer(sec0, layout, meta)

    add_exam_header(doc, layout, meta)

    # Section 1: Continuous 2-column body right underneath the 1st-page header
    sec1 = doc.add_section(WD_SECTION.CONTINUOUS)
    configure_page_setup(sec1, layout["page"])
    set_section_columns(
        sec1,
        int(col_cfg.get("count", 2)),
        float(col_cfg.get("gap_mm", 9.0)),
        bool(col_cfg.get("separator_line", True)),
    )
    attach_academy_footer(sec1, layout, meta)

    for idx, it in enumerate(items):
        # Optional common-passage group header (e.g., "[14~15] 다음 글을 읽고 물음에 답하시오.")
        if it.get("group_header"):
            p_grp = doc.add_paragraph()
            p_grp.paragraph_format.space_before = Pt(float(sp.get("question_gap_pt", 10.0)))
            p_grp.paragraph_format.space_after = Pt(3)
            p_grp.paragraph_format.keep_with_next = True
            add_formatted_text(p_grp, it["group_header"], hdr_font, l_font, stem_sz, base_bold=True)

        # Question stem with hanging indent & point badge
        p_stem = doc.add_paragraph()
        p_stem.paragraph_format.space_before = Pt(2 if it.get("group_header") else float(sp.get("question_gap_pt", 10.0)))
        p_stem.paragraph_format.space_after = Pt(float(sp.get("stem_to_passage_pt", 3.5)))
        p_stem.paragraph_format.line_spacing = ls_stem
        if it.get("is_subjective"):
            p_stem.paragraph_format.left_indent = Pt(0)
            p_stem.paragraph_format.first_line_indent = Pt(0)
        else:
            h_ind = float(sp.get("hanging_indent_pt", 14.0))
            p_stem.paragraph_format.left_indent = Pt(h_ind)
            p_stem.paragraph_format.first_line_indent = Pt(-h_ind)
        p_stem.paragraph_format.keep_with_next = True
        p_stem.paragraph_format.keep_lines_together = True

        disp = str(it.get("display_no") or it.get("item_no"))
        if not it.get("is_subjective") and not disp.endswith(".") and not disp.startswith("["):
            disp += "."
        r_no = p_stem.add_run(disp + " ")
        set_run_font(r_no, hdr_font if it.get("is_subjective") else h_font, l_font, stem_sz, bold=bool(conv.get("question_number_bold", True) if "question_number_bold" in conv else typo.get("question_number_bold", True)))

        add_formatted_text(p_stem, it["stem"], h_font, l_font, stem_sz)

        pts = it.get("points")
        if pts is not None:
            pts_txt = f" [{pts:g}\u2060점]"
            r_pts = p_stem.add_run(pts_txt)
            set_run_font(r_pts, h_font, l_font, max(8.0, stem_sz - 0.5), bold=False)

        # Passage (boxed or plain indented)
        p_lines = it.get("passage_lines") or []
        if p_lines:
            is_diag = it.get("passage_type") == "dialogue"
            is_prompt_box = it.get("passage_type") in ("box_prompt", "dialogue")
            if it.get("passage_box", True):
                add_bordered_box(
                    doc,
                    p_lines,
                    layout,
                    title=None,
                    fill_hex=conv.get("passage_box_fill", "#FFFFFF"),
                    dialogue_bold_speaker=is_diag and bool(conv.get("dialogue_speaker_bold", True)),
                    force_left_align=is_prompt_box,
                    font_size_pt=pass_sz,
                    keep_with_next=True,
                )
            else:
                for pi, line in enumerate(p_lines):
                    pp = doc.add_paragraph()
                    pp.alignment = WD_ALIGN_PARAGRAPH.LEFT if is_diag else WD_ALIGN_PARAGRAPH.JUSTIFY
                    pp.paragraph_format.left_indent = Pt(8)
                    pp.paragraph_format.space_before = Pt(0)
                    pp.paragraph_format.space_after = Pt(2)
                    pp.paragraph_format.line_spacing = float(typo.get("passage_line_spacing_percent", 142)) / 100.0
                    pp.paragraph_format.keep_with_next = True
                    add_formatted_text(pp, line, h_font, l_font, pass_sz)

        # Optional native table inside question (charts, schedules, notices)
        tbl_data = it.get("table_data")
        if tbl_data and isinstance(tbl_data, list) and len(tbl_data) > 0:
            ncols = max(len(r) for r in tbl_data)
            qt = doc.add_table(rows=len(tbl_data), cols=ncols)
            qt.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_width_pct(qt, 5000)
            set_table_borders(qt, border_val="single", sz="4", color="000000")
            for ri, row in enumerate(tbl_data):
                trPr = qt.rows[ri]._tr.get_or_add_trPr()
                trPr.append(OxmlElement("w:cantSplit"))
                for ci, val in enumerate(row):
                    cell = qt.cell(ri, ci)
                    set_cell_margins(cell, 1.2, 1.2, 2.0, 2.0)
                    if ri == 0:
                        set_cell_shading(cell, "#F0F2F5")
                    cp = cell.paragraphs[0]
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if ri == 0 else WD_ALIGN_PARAGRAPH.LEFT
                    cp.paragraph_format.space_after = Pt(0)
                    cp.paragraph_format.keep_with_next = True
                    add_formatted_text(cp, str(val), h_font, l_font, choice_sz, base_bold=(ri == 0))

        # Optional sub_box (<조 건>, <보 기>)
        sub_box = it.get("sub_box")
        if isinstance(sub_box, dict) and sub_box.get("lines"):
            p_gap = doc.add_paragraph()
            p_gap.paragraph_format.space_before = Pt(2)
            p_gap.paragraph_format.space_after = Pt(0)
            p_gap.paragraph_format.line_spacing = 0.4
            p_gap.paragraph_format.keep_with_next = True
            add_bordered_box(
                doc,
                sub_box["lines"],
                layout,
                title=sub_box.get("title"),
                fill_hex=conv.get("condition_box_fill", "#F6F6F6"),
                dialogue_bold_speaker=False,
                force_left_align=True,
                font_size_pt=float(typo.get("box_text_size_pt", choice_sz)),
                keep_with_next=True,
            )

        # Optional vocabulary footnotes (*word: 뜻)
        fns = it.get("footnotes") or []
        if fns:
            p_fn = doc.add_paragraph()
            p_fn.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p_fn.paragraph_format.space_before = Pt(2)
            p_fn.paragraph_format.space_after = Pt(2)
            p_fn.paragraph_format.keep_with_next = True
            r_fn = p_fn.add_run("   ".join(fns))
            set_run_font(r_fn, h_font, l_font, fn_sz)

        # Choices (Objective) or Answer Box (Subjective)
        choices = it.get("choices") or []
        if choices and not it.get("is_subjective"):
            c_cols = choose_choice_columns(it, conv)
            if c_cols == 5:
                p_c = doc.add_paragraph()
                p_c.paragraph_format.space_before = Pt(float(sp.get("passage_to_choices_pt", 3.5)))
                p_c.paragraph_format.space_after = Pt(1)
                p_c.paragraph_format.left_indent = Pt(6)
                p_c.paragraph_format.keep_lines_together = True
                for ci, ch in enumerate(choices):
                    sym = CHOICE_SYMBOLS[ci] if ci < 5 else f"({ci+1})"
                    prefix = "" if ci == 0 else "   "
                    add_formatted_text(p_c, f"{prefix}{format_choice_text(sym, ch)}", h_font, l_font, choice_sz)
            elif c_cols == 2:
                # Mandatory spacer paragraph prevents Word/LibreOffice from merging with preceding passage box table!
                p_sep = doc.add_paragraph()
                p_sep.paragraph_format.space_before = Pt(float(sp.get("passage_to_choices_pt", 3.5)))
                p_sep.paragraph_format.space_after = Pt(0)
                p_sep.paragraph_format.line_spacing = 0.35
                p_sep.paragraph_format.keep_with_next = True
                rows_n = (len(choices) + 1) // 2
                ct = doc.add_table(rows=rows_n, cols=2)
                ct.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_width_pct(ct, 5000)
                set_table_borderless(ct)
                for r_obj in ct.rows:
                    r_obj._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
                for ci, ch in enumerate(choices):
                    r_i, c_i = divmod(ci, 2)
                    cell = ct.cell(r_i, c_i)
                    set_cell_margins(cell, 0.5, 0.5, 1.5, 1.5)
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_before = Pt(0)
                    cp.paragraph_format.space_after = Pt(float(sp.get("choice_gap_pt", 1.2)))
                    cp.paragraph_format.line_spacing = ls_choice
                    cp.paragraph_format.left_indent = Pt(11)
                    cp.paragraph_format.first_line_indent = Pt(-11)
                    sym = CHOICE_SYMBOLS[ci] if ci < 5 else f"({ci+1})"
                    add_formatted_text(cp, format_choice_text(sym, ch), h_font, l_font, choice_sz)
            else:
                c_ind = float(sp.get("choice_indent_pt", 12.0))
                for ci, ch in enumerate(choices):
                    p_c = doc.add_paragraph()
                    p_c.paragraph_format.space_before = Pt(float(sp.get("passage_to_choices_pt", 3.5)) if ci == 0 else 0)
                    p_c.paragraph_format.space_after = Pt(float(sp.get("choice_gap_pt", 1.2)))
                    p_c.paragraph_format.line_spacing = ls_choice
                    p_c.paragraph_format.left_indent = Pt(c_ind + 6)
                    p_c.paragraph_format.first_line_indent = Pt(-c_ind)
                    p_c.paragraph_format.keep_lines_together = True
                    if ci < len(choices) - 1:
                        p_c.paragraph_format.keep_with_next = True
                    sym = CHOICE_SYMBOLS[ci] if ci < 5 else f"({ci+1})"
                    add_formatted_text(p_c, format_choice_text(sym, ch), h_font, l_font, choice_sz)
        elif it.get("is_subjective"):
            ans_lines = int(it.get("answer_box_lines") or conv.get("answer_box_lines_default", 2))
            if ans_lines > 0:
                p_sp2 = doc.add_paragraph()
                p_sp2.paragraph_format.space_before = Pt(2)
                p_sp2.paragraph_format.space_after = Pt(0)
                p_sp2.paragraph_format.line_spacing = 0.4
                p_sp2.paragraph_format.keep_with_next = True
                box_lines = ["답: " + ("_" * 38)] + ["     " + ("_" * 38) for _ in range(ans_lines - 1)]
                add_bordered_box(doc, box_lines, layout, title=None, fill_hex="#FFFFFF", force_left_align=True, font_size_pt=choice_sz, keep_with_next=False)

    # End of exam notice
    p_end = doc.add_paragraph()
    p_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_end.paragraph_format.space_before = Pt(12)
    r_e = p_end.add_run("— 수고하셨습니다. (끝) —")
    set_run_font(r_e, hdr_font, l_font, stem_sz, bold=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


def _setup_a4_report_doc(layout: dict, meta: dict) -> tuple[Document, str, str, str]:
    doc = Document()
    sec = doc.sections[0]
    a4_cfg = {
        "width_mm": 210.0,
        "height_mm": 297.0,
        "margins_mm": {"top": 18.0, "bottom": 16.0, "left": 18.0, "right": 18.0, "header": 8.0, "footer": 10.0},
    }
    configure_page_setup(sec, a4_cfg)
    attach_academy_footer(sec, layout, meta)
    typo = layout["typography"]
    return doc, typo["body_hangul_font"], typo["body_latin_font"], typo.get("header_font", typo["body_hangul_font"])


def render_answer_key_docx(data: dict, layout: dict, out_path: Path) -> None:
    meta = data["meta"]
    items = data["items"]
    doc, h_font, l_font, hdr_font = _setup_a4_report_doc(layout, meta)

    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.space_after = Pt(4)
    r = p_t.add_run(f"{meta.get('school_name','')} {meta.get('grade','')} {meta.get('exam_type','')} — 정답 및 상세 해설지")
    set_run_font(r, hdr_font, l_font, 14.0, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(10)
    r2 = p_sub.add_run(f"제작: {meta.get('academy_name','')}   |   범위: {meta.get('scope_summary','')}")
    set_run_font(r2, h_font, l_font, 9.5, color_hex="#444444")

    # Quick Answer Grid Table
    p_h1 = doc.add_paragraph()
    p_h1.paragraph_format.space_after = Pt(4)
    set_run_font(p_h1.add_run("1. 빠른 정답표"), hdr_font, l_font, 11.0, bold=True)

    cols = 5
    rows_n = (len(items) + cols - 1) // cols
    tbl = doc.add_table(rows=rows_n * 2, cols=cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width_pct(tbl, 5000)
    set_table_borders(tbl, border_val="single", sz="4", color="444444")
    for idx, it in enumerate(items):
        br, bc = divmod(idx, cols)
        c_no = tbl.cell(br * 2, bc)
        c_an = tbl.cell(br * 2 + 1, bc)
        set_cell_shading(c_no, "#EAEFF5")
        set_cell_margins(c_no, 1.2, 1.2, 1.5, 1.5)
        set_cell_margins(c_an, 1.2, 1.2, 1.5, 1.5)
        p1 = c_no.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.space_after = Pt(0)
        set_run_font(p1.add_run(f"{it.get('display_no', it.get('item_no'))} ({it.get('points', '')}점)"), hdr_font, l_font, 8.5, bold=True)
        p2 = c_an.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p2.paragraph_format.space_after = Pt(0)
        ans_short = str(it.get("answer", ""))
        if len(ans_short) > 26:
            ans_short = ans_short[:24] + "…"
        set_run_font(p2.add_run(ans_short), h_font, l_font, 8.5)

    # Detailed Explanations + Examiner Intent + Modification Notes
    p_h2 = doc.add_paragraph()
    p_h2.paragraph_format.space_before = Pt(12)
    p_h2.paragraph_format.space_after = Pt(4)
    set_run_font(p_h2.add_run("2. 문항별 상세 해설 · 출제의도 · 원문 대비 변형 내역"), hdr_font, l_font, 11.0, bold=True)

    for it in items:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        head = f"{it.get('display_no', it.get('item_no'))}  |  정답: {it.get('answer','')}  |  [{it.get('major_type','')}/{it.get('sub_type','')}]  ({it.get('points','')}점)"
        set_run_font(p.add_run(head), hdr_font, l_font, 10.0, bold=True, color_hex="#1B365D")

        for label, key in [
            ("출처", "source_ref"),
            ("출제의도", "examiner_intent"),
            ("원문 변형", "modification_note"),
            ("해설", "explanation"),
        ]:
            val = (it.get(key) or "").strip()
            if val:
                pl = doc.add_paragraph()
                pl.paragraph_format.left_indent = Pt(10)
                pl.paragraph_format.space_before = Pt(0)
                pl.paragraph_format.space_after = Pt(1.5)
                pl.paragraph_format.line_spacing = 1.4
                set_run_font(pl.add_run(f"• {label}: "), hdr_font, l_font, 9.0, bold=True)
                add_formatted_text(pl, val, h_font, l_font, 9.0)

        wca = it.get("wrong_choice_analysis") or []
        if wca:
            pw = doc.add_paragraph()
            pw.paragraph_format.left_indent = Pt(10)
            pw.paragraph_format.space_after = Pt(2)
            pw.paragraph_format.line_spacing = 1.35
            set_run_font(pw.add_run("• 오답 분석: "), hdr_font, l_font, 9.0, bold=True)
            add_formatted_text(pw, " / ".join(wca), h_font, l_font, 8.8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


def render_structured_report_docx(data: dict, layout: dict, out_path: Path) -> None:
    """Render prediction_report.json or school_report.json (title, subtitle, sections with paragraphs/bullets/tables)."""
    meta = data.get("meta") or {}
    doc, h_font, l_font, hdr_font = _setup_a4_report_doc(layout, meta)

    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.space_after = Pt(4)
    set_run_font(p_t.add_run(data.get("title", "분석 보고서")), hdr_font, l_font, 15.0, bold=True, color_hex="#1B365D")

    if data.get("subtitle"):
        p_s = doc.add_paragraph()
        p_s.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_s.paragraph_format.space_after = Pt(10)
        set_run_font(p_s.add_run(data["subtitle"]), h_font, l_font, 9.5, color_hex="#555555")

    for sec in data.get("sections") or []:
        ph = doc.add_paragraph()
        ph.paragraph_format.space_before = Pt(10)
        ph.paragraph_format.space_after = Pt(4)
        ph.paragraph_format.keep_with_next = True
        set_run_font(ph.add_run(sec.get("heading", "")), hdr_font, l_font, 11.5, bold=True, color_hex="#1B365D")

        for para_txt in sec.get("paragraphs") or []:
            pp = doc.add_paragraph()
            pp.paragraph_format.space_after = Pt(3)
            pp.paragraph_format.line_spacing = 1.45
            add_formatted_text(pp, para_txt, h_font, l_font, 9.5)

        for bul in sec.get("bullets") or []:
            pb = doc.add_paragraph()
            pb.paragraph_format.left_indent = Pt(12)
            pb.paragraph_format.first_line_indent = Pt(-8)
            pb.paragraph_format.space_after = Pt(2)
            pb.paragraph_format.line_spacing = 1.4
            add_formatted_text(pb, f"• {bul}", h_font, l_font, 9.5)

        tbl_spec = sec.get("table")
        if isinstance(tbl_spec, dict) and tbl_spec.get("headers") and tbl_spec.get("rows"):
            headers = tbl_spec["headers"]
            rows = tbl_spec["rows"]
            tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_width_pct(tbl, 5000)
            set_table_borders(tbl, border_val="single", sz="4", color="666666")
            for ci, h in enumerate(headers):
                c = tbl.cell(0, ci)
                set_cell_shading(c, "#E8EEF5")
                set_cell_margins(c, 1.5, 1.5, 2.0, 2.0)
                cp = c.paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.paragraph_format.space_after = Pt(0)
                set_run_font(cp.add_run(str(h)), hdr_font, l_font, 9.0, bold=True)
            for ri, row in enumerate(rows, start=1):
                for ci, val in enumerate(row[: len(headers)]):
                    c = tbl.cell(ri, ci)
                    set_cell_margins(c, 1.3, 1.3, 2.0, 2.0)
                    cp = c.paragraphs[0]
                    cp.paragraph_format.space_after = Pt(0)
                    cp.paragraph_format.line_spacing = 1.35
                    add_formatted_text(cp, str(val), h_font, l_font, 8.8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


def main() -> int:
    parser = argparse.ArgumentParser(description="Render editable DOCX deliverables for school-exam-studio")
    parser.add_argument("--mode", choices=["exam", "answer_key", "prediction_report", "school_report"], required=True)
    parser.add_argument("--input", required=True, help="Input JSON file")
    parser.add_argument("--layout", required=True, help="layout_profile.json path")
    parser.add_argument("--out", required=True, help="Output .docx path")
    args = parser.parse_args()

    data = json.loads(Path(args.input).expanduser().resolve().read_text(encoding="utf-8"))
    layout = json.loads(Path(args.layout).expanduser().resolve().read_text(encoding="utf-8"))
    out = Path(args.out).expanduser().resolve()

    if args.mode == "exam":
        render_exam_docx(data, layout, out)
    elif args.mode == "answer_key":
        render_answer_key_docx(data, layout, out)
    else:
        render_structured_report_docx(data, layout, out)

    print(json.dumps({"status": "ok", "mode": args.mode, "format": "docx", "out": str(out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
