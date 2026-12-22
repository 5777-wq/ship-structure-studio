# -*- coding: utf-8 -*-
"""M4 正式计算书 Word 排版公共模块。

A4 竖放（210×297 mm），上下 25.4 mm、左右 22 mm；黑体标题 + 宋体小四正文 +
Times New Roman 数字英文；页眉/页脚 PAGE 域；封面无页眉页脚；静态目录页码占位
（由 export_pdf_toc.py 两遍导出后回写真实正文页码）；细框工程表（首行深蓝底白字、
跨页自动重复表头、行内禁止跨页劈裂）；高清插图与图题。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

import os
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("SHIP_STUDIO_OUT", str(Path.cwd() / "studio_out")))
FONT_CN = "宋体"
FONT_HEI = "黑体"
FONT_EN = "Times New Roman"
HEADER_FILL = "1F4E78"
BORDER_COLOR = "A6A6A6"
TOC_HEADER = ("章节与标题", "页码")


# ---------------------------------------------------------------------------
# 文本/数值格式化（禁止 None 入表）
# ---------------------------------------------------------------------------
def cell_text(v, dash: str = "—") -> str:
    if v is None:
        return dash
    if isinstance(v, bool):
        return "PASS" if v else "FAIL"
    if isinstance(v, float):
        if v != v:  # NaN
            return dash
        return f"{v:g}"
    s = str(v).strip()
    if s == "" or s.lower() in ("none", "nan"):
        return dash
    return s


def num(v, nd: int = 2, dash: str = "—") -> str:
    if v is None:
        return dash
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return dash


def pct(v, nd: int = 2, dash: str = "—") -> str:
    if v is None:
        return dash
    try:
        return f"{float(v):.{nd}f}%"
    except Exception:
        return dash


def fx(name) -> str:
    """规范型材名：x -> ×，去掉多余的 .0（T700.0x10.0+100x10.0 -> T700×10+100×10）"""
    if name is None:
        return "—"
    s = str(name).replace("x", "×").replace("X", "×")
    s = re.sub(r"(\d+)\.0(?=\D|$)", r"\1", s)
    return s


def comp_profile(c: Dict) -> str:
    """从 M2 构件记录中动态提取选用型材名。"""
    a = c.get("actual")
    if isinstance(a, dict):
        if a.get("profile_name"):
            return fx(a["profile_name"])
        if isinstance(a.get("profile"), dict) and a["profile"].get("name"):
            return fx(a["profile"]["name"])
    ex = c.get("extra") or {}
    if isinstance(ex, dict):
        if isinstance(ex.get("profile"), str):
            return fx(ex["profile"])
        if isinstance(ex.get("profile"), dict) and ex["profile"].get("name"):
            return fx(ex["profile"]["name"])
        if ex.get("profile_name"):
            return fx(ex["profile_name"])
    if isinstance(a, str):
        return fx(a)
    return ""


def comp_section(c: Dict) -> Dict:
    a = c.get("actual")
    if isinstance(a, dict) and isinstance(a.get("section"), dict):
        return a["section"]
    ex = c.get("extra") or {}
    if isinstance(ex, dict) and isinstance(ex.get("section"), dict):
        return ex["section"]
    return {}


def actual_profile_dict(c: Dict) -> Dict:
    a = c.get("actual")
    if isinstance(a, dict) and isinstance(a.get("profile"), dict):
        return a["profile"]
    ex = c.get("extra") or {}
    if isinstance(ex, dict) and isinstance(ex.get("profile"), dict):
        return ex["profile"]
    return {}


# ---------------------------------------------------------------------------
# 字体/段落/域
# ---------------------------------------------------------------------------
def set_run_font(run, size: float = 10.5, bold: bool = False, color: Optional[str] = None,
                 cn: str = FONT_CN, en: str = FONT_EN, italic: bool = False):
    run.font.name = en
    run.font.size = Pt(size)
    run.font.bold = bool(bold)
    run.font.italic = bool(italic)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.rFonts
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), en)
    rFonts.set(qn("w:hAnsi"), en)
    rFonts.set(qn("w:eastAsia"), cn)
    rFonts.set(qn("w:cs"), en)


def _style_font(style, size: float, bold: bool, cn: str = FONT_CN, en: str = FONT_EN, color: str = "000000"):
    style.font.name = en
    style.font.size = Pt(size)
    style.font.bold = bool(bold)
    style.font.color.rgb = RGBColor.from_string(color)
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.rFonts
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), en)
    rFonts.set(qn("w:hAnsi"), en)
    rFonts.set(qn("w:eastAsia"), cn)
    rFonts.set(qn("w:cs"), en)


def _para_bottom_border(p, color: str = "808080", sz: int = 6):
    pPr = p._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(sz))
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)


def _add_page_field(paragraph, placeholder: str = "1", size: float = 9.0):
    run = paragraph.add_run()
    set_run_font(run, size=size)
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t")
    t.text = placeholder
    fld3 = OxmlElement("w:fldChar")
    fld3.set(qn("w:fldCharType"), "end")
    run._r.append(fld1)
    r2 = paragraph.add_run()
    set_run_font(r2, size=size)
    r2._r.append(instr)
    r3 = paragraph.add_run()
    set_run_font(r3, size=size)
    r3._r.append(fld2)
    r4 = paragraph.add_run(placeholder)
    set_run_font(r4, size=size)
    r5 = paragraph.add_run()
    set_run_font(r5, size=size)
    r5._r.append(fld3)


def setup_document() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    sec.header_distance = Cm(1.3)
    sec.footer_distance = Cm(1.3)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    _style_font(normal, 10.5, False)
    pf = normal.paragraph_format
    pf.line_spacing = 1.3
    pf.space_before = Pt(0)
    pf.space_after = Pt(2.0)
    pf.first_line_indent = Cm(0)

    specs = [
        ("Heading 1", 16.0, True, FONT_HEI, 12, 8, True),
        ("Heading 2", 13.0, True, FONT_HEI, 8, 4, False),
        ("Heading 3", 11.0, True, FONT_HEI, 6, 3, False),
    ]
    for name, size, bold, cn, before, after, pb in specs:
        st = doc.styles[name]
        _style_font(st, size, bold, cn=cn)
        pf = st.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        pf.line_spacing = 1.2
        pf.keep_with_next = True
        pf.page_break_before = pb
        pf.first_line_indent = Cm(0)

    # Word 打开/导出时更新 PAGE 域
    settings = doc.settings.element
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)
    return doc


def setup_header_footer(doc: Document, header_text: str):
    sec = doc.sections[0]
    # 默认页眉（第2页起）
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hp.paragraph_format.space_after = Pt(0)
    for r in list(hp.runs):
        r._r.getparent().remove(r._r)
    run = hp.add_run(header_text)
    set_run_font(run, size=9.0, color="404040")
    _para_bottom_border(hp, color="808080", sz=6)
    # 默认页脚（第2页起）：- 第 X 页 -
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(0)
    r = fp.add_run("- 第 ")
    set_run_font(r, size=9.0, color="404040")
    _add_page_field(fp, placeholder="1", size=9.0)
    r = fp.add_run(" 页 -")
    set_run_font(r, size=9.0, color="404040")
    # 封面首页页眉/页脚留空
    fph = sec.first_page_header.paragraphs[0]
    fph.text = ""
    fpf = sec.first_page_footer.paragraphs[0]
    fpf.text = ""


def add_cover(doc: Document, course: str, title: str, subtitle: str, meta_rows: Sequence[Tuple[str, str]],
              date_text: str = "2026 年 12 月"):
    def cp(text, size, bold=True, cn=FONT_HEI, before=0, after=8, color="000000"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold, cn=cn, color=color)
        return p

    cp("", 12, False, before=46, after=0)
    cp(course, 16.0, True, FONT_HEI, before=10, after=30)
    cp("船舶结构设计课程设计计算书", 13.0, False, FONT_HEI, before=0, after=22, color="404040")
    cp(title, 23.0, True, FONT_HEI, before=8, after=14)
    cp(subtitle, 13.0, False, FONT_HEI, before=0, after=46, color="404040")

    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = [4.2, 12.2]
    for label, value in list(meta_rows) + [("编制日期", date_text)]:
        row = table.add_row()
        _set_row_cant_split(row)
        _cell_text(row.cells[0], f"{label}：", size=11.5, bold=False, align="right", cn=FONT_HEI)
        _cell_text(row.cells[1], value, size=11.5, bold=False, align="left", cn=FONT_CN)
        _cell_bottom_border(row.cells[1], color="404040", sz=6)
        _cell_margins(row.cells[0], 60, 60, 60, 80)
        _cell_margins(row.cells[1], 60, 60, 80, 60)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for cell in table.columns[i].cells:
            cell.width = Cm(w)
    _tbl_no_borders(table)
    doc.add_page_break()


# ---------------------------------------------------------------------------
# 目录（静态占位，两遍导出口径）
# ---------------------------------------------------------------------------
def _tbl_borders(table, color: str = BORDER_COLOR, sz: int = 4):
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def _tbl_no_borders(table):
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblPr.append(borders)


def _cell_margins(cell, top=45, bottom=45, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = tcPr.find(qn("w:tcMar"))
    if mar is None:
        mar = OxmlElement("w:tcMar")
        tcPr.append(mar)
    for tag, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:w"), str(int(val)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)


def _cell_bottom_border(cell, color: str = BORDER_COLOR, sz: int = 4):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(sz))
    bottom.set(qn("w:space"), "0")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)


def _set_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trPr.append(cant)


def _set_repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)


def _shade_cell(cell, fill: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _cell_text(cell, text: str, size: float = 8.5, bold: bool = False,
               align: str = "left", color: Optional[str] = None, cn: str = FONT_CN):
    p = cell.paragraphs[0]
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                   "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.left_indent = Cm(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.0
    run = p.add_run(cell_text(text))
    set_run_font(run, size=size, bold=bold, color=color, cn=cn)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def _fixed_table(table, widths: Sequence[float]):
    table.autofit = False
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(int(sum(widths) / 2.54 * 1440)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for cell in table.columns[i].cells:
            cell.width = Cm(w)


def add_toc(doc: Document, entries: Sequence[Dict], title: str = "目  录"):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run(title)
    set_run_font(r, size=16.0, bold=True, cn=FONT_HEI)
    widths = [15.0, 1.6]
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _tbl_borders(table, color="BFBFBF", sz=4)
    hdr = table.rows[0]
    _set_row_cant_split(hdr)
    _set_repeat_header(hdr)
    for j, txt in enumerate(TOC_HEADER):
        _shade_cell(hdr.cells[j], HEADER_FILL)
        _cell_text(hdr.cells[j], txt, size=9.5, bold=True, align="center", color="FFFFFF")
        _cell_margins(hdr.cells[j], 55, 55, 70, 70)
    for ent in entries:
        row = table.add_row()
        _set_row_cant_split(row)
        lvl = int(ent.get("level", 1))
        title_txt = str(ent["title"])
        c0, c1 = row.cells
        _cell_margins(c0, 45, 45, 80, 80)
        _cell_margins(c1, 45, 45, 40, 40)
        p0 = c0.paragraphs[0]
        for rr in list(p0.runs):
            rr._r.getparent().remove(rr._r)
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p0.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0 if lvl == 1 else 0.55)
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        rr = p0.add_run(title_txt)
        set_run_font(rr, size=10.5 if lvl == 1 else 9.8, bold=(lvl == 1), cn=FONT_HEI if lvl == 1 else FONT_CN)
        c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _cell_text(c1, "··", size=10.0, bold=(lvl == 1), align="center")
    _fixed_table(table, widths)
    return table


# ---------------------------------------------------------------------------
# 正文/公式/表格/插图
# ---------------------------------------------------------------------------
def heading(doc: Document, text: str, level: int = 1):
    p = doc.add_paragraph(style=f"Heading {level}")
    r = p.add_run(text)
    set_run_font(r, size={1: 16.0, 2: 13.0, 3: 11.0}[level], bold=True,
                 cn=FONT_HEI, color="000000")
    return p


def para(doc: Document, text: str, indent: bool = True, size: float = 10.5,
         bold: bool = False, align: str = "justify", space_after: float = 3.0):
    p = doc.add_paragraph()
    p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "left": WD_ALIGN_PARAGRAPH.LEFT,
                   "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0.74 if indent else 0)
    pf.line_spacing = 1.3
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    r = p.add_run(str(text))
    set_run_font(r, size=size, bold=bold)
    return p


def bullet(doc: Document, text: str, size: float = 10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(0.74)
    pf.first_line_indent = Cm(-0.4)
    pf.line_spacing = 1.3
    pf.space_after = Pt(2.0)
    r = p.add_run("• " + str(text))
    set_run_font(r, size=size)
    return p


def formula(doc: Document, text: str, size: float = 10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(2)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.15
    r = p.add_run(text)
    set_run_font(r, size=size, italic=False)
    return p


def caption(doc: Document, text: str, before: float = 4.0, after: float = 4.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.0
    r = p.add_run(text)
    set_run_font(r, size=9.5, bold=False, cn=FONT_CN)
    return p


def add_table(doc: Document, headers: Sequence[str], rows: Sequence[Sequence[object]],
              widths: Sequence[float], title: Optional[str] = None,
              font_size: float = 8.5, header_size: Optional[float] = None,
              aligns: Optional[Sequence[str]] = None, row_height_pt: Optional[float] = None):
    if title:
        cp = caption(doc, title, before=4.0, after=2.5)
        cp.paragraph_format.keep_with_next = True
        for r in cp.runs:
            r.font.bold = True
    header_size = header_size or font_size
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _tbl_borders(table, color=BORDER_COLOR, sz=4)
    hdr = table.rows[0]
    _set_row_cant_split(hdr)
    _set_repeat_header(hdr)
    for j, h in enumerate(headers):
        _shade_cell(hdr.cells[j], HEADER_FILL)
        _cell_text(hdr.cells[j], h, size=header_size, bold=True, align="center", color="FFFFFF")
        _cell_margins(hdr.cells[j], 45, 45, 55, 55)
    if row_height_pt:
        hdr.height = Pt(row_height_pt)
    aligns = list(aligns or ["left"] * len(headers))
    for row_vals in rows:
        row = table.add_row()
        _set_row_cant_split(row)
        for j, val in enumerate(row_vals):
            _cell_text(row.cells[j], cell_text(val), size=font_size, bold=False,
                       align=aligns[j] if j < len(aligns) else "left")
            _cell_margins(row.cells[j], 35, 35, 55, 55)
        if row_height_pt:
            row.height = Pt(row_height_pt)
    _fixed_table(table, widths)
    # 表后留小间距
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(0)
    sp.paragraph_format.line_spacing = 1.0
    sp_run = sp.add_run("")
    set_run_font(sp_run, size=3.0)
    return table


def add_figure(doc: Document, image_path: Path, fig_caption: str,
               width_cm: float = 14.0, max_height_cm: float = 18.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    with Image.open(str(image_path)) as im:
        w, h = im.size
    height_cm = width_cm * h / w
    if height_cm > max_height_cm:
        height_cm = max_height_cm
        width_cm = height_cm * w / h
    run = p.add_run()
    run.add_picture(str(image_path), width=Cm(width_cm))
    cp = caption(doc, fig_caption, before=1.5, after=6.0)
    return cp


def page_break(doc: Document):
    doc.add_page_break()


def finalize(doc: Document, title: str, subject: str):
    cp = doc.core_properties
    cp.title = title
    cp.subject = subject
    cp.author = "船海1班"
    cp.last_modified_by = "船海1班"
    cp.keywords = "船舶结构设计;宁东湖282;CCS 2026"
    cp.comments = ""


def save_with_toc_sidecar(doc: Document, docx_path: Path, toc_path: Path,
                          pdf_name: str, entries: Sequence[Dict], header_text: str):
    setup_header_footer(doc, header_text)
    OUT.mkdir(exist_ok=True)
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))
    payload = {
        "docx": docx_path.name,
        "pdf": pdf_name,
        "toc_header": list(TOC_HEADER),
        "entries": [{"key": e["key"], "level": int(e.get("level", 1)),
                     "title": e["title"], "page": e.get("page")} for e in entries],
    }
    toc_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload
