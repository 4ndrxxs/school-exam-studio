#!/usr/bin/env python3
"""
Production-grade editable Hancom Hangul (.hwpx, KS X 6101 OWPML) renderer for school-exam-studio.
Pure-Python XML generation built on python-hwpx with automatic official XSD validation (`doc.validate()`),
plus optional Hancom COM `.hwp` conversion (`--convert-hwp` with strict timeout guard).

Supports ALL 4 deliverables:
  --mode exam               : Student exam paper (B4/A4, 1st-page full-width header -> seamless 2-col with vertical divider line, boxes, underlines, hanging indents, academy bottom footer)
  --mode answer_key         : Teacher answer key + explanations + examiner intent + modification notes
  --mode prediction_report  : New scope prediction matrix & priority writing targets report
  --mode school_report      : School historical exam analysis comprehensive report

Usage:
  python render_hwpx.py --mode exam --input exam_paper.json --layout layout_profile.json --out out.hwpx
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import hwpx
from lxml import etree

NS_HH = "http://www.hancom.co.kr/hwpml/2011/head"
NS_HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
NS_HS = "http://www.hancom.co.kr/hwpml/2011/section"
NS_HC = "http://www.hancom.co.kr/hwpml/2011/core"
NS_HUC = "http://www.hancom.co.kr/hwpml/2016/HwpUnitChar"

HWPUNIT_PER_MM = 283.464567
HWPUNIT_PER_PT = 100.0
CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
TOKEN_RE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\^\^[^^]+\^\^|\*[^*\n]+\*)")


def mm_to_hu(mm: float) -> int:
    return int(round(mm * HWPUNIT_PER_MM))


def pt_to_hu(pt: float) -> int:
    return int(round(pt * HWPUNIT_PER_PT))


def hh(tag: str) -> str:
    return f"{{{NS_HH}}}{tag}"


def hp(tag: str) -> str:
    return f"{{{NS_HP}}}{tag}"


def hc(tag: str) -> str:
    return f"{{{NS_HC}}}{tag}"


class HwpxBuilder:
    """Clean OWPML XML builder bootstrapped from python-hwpx's official empty document."""

    def __init__(self, layout: dict, page_override: dict | None = None):
        base = hwpx.HwpxDocument.new().to_bytes()
        self.zip_files: dict[str, bytes] = {}
        with zipfile.ZipFile(io.BytesIO(base), "r") as z:
            for name in z.namelist():
                self.zip_files[name] = z.read(name)

        self.layout = layout
        self.page_cfg = page_override or layout["page"]
        self.header_root = etree.fromstring(self.zip_files["Contents/header.xml"])
        self.sec_root = etree.fromstring(self.zip_files["Contents/section0.xml"])

        self._id_seq = 1000
        self._font_map: dict[tuple[str, str], int] = {}
        self._char_cache: dict[tuple, str] = {}
        self._para_cache: dict[tuple, str] = {}
        self._bf_cache: dict[tuple, str] = {}

        self._init_registries()

    def _next_id(self) -> str:
        self._id_seq += 1
        return str(self._id_seq)

    def _init_registries(self) -> None:
        self.fontfaces_el = self.header_root.find(f".//{hh('fontfaces')}")
        self.borderfills_el = self.header_root.find(f".//{hh('borderFills')}")
        self.charprops_el = self.header_root.find(f".//{hh('charProperties')}")
        self.paraprops_el = self.header_root.find(f".//{hh('paraProperties')}")

        self._next_bf_id = max(int(e.get("id", "0")) for e in self.borderfills_el) + 1
        self._next_cp_id = max(int(e.get("id", "0")) for e in self.charprops_el) + 1
        self._next_pp_id = max(int(e.get("id", "0")) for e in self.paraprops_el) + 1

        # Index existing fonts
        for ff in self.fontfaces_el.findall(hh("fontface")):
            lang = ff.get("lang", "")
            for f in ff.findall(hh("font")):
                self._font_map[(lang, f.get("face", ""))] = int(f.get("id", "0"))

    def ensure_font(self, face: str) -> dict[str, int]:
        """Ensure font exists across all 7 OWPML fontface language buckets."""
        ids = {}
        for ff in self.fontfaces_el.findall(hh("fontface")):
            lang = ff.get("lang", "")
            key = (lang, face)
            if key in self._font_map:
                ids[lang] = self._font_map[key]
                continue
            existing = ff.findall(hh("font"))
            new_id = max((int(e.get("id", "0")) for e in existing), default=-1) + 1
            f_el = etree.SubElement(ff, hh("font"), id=str(new_id), face=face, type="TTF", isEmbedded="0")
            etree.SubElement(
                f_el,
                hh("typeInfo"),
                familyType="FCAT_GOTHIC",
                weight="6",
                proportion="4",
                contrast="0",
                strokeVariation="1",
                armStyle="1",
                letterform="1",
                midline="1",
                xHeight="1",
            )
            ff.set("fontCnt", str(len(existing) + 1))
            self._font_map[key] = new_id
            ids[lang] = new_id
        return ids

    def get_border_fill(
        self,
        left: str = "SOLID",
        right: str = "SOLID",
        top: str = "SOLID",
        bottom: str = "SOLID",
        width: str = "0.12 mm",
        bottom_width: str | None = None,
        color: str = "#000000",
        fill_color: str = "none",
    ) -> str:
        bw = bottom_width or width
        key = (left, right, top, bottom, width, bw, color, fill_color)
        if key in self._bf_cache:
            return self._bf_cache[key]

        bf_id = str(self._next_bf_id)
        self._next_bf_id += 1
        bf = etree.SubElement(
            self.borderfills_el,
            hh("borderFill"),
            id=bf_id,
            threeD="0",
            shadow="0",
            centerLine="NONE",
            breakCellSeparateLine="0",
        )
        etree.SubElement(bf, hh("slash"), type="NONE", Crooked="0", isCounter="0")
        etree.SubElement(bf, hh("backSlash"), type="NONE", Crooked="0", isCounter="0")
        etree.SubElement(bf, hh("leftBorder"), type=left, width=width, color=color)
        etree.SubElement(bf, hh("rightBorder"), type=right, width=width, color=color)
        etree.SubElement(bf, hh("topBorder"), type=top, width=width, color=color)
        etree.SubElement(bf, hh("bottomBorder"), type=bottom, width=bw, color=color)
        etree.SubElement(bf, hh("diagonal"), type="NONE", width="0.1 mm", color="#000000")
        if fill_color and fill_color.lower() not in ("none", "#ffffff"):
            fb = etree.SubElement(bf, hc("fillBrush"))
            etree.SubElement(fb, hc("winBrush"), faceColor=fill_color, hatchColor="#999999", alpha="0")

        self.borderfills_el.set("itemCnt", str(len(self.borderfills_el)))
        self._bf_cache[key] = bf_id
        return bf_id

    def get_char_pr(
        self,
        hangul_font: str,
        latin_font: str,
        size_pt: float,
        bold: bool = False,
        italic: bool = False,
        underline: bool = False,
        superscript: bool = False,
        color: str = "#000000",
        ratio: int = 100,
        spacing: int = 0,
    ) -> str:
        key = (hangul_font, latin_font, round(size_pt, 2), bold, italic, underline, superscript, color, ratio, spacing)
        if key in self._char_cache:
            return self._char_cache[key]

        h_ids = self.ensure_font(hangul_font)
        l_ids = self.ensure_font(latin_font or hangul_font)
        cid = str(self._next_cp_id)
        self._next_cp_id += 1

        cp = etree.SubElement(
            self.charprops_el,
            hh("charPr"),
            id=cid,
            height=str(pt_to_hu(size_pt)),
            textColor=color,
            shadeColor="none",
            useFontSpace="0",
            useKerning="0",
            symMark="NONE",
            borderFillIDRef="2",
        )
        etree.SubElement(
            cp,
            hh("fontRef"),
            hangul=str(h_ids["HANGUL"]),
            latin=str(l_ids["LATIN"]),
            hanja=str(h_ids["HANJA"]),
            japanese=str(h_ids["JAPANESE"]),
            other=str(l_ids["OTHER"]),
            symbol=str(h_ids["SYMBOL"]),
            user=str(h_ids["USER"]),
        )
        r_s = str(ratio)
        sp_s = str(spacing)
        etree.SubElement(cp, hh("ratio"), hangul=r_s, latin=r_s, hanja=r_s, japanese=r_s, other=r_s, symbol=r_s, user=r_s)
        etree.SubElement(cp, hh("spacing"), hangul=sp_s, latin=sp_s, hanja=sp_s, japanese=sp_s, other=sp_s, symbol=sp_s, user=sp_s)
        etree.SubElement(cp, hh("relSz"), hangul="100", latin="100", hanja="100", japanese="100", other="100", symbol="100", user="100")
        etree.SubElement(cp, hh("offset"), hangul="0", latin="0", hanja="0", japanese="0", other="0", symbol="0", user="0")
        # Strict OWPML XSD element sequence: italic -> bold -> underline -> strikeout -> outline -> shadow -> supscript
        if italic:
            etree.SubElement(cp, hh("italic"))
        if bold:
            etree.SubElement(cp, hh("bold"))
        etree.SubElement(cp, hh("underline"), type="BOTTOM" if underline else "NONE", shape="SOLID", color=color)
        etree.SubElement(cp, hh("strikeout"), shape="NONE", color="#000000")
        etree.SubElement(cp, hh("outline"), type="NONE")
        etree.SubElement(cp, hh("shadow"), type="NONE", color="#C0C0C0", offsetX="10", offsetY="10")
        if superscript:
            etree.SubElement(cp, hh("supscript"))

        self.charprops_el.set("itemCnt", str(len(self.charprops_el)))
        self._char_cache[key] = cid
        return cid

    def get_para_pr(
        self,
        align: str = "JUSTIFY",
        line_spacing_pct: int = 150,
        prev_pt: float = 0.0,
        next_pt: float = 0.0,
        left_pt: float = 0.0,
        indent_pt: float = 0.0,
        keep_with_next: bool = False,
        keep_lines: bool = False,
        border_fill_id: str = "2",
    ) -> str:
        key = (align, line_spacing_pct, round(prev_pt, 1), round(next_pt, 1), round(left_pt, 1), round(indent_pt, 1), keep_with_next, keep_lines, border_fill_id)
        if key in self._para_cache:
            return self._para_cache[key]

        pid = str(self._next_pp_id)
        self._next_pp_id += 1

        pp = etree.SubElement(
            self.paraprops_el,
            hh("paraPr"),
            id=pid,
            tabPrIDRef="0",
            condense="0",
            fontLineHeight="0",
            snapToGrid="1",
            suppressLineNumbers="0",
            checked="0",
            textDir="LTR",
        )
        etree.SubElement(pp, hh("align"), horizontal=align, vertical="BASELINE")
        etree.SubElement(pp, hh("heading"), type="NONE", idRef="0", level="0")
        etree.SubElement(
            pp,
            hh("breakSetting"),
            breakLatinWord="KEEP_WORD",
            breakNonLatinWord="BREAK_WORD",
            widowOrphan="1",
            keepWithNext="1" if keep_with_next else "0",
            keepLines="1" if keep_lines else "0",
            pageBreakBefore="0",
            lineWrap="BREAK",
        )
        etree.SubElement(pp, hh("autoSpacing"), eAsianEng="0", eAsianNum="0")

        # HWPX uses 2*HWPUNIT in default branch vs HWPUNIT in HwpUnitChar case
        sw = etree.SubElement(pp, hp("switch"))
        for is_case in (True, False):
            branch = (
                etree.SubElement(sw, hp("case"), {hp("required-namespace"): NS_HUC})
                if is_case
                else etree.SubElement(sw, hp("default"))
            )
            scale = 1 if is_case else 2
            m = etree.SubElement(branch, hh("margin"))
            etree.SubElement(m, hc("intent"), value=str(int(round(indent_pt * 100 * scale))), unit="HWPUNIT")
            etree.SubElement(m, hc("left"), value=str(int(round(left_pt * 100 * scale))), unit="HWPUNIT")
            etree.SubElement(m, hc("right"), value="0", unit="HWPUNIT")
            etree.SubElement(m, hc("prev"), value=str(int(round(prev_pt * 100 * scale))), unit="HWPUNIT")
            etree.SubElement(m, hc("next"), value=str(int(round(next_pt * 100 * scale))), unit="HWPUNIT")
            etree.SubElement(branch, hh("lineSpacing"), type="PERCENT", value=str(line_spacing_pct), unit="HWPUNIT")

        etree.SubElement(
            pp,
            hh("border"),
            borderFillIDRef=border_fill_id,
            offsetLeft="0",
            offsetRight="0",
            offsetTop="0",
            offsetBottom="0",
            connect="0",
            ignoreMargin="0",
        )

        self.paraprops_el.set("itemCnt", str(len(self.paraprops_el)))
        self._para_cache[key] = pid
        return pid

    def configure_section_and_footer(self, meta: dict, initial_cols: int = 1, gap_mm: float = 0.0, sep_line: bool = False) -> etree._Element:
        """Reset section0.xml with exact page dimensions, margins, initial colPr, and bottom academy footer."""
        first_p = self.sec_root.find(hp("p"))
        # Remove extra paragraphs if any
        for extra in list(self.sec_root)[1:]:
            self.sec_root.remove(extra)

        # Strip pre-baked linesegarray so Hangul recalculates exact line geometry cleanly on open
        ls = first_p.find(hp("linesegarray"))
        if ls is not None:
            first_p.remove(ls)

        # Update pagePr
        page_pr = first_p.find(f".//{hp('pagePr')}")
        w_mm = float(self.page_cfg.get("width_mm", 257.0))
        h_mm = float(self.page_cfg.get("height_mm", 364.0))
        page_pr.set("width", str(mm_to_hu(w_mm)))
        page_pr.set("height", str(mm_to_hu(h_mm)))
        page_pr.set("landscape", "NARROWLY" if w_mm > h_mm else "WIDELY")

        m_cfg = self.page_cfg.get("margins_mm") or {}
        m_el = page_pr.find(hp("margin"))
        m_el.set("top", str(mm_to_hu(float(m_cfg.get("top", 15.0)))))
        m_el.set("bottom", str(mm_to_hu(float(m_cfg.get("bottom", 14.0)))))
        m_el.set("left", str(mm_to_hu(float(m_cfg.get("left", 13.0)))))
        m_el.set("right", str(mm_to_hu(float(m_cfg.get("right", 13.0)))))
        m_el.set("header", str(mm_to_hu(float(m_cfg.get("header", 8.0)))))
        m_el.set("footer", str(mm_to_hu(float(m_cfg.get("footer", 9.0)))))

        # Update colPr in first run
        col_pr = first_p.find(f".//{hp('colPr')}")
        col_pr.set("colCount", str(initial_cols))
        col_pr.set("sameSz", "1")
        col_pr.set("sameGap", str(mm_to_hu(gap_mm) if initial_cols > 1 else 0))
        for ch in list(col_pr):
            col_pr.remove(ch)
        if sep_line and initial_cols > 1:
            etree.SubElement(col_pr, hp("colLine"), type="SOLID", width="0.12 mm", color="#000000")

        # Attach bottom footer with dynamic page numbers + academy name
        first_run = first_p.find(hp("run"))
        self._append_footer_ctrl(first_run, meta)
        return first_p

    def _append_footer_ctrl(self, run_el: etree._Element, meta: dict) -> None:
        typo = self.layout["typography"]
        h_font = typo["body_hangul_font"]
        l_font = typo["body_latin_font"]
        hdr_font = typo.get("header_font", h_font)
        f_sz = float(typo.get("footer_size_pt", 8.5))
        ftr_cfg = self.layout.get("footer_layout") or {}

        bf_top_rule = self.get_border_fill(left="NONE", right="NONE", top="SOLID", bottom="NONE", width="0.12 mm", color="#555555")
        pp_ftr = self.get_para_pr(align="CENTER", line_spacing_pct=130, prev_pt=2.0, border_fill_id=bf_top_rule if ftr_cfg.get("show_top_rule", True) else "2")
        cp_reg = self.get_char_pr(h_font, l_font, f_sz)
        cp_brand = self.get_char_pr(hdr_font, l_font, f_sz, bold=True, color="#222222")

        ctrl = etree.SubElement(run_el, hp("ctrl"))
        ftr = etree.SubElement(ctrl, hp("footer"), id="0", applyPageType="BOTH")
        sub = etree.SubElement(
            ftr,
            hp("subList"),
            id="",
            textDirection="HORIZONTAL",
            lineWrap="BREAK",
            vertAlign="TOP",
            linkListIDRef="0",
            linkListNextIDRef="0",
            textWidth="0",
            textHeight="0",
            hasTextRef="0",
            hasNumRef="0",
        )
        fp = etree.SubElement(sub, hp("p"), id=self._next_id(), paraPrIDRef=pp_ftr, styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")

        if ftr_cfg.get("show_page_number", True):
            r1 = etree.SubElement(fp, hp("run"), charPrIDRef=cp_reg)
            t1 = etree.SubElement(r1, hp("t"))
            t1.text = "- "
            c_pg = etree.SubElement(r1, hp("ctrl"))
            an_pg = etree.SubElement(c_pg, hp("autoNum"), num="1", numType="PAGE")
            etree.SubElement(an_pg, hp("autoNumFormat"), type="DIGIT", userChar="", prefixChar="", suffixChar="", supscript="0")

            r2 = etree.SubElement(fp, hp("run"), charPrIDRef=cp_reg)
            t2 = etree.SubElement(r2, hp("t"))
            t2.text = " / "
            c_tot = etree.SubElement(r2, hp("ctrl"))
            an_tot = etree.SubElement(c_tot, hp("autoNum"), num="1", numType="TOTAL_PAGE")
            etree.SubElement(an_tot, hp("autoNumFormat"), type="DIGIT", userChar="", prefixChar="", suffixChar="", supscript="0")

            r3 = etree.SubElement(fp, hp("run"), charPrIDRef=cp_reg)
            t3 = etree.SubElement(r3, hp("t"))
            t3.text = " -     |     "

        academy = (meta.get("academy_name") or "").strip() or "학원"
        tpl = ftr_cfg.get("academy_footer_template") or "{academy_name}  |  {school_name} {grade} {subject} 실전 대비"
        brand_txt = tpl.format(
            academy_name=academy,
            school_name=meta.get("school_name", ""),
            grade=meta.get("grade", ""),
            subject=meta.get("subject", "영어"),
        )
        rb = etree.SubElement(fp, hp("run"), charPrIDRef=cp_brand)
        tb = etree.SubElement(rb, hp("t"))
        tb.text = brand_txt

    def switch_columns(self, col_count: int, gap_mm: float, sep_line: bool) -> None:
        """Insert a mid-page column-definition switch (e.g., 1-col header -> 2-col body on Page 1)."""
        pp_zero = self.get_para_pr(align="LEFT", line_spacing_pct=100, prev_pt=0, next_pt=0)
        cp_tiny = self.get_char_pr(self.layout["typography"]["body_hangul_font"], self.layout["typography"]["body_latin_font"], 2.0)
        p = etree.SubElement(self.sec_root, hp("p"), id=self._next_id(), paraPrIDRef=pp_zero, styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")
        r = etree.SubElement(p, hp("run"), charPrIDRef=cp_tiny)
        ctrl = etree.SubElement(r, hp("ctrl"))
        col_pr = etree.SubElement(
            ctrl,
            hp("colPr"),
            id="",
            type="NEWSPAPER",
            layout="LEFT",
            colCount=str(col_count),
            sameSz="1",
            sameGap=str(mm_to_hu(gap_mm) if col_count > 1 else 0),
        )
        if sep_line and col_count > 1:
            etree.SubElement(col_pr, hp("colLine"), type="SOLID", width="0.12 mm", color="#000000")
        etree.SubElement(r, hp("t"))

    def append_formatted_runs(
        self,
        p_el: etree._Element,
        text: str,
        h_font: str,
        l_font: str,
        size_pt: float,
        base_bold: bool = False,
        color: str = "#000000",
        ratio: int = 100,
        spacing: int = 0,
    ) -> None:
        def emit(seg: str, b: bool, it: bool, ul: bool, sup: bool):
            if not seg:
                return
            cid = self.get_char_pr(h_font, l_font, size_pt, bold=b, italic=it, underline=ul, superscript=sup, color=color, ratio=ratio, spacing=spacing)
            run = etree.SubElement(p_el, hp("run"), charPrIDRef=cid)
            t = etree.SubElement(run, hp("t"))
            t.text = seg

        pos = 0
        for m in TOKEN_RE.finditer(text):
            if m.start() > pos:
                emit(text[pos : m.start()], base_bold, False, False, False)
            tok = m.group(0)
            b, it, ul, sup = base_bold, False, False, False
            inner = tok
            if tok.startswith("**") and tok.endswith("**"):
                inner, b = tok[2:-2], True
            elif tok.startswith("__") and tok.endswith("__"):
                inner, ul = tok[2:-2], True
            elif tok.startswith("^^") and tok.endswith("^^"):
                inner, sup = tok[2:-2], True
            elif tok.startswith("*") and tok.endswith("*"):
                inner, it = tok[1:-1], True
            if inner.startswith("__") and inner.endswith("__"):
                inner, ul = inner[2:-2], True
            elif inner.startswith("**") and inner.endswith("**"):
                inner, b = inner[2:-2], True
            emit(inner, b, it, ul, sup)
            pos = m.end()
        if pos < len(text):
            emit(text[pos:], base_bold, False, False, False)

    def add_paragraph(
        self,
        parent: etree._Element,
        text: str = "",
        para_pr_id: str = "0",
        h_font: str = "함초롬바탕",
        l_font: str = "함초롬바탕",
        size_pt: float = 9.5,
        base_bold: bool = False,
        color: str = "#000000",
        ratio: int = 100,
        spacing: int = 0,
        prefix_bold: str = "",
        suffix_plain: str = "",
        suffix_size_pt: float | None = None,
    ) -> etree._Element:
        p = etree.SubElement(parent, hp("p"), id=self._next_id(), paraPrIDRef=para_pr_id, styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")
        if prefix_bold:
            cid_b = self.get_char_pr(h_font, l_font, size_pt, bold=True, color=color, ratio=ratio, spacing=spacing)
            rb = etree.SubElement(p, hp("run"), charPrIDRef=cid_b)
            tb = etree.SubElement(rb, hp("t"))
            tb.text = prefix_bold
        if text:
            self.append_formatted_runs(p, text, h_font, l_font, size_pt, base_bold=base_bold, color=color, ratio=ratio, spacing=spacing)
        if suffix_plain:
            cid_s = self.get_char_pr(h_font, l_font, suffix_size_pt or size_pt, bold=False, color=color, ratio=ratio, spacing=spacing)
            rs = etree.SubElement(p, hp("run"), charPrIDRef=cid_s)
            ts = etree.SubElement(rs, hp("t"))
            ts.text = suffix_plain
        if not prefix_bold and not text and not suffix_plain:
            cid_0 = self.get_char_pr(h_font, l_font, size_pt, ratio=ratio, spacing=spacing)
            r0 = etree.SubElement(p, hp("run"), charPrIDRef=cid_0)
            etree.SubElement(r0, hp("t"))
        return p

    def add_table(
        self,
        parent: etree._Element,
        rows_cells: list[list[dict]],
        col_widths_mm: list[float],
        table_border_fill_id: str,
        pad_mm: tuple[float, float, float, float] = (1.8, 1.8, 2.5, 2.5),
        keep_with_next: bool = False,
        prev_pt: float = 2.0,
        next_pt: float = 2.0,
    ) -> etree._Element:
        """Add an OWPML table where each cell dict specifies lines, fill_id, align, col_span, etc."""
        total_w_hu = sum(mm_to_hu(w) for w in col_widths_mm)
        pp_wrap = self.get_para_pr(align="LEFT", line_spacing_pct=110, prev_pt=prev_pt, next_pt=next_pt, keep_with_next=keep_with_next)
        p_wrap = etree.SubElement(parent, hp("p"), id=self._next_id(), paraPrIDRef=pp_wrap, styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")
        r_wrap = etree.SubElement(p_wrap, hp("run"), charPrIDRef="0")

        t_pad_top, t_pad_bot, t_pad_left, t_pad_right = (mm_to_hu(v) for v in pad_mm)
        tbl = etree.SubElement(
            r_wrap,
            hp("tbl"),
            id=self._next_id(),
            zOrder="0",
            numberingType="TABLE",
            textWrap="TOP_AND_BOTTOM",
            textFlow="BOTH_SIDES",
            lock="0",
            dropcapstyle="None",
            pageBreak="NONE",
            repeatHeader="0",
            rowCnt=str(len(rows_cells)),
            colCnt=str(len(col_widths_mm)),
            cellSpacing="0",
            borderFillIDRef=table_border_fill_id,
            noAdjust="0",
        )
        etree.SubElement(tbl, hp("sz"), width=str(total_w_hu), widthRelTo="ABSOLUTE", height="1000", heightRelTo="ABSOLUTE", protect="0")
        etree.SubElement(
            tbl,
            hp("pos"),
            treatAsChar="1",
            affectLSpacing="0",
            flowWithText="1",
            allowOverlap="0",
            holdAnchorAndSO="0",
            vertRelTo="PARA",
            horzRelTo="COLUMN",
            vertAlign="TOP",
            horzAlign="LEFT",
            vertOffset="0",
            horzOffset="0",
        )
        etree.SubElement(tbl, hp("outMargin"), left="0", right="0", top="0", bottom="0")
        etree.SubElement(tbl, hp("inMargin"), left=str(t_pad_left), right=str(t_pad_right), top=str(t_pad_top), bottom=str(t_pad_bot))

        for r_idx, row in enumerate(rows_cells):
            tr = etree.SubElement(tbl, hp("tr"))
            col_cursor = 0
            for cell_spec in row:
                cspan = int(cell_spec.get("col_span", 1))
                cell_w_hu = sum(mm_to_hu(w) for w in col_widths_mm[col_cursor : col_cursor + cspan])
                bf_id = cell_spec.get("border_fill_id", table_border_fill_id)
                tc = etree.SubElement(
                    tr,
                    hp("tc"),
                    name="",
                    header="0",
                    hasMargin="1",
                    protect="0",
                    editable="0",
                    dirty="0",
                    borderFillIDRef=bf_id,
                )
                sub = etree.SubElement(
                    tc,
                    hp("subList"),
                    id="",
                    textDirection="HORIZONTAL",
                    lineWrap="BREAK",
                    vertAlign=cell_spec.get("vert_align", "CENTER"),
                    linkListIDRef="0",
                    linkListNextIDRef="0",
                    textWidth="0",
                    textHeight="0",
                    hasTextRef="0",
                    hasNumRef="0",
                )
                lines_specs = cell_spec.get("paragraphs") or [{"text": ""}]
                for lp in lines_specs:
                    self.add_paragraph(
                        sub,
                        text=lp.get("text", ""),
                        para_pr_id=lp.get("para_pr_id", "0"),
                        h_font=lp.get("h_font", self.layout["typography"]["body_hangul_font"]),
                        l_font=lp.get("l_font", self.layout["typography"]["body_latin_font"]),
                        size_pt=float(lp.get("size_pt", 9.5)),
                        base_bold=bool(lp.get("bold", False)),
                        color=lp.get("color", "#000000"),
                        ratio=int(lp.get("ratio", 100)),
                        spacing=int(lp.get("spacing", 0)),
                        prefix_bold=lp.get("prefix_bold", ""),
                    )
                etree.SubElement(tc, hp("cellAddr"), colAddr=str(col_cursor), rowAddr=str(r_idx))
                etree.SubElement(tc, hp("cellSpan"), colSpan=str(cspan), rowSpan="1")
                etree.SubElement(tc, hp("cellSz"), width=str(cell_w_hu), height=str(mm_to_hu(float(cell_spec.get("min_height_mm", 5.0)))))
                etree.SubElement(tc, hp("cellMargin"), left=str(t_pad_left), right=str(t_pad_right), top=str(t_pad_top), bottom=str(t_pad_bot))
                col_cursor += cspan
        return tbl

    def save_and_validate(self, out_path: Path) -> list[str]:
        self.zip_files["Contents/header.xml"] = etree.tostring(self.header_root, xml_declaration=True, encoding="UTF-8", standalone=True)
        self.zip_files["Contents/section0.xml"] = etree.tostring(self.sec_root, xml_declaration=True, encoding="UTF-8", standalone=True)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_path, "w") as zout:
            # OWPML / OCF spec: mimetype must be first and stored uncompressed
            if "mimetype" in self.zip_files:
                zout.writestr("mimetype", self.zip_files["mimetype"], compress_type=zipfile.ZIP_STORED)
            for name, content in self.zip_files.items():
                if name == "mimetype":
                    continue
                zout.writestr(name, content, compress_type=zipfile.ZIP_DEFLATED)

        doc = hwpx.HwpxDocument.open(str(out_path))
        report = doc.validate()
        return [str(i) for i in report.issues]


def content_widths_mm(page_cfg: dict, col_cfg: dict) -> tuple[float, float]:
    m = page_cfg["margins_mm"]
    full_w = float(page_cfg["width_mm"]) - float(m["left"]) - float(m["right"]) - 1.0
    cols = int(col_cfg.get("count", 2))
    gap = float(col_cfg.get("gap_mm", 9.0)) if cols > 1 else 0.0
    col_w = (full_w - gap * (cols - 1)) / max(1, cols) - 0.5
    return round(full_w, 2), round(col_w, 2)


def format_choice_text(sym: str, ch: str) -> str:
    s = str(ch).strip()
    if s in CHOICE_SYMBOLS or (len(s) >= 1 and s[0] in CHOICE_SYMBOLS):
        return s
    return f"{sym} {s}"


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


def render_exam_hwpx(data: dict, layout: dict, out_path: Path) -> list[str]:
    meta = data["meta"]
    items = data["items"]
    typo = layout["typography"]
    sp = layout["spacing"]
    conv = layout["question_conventions"]
    col_cfg = layout["columns"]
    hdr_cfg = layout.get("header_layout") or {}

    h_font = typo["body_hangul_font"]
    l_font = typo["body_latin_font"]
    hdr_font = typo.get("header_font", h_font)
    box_font = typo.get("box_font", h_font)
    ratio = int(typo.get("char_ratio_percent", 100))
    c_space = int(typo.get("char_spacing_percent", -3))

    stem_sz = float(typo.get("question_stem_size_pt", 9.5))
    pass_sz = float(typo.get("passage_size_pt", 9.5))
    choice_sz = float(typo.get("choice_size_pt", 9.0))
    box_sz = float(typo.get("box_text_size_pt", choice_sz))
    fn_sz = float(typo.get("footnote_size_pt", 8.0))

    ls_stem = int(typo.get("line_spacing_percent", 148))
    ls_pass = int(typo.get("passage_line_spacing_percent", 142))
    ls_choice = int(typo.get("choice_line_spacing_percent", 135))

    b = HwpxBuilder(layout)
    full_w, col_w = content_widths_mm(layout["page"], col_cfg)

    # Start Page 1 in 1-column for full-width authentic school exam header
    b.configure_section_and_footer(meta, initial_cols=1, gap_mm=0.0, sep_line=False)

    bf_solid = b.get_border_fill(width="0.15 mm", color="#000000", fill_color="none")
    bf_hdr_title = b.get_border_fill(width="0.15 mm", color="#000000", fill_color="#F4F6F8")
    bf_cond = b.get_border_fill(width="0.15 mm", color="#000000", fill_color=conv.get("condition_box_fill", "#F6F6F6"))
    bf_none = b.get_border_fill(left="NONE", right="NONE", top="NONE", bottom="NONE", color="#000000")
    bf_double_bot = b.get_border_fill(left="NONE", right="NONE", top="NONE", bottom="DOUBLE_SLIM", width="0.12 mm", bottom_width="0.4 mm", color="#000000")

    pp_center = b.get_para_pr(align="CENTER", line_spacing_pct=130)
    pp_left = b.get_para_pr(align="LEFT", line_spacing_pct=130)
    pp_right = b.get_para_pr(align="RIGHT", line_spacing_pct=130)

    # 1st-page Korean school exam header table
    title_text = f"{meta.get('school_name','')}  {meta.get('year','')}학년도 {meta.get('semester','')} {meta.get('exam_type','정기고사')}"
    subj_line = f"과목: {meta.get('subject','영어')} ({meta.get('grade','')})   |   시험시간: {meta.get('duration_min',45)}분"
    if meta.get("subject_code"):
        subj_line += f"   |   과목코드: {meta['subject_code']}"
    summary_line = f"총 문항: 선택형 {meta.get('objective_count','')}문항 + 서술형 {meta.get('subjective_count','')}문항 (총점 {meta.get('total_points',100)}점)"
    if meta.get("scope_summary"):
        summary_line += f"   |   범위: {meta['scope_summary']}"
    notice_line = hdr_cfg.get("notice_text") or "※ 문항에 따라 배점이 다르니 각 물음의 끝에 표시된 배점을 참고하시오."

    header_rows = [
        [{
            "col_span": 2,
            "border_fill_id": bf_hdr_title,
            "min_height_mm": 9.0,
            "paragraphs": [{"text": title_text, "para_pr_id": pp_center, "h_font": hdr_font, "l_font": l_font, "size_pt": float(typo.get("title_size_pt", 14.5)), "bold": True}],
        }],
        [
            {
                "border_fill_id": bf_solid,
                "min_height_mm": 6.5,
                "paragraphs": [{"text": subj_line, "para_pr_id": pp_left, "h_font": hdr_font, "l_font": l_font, "size_pt": float(typo.get("subtitle_size_pt", 9.5)), "bold": True}],
            },
            {
                "border_fill_id": bf_solid,
                "min_height_mm": 6.5,
                "paragraphs": [{"text": "학년 (    )  반 (    )  번호 (    )  성명 (          )", "para_pr_id": pp_right, "h_font": hdr_font, "l_font": l_font, "size_pt": float(typo.get("subtitle_size_pt", 9.5))}],
            },
        ],
        [{
            "col_span": 2,
            "border_fill_id": bf_solid,
            "min_height_mm": 8.0,
            "paragraphs": [
                {"text": summary_line, "para_pr_id": pp_left, "h_font": h_font, "l_font": l_font, "size_pt": 8.5, "bold": True},
                {"text": notice_line, "para_pr_id": pp_left, "h_font": h_font, "l_font": l_font, "size_pt": 8.5},
            ],
        }],
    ]
    b.add_table(b.sec_root, header_rows, [full_w * 0.54, full_w * 0.46], bf_solid, pad_mm=(1.8, 1.8, 2.8, 2.8), prev_pt=0, next_pt=2)

    # Double line divider below header
    pp_rule = b.get_para_pr(align="LEFT", line_spacing_pct=100, prev_pt=0, next_pt=4, border_fill_id=bf_double_bot)
    b.add_paragraph(b.sec_root, text="", para_pr_id=pp_rule, h_font=h_font, l_font=l_font, size_pt=3.0)

    # Switch seamlessly to 2-column layout with vertical center separator line on Page 1!
    if int(col_cfg.get("count", 2)) > 1:
        b.switch_columns(int(col_cfg["count"]), float(col_cfg.get("gap_mm", 9.0)), bool(col_cfg.get("separator_line", True)))

    # Common paragraph styles inside 2-column exam body
    q_gap = float(sp.get("question_gap_pt", 10.0))
    h_ind = float(sp.get("hanging_indent_pt", 14.0))
    c_ind = float(sp.get("choice_indent_pt", 12.0))
    pad_cfg = sp.get("box_padding_mm") or {"top": 2.0, "bottom": 2.0, "left": 2.8, "right": 2.8}
    box_pad = (float(pad_cfg["top"]), float(pad_cfg["bottom"]), float(pad_cfg["left"]), float(pad_cfg["right"]))

    pp_grp = b.get_para_pr(align="LEFT", line_spacing_pct=ls_stem, prev_pt=q_gap, next_pt=3.0, keep_with_next=True)
    pp_stem = b.get_para_pr(align="JUSTIFY", line_spacing_pct=ls_stem, prev_pt=q_gap, next_pt=float(sp.get("stem_to_passage_pt", 3.5)), left_pt=h_ind, indent_pt=-h_ind, keep_with_next=True, keep_lines=True)
    pp_stem_subj = b.get_para_pr(align="LEFT", line_spacing_pct=ls_stem, prev_pt=q_gap, next_pt=float(sp.get("stem_to_passage_pt", 3.5)), left_pt=0.0, indent_pt=0.0, keep_with_next=True, keep_lines=True)
    pp_stem_after_grp = b.get_para_pr(align="JUSTIFY", line_spacing_pct=ls_stem, prev_pt=2.0, next_pt=float(sp.get("stem_to_passage_pt", 3.5)), left_pt=h_ind, indent_pt=-h_ind, keep_with_next=True, keep_lines=True)
    pp_pass_just = b.get_para_pr(align="JUSTIFY", line_spacing_pct=ls_pass, prev_pt=0, next_pt=1.5)
    pp_pass_left = b.get_para_pr(align="LEFT", line_spacing_pct=ls_pass, prev_pt=0, next_pt=1.5)
    pp_box_title = b.get_para_pr(align="CENTER", line_spacing_pct=130, prev_pt=0, next_pt=2.0, keep_with_next=True)
    pp_fn = b.get_para_pr(align="RIGHT", line_spacing_pct=125, prev_pt=1.5, next_pt=2.0, keep_with_next=True)
    pp_ch_first = b.get_para_pr(align="LEFT", line_spacing_pct=ls_choice, prev_pt=float(sp.get("passage_to_choices_pt", 3.5)), next_pt=float(sp.get("choice_gap_pt", 1.2)), left_pt=c_ind + 5, indent_pt=-c_ind, keep_with_next=True, keep_lines=True)
    pp_ch_mid = b.get_para_pr(align="LEFT", line_spacing_pct=ls_choice, prev_pt=0, next_pt=float(sp.get("choice_gap_pt", 1.2)), left_pt=c_ind + 5, indent_pt=-c_ind, keep_with_next=True, keep_lines=True)
    pp_ch_last = b.get_para_pr(align="LEFT", line_spacing_pct=ls_choice, prev_pt=0, next_pt=float(sp.get("choice_gap_pt", 1.2)), left_pt=c_ind + 5, indent_pt=-c_ind, keep_with_next=False, keep_lines=True)
    pp_ch_5col = b.get_para_pr(align="LEFT", line_spacing_pct=ls_choice, prev_pt=float(sp.get("passage_to_choices_pt", 3.5)), next_pt=1.5, left_pt=6, keep_lines=True)
    pp_ch_cell = b.get_para_pr(align="LEFT", line_spacing_pct=ls_choice, prev_pt=0, next_pt=1.0)

    for it in items:
        if it.get("group_header"):
            b.add_paragraph(b.sec_root, text=it["group_header"], para_pr_id=pp_grp, h_font=hdr_font, l_font=l_font, size_pt=stem_sz, base_bold=True, ratio=ratio, spacing=c_space)

        disp = str(it.get("display_no") or it.get("item_no"))
        if not it.get("is_subjective") and not disp.endswith(".") and not disp.startswith("["):
            disp += "."
        pts = it.get("points")
        pts_suffix = f" [{pts:g}\u2060점]" if pts is not None else ""

        stem_pp = pp_stem_subj if it.get("is_subjective") else (pp_stem_after_grp if it.get("group_header") else pp_stem)
        b.add_paragraph(
            b.sec_root,
            text=it["stem"],
            para_pr_id=stem_pp,
            h_font=h_font,
            l_font=l_font,
            size_pt=stem_sz,
            ratio=ratio,
            spacing=c_space,
            prefix_bold=disp + " ",
            suffix_plain=pts_suffix,
            suffix_size_pt=max(8.0, stem_sz - 0.5),
        )

        # Passage box or indented plain lines
        p_lines = it.get("passage_lines") or []
        if p_lines:
            is_diag = it.get("passage_type") == "dialogue"
            is_prompt_box = it.get("passage_type") in ("box_prompt", "dialogue")
            if it.get("passage_box", True):
                para_specs = []
                for ln in p_lines:
                    m_spk = re.match(r"^([A-Za-z가-힣0-9 ]{1,12}:)\s*(.*)$", ln) if (is_diag and conv.get("dialogue_speaker_bold", True)) else None
                    use_left = is_prompt_box or ("___" in ln) or ("→" in ln)
                    if m_spk:
                        para_specs.append({
                            "prefix_bold": m_spk.group(1) + " ",
                            "text": m_spk.group(2),
                            "para_pr_id": pp_pass_left,
                            "h_font": box_font,
                            "l_font": l_font,
                            "size_pt": pass_sz,
                            "ratio": ratio,
                            "spacing": c_space,
                        })
                    else:
                        para_specs.append({
                            "text": ln,
                            "para_pr_id": pp_pass_left if use_left else pp_pass_just,
                            "h_font": box_font,
                            "l_font": l_font,
                            "size_pt": pass_sz,
                            "ratio": ratio,
                            "spacing": c_space,
                        })
                b.add_table(b.sec_root, [[{"border_fill_id": bf_solid, "paragraphs": para_specs}]], [col_w], bf_solid, pad_mm=box_pad, keep_with_next=True, prev_pt=1.5, next_pt=2.0)
            else:
                pp_ind = b.get_para_pr(align="LEFT" if is_diag else "JUSTIFY", line_spacing_pct=ls_pass, left_pt=8.0, next_pt=1.5, keep_with_next=True)
                for ln in p_lines:
                    b.add_paragraph(b.sec_root, text=ln, para_pr_id=pp_ind, h_font=h_font, l_font=l_font, size_pt=pass_sz, ratio=ratio, spacing=c_space)

        # Optional native table inside question
        tbl_data = it.get("table_data")
        if tbl_data and isinstance(tbl_data, list):
            ncols = max(len(r) for r in tbl_data)
            w_each = round(col_w / max(1, ncols), 2)
            t_rows = []
            bf_th = b.get_border_fill(width="0.12 mm", color="#000000", fill_color="#F0F2F5")
            for ri, row in enumerate(tbl_data):
                r_cells = []
                for val in row:
                    r_cells.append({
                        "border_fill_id": bf_th if ri == 0 else bf_solid,
                        "paragraphs": [{
                            "text": str(val),
                            "para_pr_id": pp_center if ri == 0 else pp_left,
                            "h_font": hdr_font if ri == 0 else h_font,
                            "l_font": l_font,
                            "size_pt": choice_sz,
                            "bold": (ri == 0),
                        }],
                    })
                t_rows.append(r_cells)
            b.add_table(b.sec_root, t_rows, [w_each] * ncols, bf_solid, pad_mm=(1.2, 1.2, 1.8, 1.8), keep_with_next=True)

        # Optional sub_box (<조 건>, <보 기>)
        sub_box = it.get("sub_box")
        if isinstance(sub_box, dict) and sub_box.get("lines"):
            sb_paras = []
            if sub_box.get("title"):
                sb_paras.append({"text": sub_box["title"], "para_pr_id": pp_box_title, "h_font": hdr_font, "l_font": l_font, "size_pt": box_sz, "bold": True})
            for ln in sub_box["lines"]:
                sb_paras.append({"text": ln, "para_pr_id": pp_pass_left, "h_font": box_font, "l_font": l_font, "size_pt": box_sz, "ratio": ratio, "spacing": c_space})
            b.add_table(b.sec_root, [[{"border_fill_id": bf_cond, "paragraphs": sb_paras}]], [col_w], bf_cond, pad_mm=box_pad, keep_with_next=True, prev_pt=1.5, next_pt=2.0)

        # Footnotes (*word: 뜻)
        fns = it.get("footnotes") or []
        if fns:
            b.add_paragraph(b.sec_root, text="   ".join(fns), para_pr_id=pp_fn, h_font=h_font, l_font=l_font, size_pt=fn_sz, ratio=ratio, spacing=c_space)

        # Choices or Subjective answer box
        choices = it.get("choices") or []
        if choices and not it.get("is_subjective"):
            c_cols = choose_choice_columns(it, conv)
            if c_cols == 5:
                joined = "   ".join(format_choice_text(CHOICE_SYMBOLS[ci], ch) for ci, ch in enumerate(choices))
                b.add_paragraph(b.sec_root, text=joined, para_pr_id=pp_ch_5col, h_font=h_font, l_font=l_font, size_pt=choice_sz, ratio=ratio, spacing=c_space)
            elif c_cols == 2:
                rows_n = (len(choices) + 1) // 2
                grid = []
                for ri in range(rows_n):
                    row_c = []
                    for ci_col in range(2):
                        idx_c = ri * 2 + ci_col
                        txt = format_choice_text(CHOICE_SYMBOLS[idx_c], choices[idx_c]) if idx_c < len(choices) else ""
                        row_c.append({
                            "border_fill_id": bf_none,
                            "min_height_mm": 4.2,
                            "paragraphs": [{"text": txt, "para_pr_id": pp_ch_cell, "h_font": h_font, "l_font": l_font, "size_pt": choice_sz, "ratio": ratio, "spacing": c_space}],
                        })
                    grid.append(row_c)
                b.add_table(b.sec_root, grid, [col_w / 2.0, col_w / 2.0], bf_none, pad_mm=(0.5, 0.5, 1.2, 1.2), keep_with_next=False, prev_pt=2.0, next_pt=1.0)
            else:
                for ci, ch in enumerate(choices):
                    sym = CHOICE_SYMBOLS[ci] if ci < 5 else f"({ci+1})"
                    pp_use = pp_ch_first if ci == 0 else (pp_ch_last if ci == len(choices) - 1 else pp_ch_mid)
                    b.add_paragraph(b.sec_root, text=format_choice_text(sym, ch), para_pr_id=pp_use, h_font=h_font, l_font=l_font, size_pt=choice_sz, ratio=ratio, spacing=c_space)
        elif it.get("is_subjective"):
            ans_lines = int(it.get("answer_box_lines") or conv.get("answer_box_lines_default", 2))
            if ans_lines > 0:
                a_paras = [{"text": "답: " + ("_" * 38), "para_pr_id": pp_pass_left, "h_font": h_font, "l_font": l_font, "size_pt": choice_sz}]
                for _ in range(ans_lines - 1):
                    a_paras.append({"text": "     " + ("_" * 38), "para_pr_id": pp_pass_left, "h_font": h_font, "l_font": l_font, "size_pt": choice_sz})
                b.add_table(b.sec_root, [[{"border_fill_id": bf_solid, "paragraphs": a_paras}]], [col_w], bf_solid, pad_mm=box_pad, keep_with_next=False, prev_pt=2.0, next_pt=1.5)

    pp_end = b.get_para_pr(align="CENTER", line_spacing_pct=140, prev_pt=12.0, next_pt=4.0)
    b.add_paragraph(b.sec_root, text="— 수고하셨습니다. (끝) —", para_pr_id=pp_end, h_font=hdr_font, l_font=l_font, size_pt=stem_sz, base_bold=True)
    return b.save_and_validate(out_path)


def _new_a4_builder(layout: dict, meta: dict) -> tuple[HwpxBuilder, float, str, str, str]:
    a4_page = {
        "paper_size": "A4",
        "width_mm": 210.0,
        "height_mm": 297.0,
        "margins_mm": {"top": 18.0, "bottom": 16.0, "left": 18.0, "right": 18.0, "header": 8.0, "footer": 10.0},
    }
    b = HwpxBuilder(layout, page_override=a4_page)
    b.configure_section_and_footer(meta, initial_cols=1, gap_mm=0.0, sep_line=False)
    full_w = 210.0 - 36.0 - 1.0
    typo = layout["typography"]
    return b, full_w, typo["body_hangul_font"], typo["body_latin_font"], typo.get("header_font", typo["body_hangul_font"])


def render_answer_key_hwpx(data: dict, layout: dict, out_path: Path) -> list[str]:
    meta = data["meta"]
    items = data["items"]
    b, full_w, h_font, l_font, hdr_font = _new_a4_builder(layout, meta)

    pp_t = b.get_para_pr(align="CENTER", line_spacing_pct=140, next_pt=4.0)
    pp_sub = b.get_para_pr(align="CENTER", line_spacing_pct=130, next_pt=10.0)
    pp_h = b.get_para_pr(align="LEFT", line_spacing_pct=140, prev_pt=10.0, next_pt=4.0, keep_with_next=True)
    pp_item_h = b.get_para_pr(align="LEFT", line_spacing_pct=140, prev_pt=7.0, next_pt=2.0, keep_with_next=True)
    pp_bul = b.get_para_pr(align="LEFT", line_spacing_pct=145, left_pt=10.0, next_pt=1.5)
    pp_c = b.get_para_pr(align="CENTER", line_spacing_pct=125)

    b.add_paragraph(b.sec_root, text=f"{meta.get('school_name','')} {meta.get('grade','')} {meta.get('exam_type','')} — 정답 및 상세 해설지", para_pr_id=pp_t, h_font=hdr_font, l_font=l_font, size_pt=14.0, base_bold=True, color="#1B365D")
    b.add_paragraph(b.sec_root, text=f"제작: {meta.get('academy_name','')}   |   범위: {meta.get('scope_summary','')}", para_pr_id=pp_sub, h_font=h_font, l_font=l_font, size_pt=9.5, color="#444444")

    b.add_paragraph(b.sec_root, text="1. 빠른 정답표", para_pr_id=pp_h, h_font=hdr_font, l_font=l_font, size_pt=11.0, base_bold=True)
    bf_grid = b.get_border_fill(width="0.12 mm", color="#444444")
    bf_head = b.get_border_fill(width="0.12 mm", color="#444444", fill_color="#EAEFF5")

    cols = 5
    rows_n = (len(items) + cols - 1) // cols
    t_rows = []
    for br in range(rows_n):
        row_no, row_an = [], []
        for bc in range(cols):
            idx = br * cols + bc
            if idx < len(items):
                it = items[idx]
                no_txt = f"{it.get('display_no', it.get('item_no'))} ({it.get('points','')}점)"
                an_txt = str(it.get("answer", ""))
                if len(an_txt) > 24:
                    an_txt = an_txt[:22] + "…"
            else:
                no_txt, an_txt = "", ""
            row_no.append({"border_fill_id": bf_head, "min_height_mm": 5.5, "paragraphs": [{"text": no_txt, "para_pr_id": pp_c, "h_font": hdr_font, "l_font": l_font, "size_pt": 8.5, "bold": True}]})
            row_an.append({"border_fill_id": bf_grid, "min_height_mm": 6.0, "paragraphs": [{"text": an_txt, "para_pr_id": pp_c, "h_font": h_font, "l_font": l_font, "size_pt": 8.5}]})
        t_rows.append(row_no)
        t_rows.append(row_an)
    b.add_table(b.sec_root, t_rows, [full_w / cols] * cols, bf_grid, pad_mm=(1.2, 1.2, 1.5, 1.5))

    b.add_paragraph(b.sec_root, text="2. 문항별 상세 해설 · 출제의도 · 원문 대비 변형 내역", para_pr_id=pp_h, h_font=hdr_font, l_font=l_font, size_pt=11.0, base_bold=True)
    for it in items:
        head = f"{it.get('display_no', it.get('item_no'))}  |  정답: {it.get('answer','')}  |  [{it.get('major_type','')}/{it.get('sub_type','')}]  ({it.get('points','')}점)"
        b.add_paragraph(b.sec_root, text=head, para_pr_id=pp_item_h, h_font=hdr_font, l_font=l_font, size_pt=10.0, base_bold=True, color="#1B365D")
        for label, key in [("출처", "source_ref"), ("출제의도", "examiner_intent"), ("원문 변형", "modification_note"), ("해설", "explanation")]:
            val = (it.get(key) or "").strip()
            if val:
                b.add_paragraph(b.sec_root, text=val, para_pr_id=pp_bul, h_font=h_font, l_font=l_font, size_pt=9.0, prefix_bold=f"• {label}: ")
        wca = it.get("wrong_choice_analysis") or []
        if wca:
            b.add_paragraph(b.sec_root, text=" / ".join(wca), para_pr_id=pp_bul, h_font=h_font, l_font=l_font, size_pt=8.8, prefix_bold="• 오답 분석: ")

    return b.save_and_validate(out_path)


def render_structured_report_hwpx(data: dict, layout: dict, out_path: Path) -> list[str]:
    meta = data.get("meta") or {}
    b, full_w, h_font, l_font, hdr_font = _new_a4_builder(layout, meta)

    pp_t = b.get_para_pr(align="CENTER", line_spacing_pct=140, next_pt=4.0)
    pp_sub = b.get_para_pr(align="CENTER", line_spacing_pct=130, next_pt=10.0)
    pp_h = b.get_para_pr(align="LEFT", line_spacing_pct=140, prev_pt=10.0, next_pt=4.0, keep_with_next=True)
    pp_p = b.get_para_pr(align="JUSTIFY", line_spacing_pct=148, next_pt=3.0)
    pp_bul = b.get_para_pr(align="LEFT", line_spacing_pct=142, left_pt=12.0, indent_pt=-8.0, next_pt=2.0)
    pp_c = b.get_para_pr(align="CENTER", line_spacing_pct=130)
    pp_l = b.get_para_pr(align="LEFT", line_spacing_pct=135)

    bf_grid = b.get_border_fill(width="0.12 mm", color="#666666")
    bf_th = b.get_border_fill(width="0.12 mm", color="#666666", fill_color="#E8EEF5")

    b.add_paragraph(b.sec_root, text=data.get("title", "분석 보고서"), para_pr_id=pp_t, h_font=hdr_font, l_font=l_font, size_pt=15.0, base_bold=True, color="#1B365D")
    if data.get("subtitle"):
        b.add_paragraph(b.sec_root, text=data["subtitle"], para_pr_id=pp_sub, h_font=h_font, l_font=l_font, size_pt=9.5, color="#555555")

    for sec in data.get("sections") or []:
        b.add_paragraph(b.sec_root, text=sec.get("heading", ""), para_pr_id=pp_h, h_font=hdr_font, l_font=l_font, size_pt=11.5, base_bold=True, color="#1B365D")
        for p_txt in sec.get("paragraphs") or []:
            b.add_paragraph(b.sec_root, text=p_txt, para_pr_id=pp_p, h_font=h_font, l_font=l_font, size_pt=9.5)
        for bul in sec.get("bullets") or []:
            b.add_paragraph(b.sec_root, text=f"• {bul}", para_pr_id=pp_bul, h_font=h_font, l_font=l_font, size_pt=9.5)

        tbl_spec = sec.get("table")
        if isinstance(tbl_spec, dict) and tbl_spec.get("headers") and tbl_spec.get("rows"):
            headers = tbl_spec["headers"]
            rows = tbl_spec["rows"]
            ncols = len(headers)
            t_rows = [[
                {"border_fill_id": bf_th, "min_height_mm": 6.0, "paragraphs": [{"text": str(h), "para_pr_id": pp_c, "h_font": hdr_font, "l_font": l_font, "size_pt": 9.0, "bold": True}]}
                for h in headers
            ]]
            for row in rows:
                t_rows.append([
                    {"border_fill_id": bf_grid, "min_height_mm": 5.5, "paragraphs": [{"text": str(val), "para_pr_id": pp_l, "h_font": h_font, "l_font": l_font, "size_pt": 8.8}]}
                    for val in row[:ncols]
                ])
            b.add_table(b.sec_root, t_rows, [full_w / ncols] * ncols, bf_grid, pad_mm=(1.4, 1.4, 2.0, 2.0))

    return b.save_and_validate(out_path)


def convert_hwpx_to_hwp_com(hwpx_path: Path, hwp_out: Path, timeout_sec: int = 18) -> tuple[bool, str]:
    code = (
        "import sys, pyhwpx\n"
        "src, dst = sys.argv[1], sys.argv[2]\n"
        "hwp = pyhwpx.Hwp(visible=False)\n"
        "try:\n"
        "    hwp.open(src)\n"
        "    hwp.save_as(dst, format='HWP')\n"
        "finally:\n"
        "    hwp.quit()\n"
    )
    try:
        proc = subprocess.run([sys.executable, "-c", code, str(hwpx_path.resolve()), str(hwp_out.resolve())], capture_output=True, text=True, timeout=timeout_sec)
        if proc.returncode == 0 and hwp_out.exists():
            return True, "ok"
        return False, (proc.stderr or proc.stdout or "COM conversion failed").strip()[:250]
    except subprocess.TimeoutExpired:
        return False, f"COM timed out after {timeout_sec}s"
    except Exception as exc:
        return False, str(exc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render XSD-validated editable HWPX deliverables")
    parser.add_argument("--mode", choices=["exam", "answer_key", "prediction_report", "school_report"], required=True)
    parser.add_argument("--input", required=True, help="Input JSON file")
    parser.add_argument("--layout", required=True, help="layout_profile.json path")
    parser.add_argument("--out", required=True, help="Output .hwpx path")
    parser.add_argument("--convert-hwp", action="store_true", help="Also attempt legacy .hwp conversion via Hancom COM")
    args = parser.parse_args()

    data = json.loads(Path(args.input).expanduser().resolve().read_text(encoding="utf-8"))
    layout = json.loads(Path(args.layout).expanduser().resolve().read_text(encoding="utf-8"))
    out = Path(args.out).expanduser().resolve()

    if args.mode == "exam":
        issues = render_exam_hwpx(data, layout, out)
    elif args.mode == "answer_key":
        issues = render_answer_key_hwpx(data, layout, out)
    else:
        issues = render_structured_report_hwpx(data, layout, out)

    res = {
        "status": "ok" if not issues else "validation_warning",
        "mode": args.mode,
        "format": "hwpx",
        "out": str(out),
        "xsd_validation_issues": issues,
    }
    if args.convert_hwp:
        hwp_path = out.with_suffix(".hwp")
        ok, msg = convert_hwpx_to_hwp_com(out, hwp_path)
        res["legacy_hwp"] = {"ok": ok, "path": str(hwp_path) if ok else None, "msg": msg}

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if not issues else 2


if __name__ == "__main__":
    raise SystemExit(main())
