# -*- coding: utf-8 -*-
"""M4 正式计算书与手写精简版 Word 排版公共模块。

A4 竖放（210×297 mm）；黑体标题 + 宋体正文 + Times New Roman 数字英文 +
Cambria Math 原生 OMML 公式（带右对齐编号）；无框点线制表位目录（由 export_pdf_toc.py
两遍导出后回写真实正文页码）；经典工科三线表（顶底 1.5 pt 黑线、表头下 0.75 pt 黑线、
浅灰表头底色、无竖线）；行内上下标与工程短编号映射。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as xml_escape

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("SHIP_STUDIO_OUT", str(Path.cwd() / "studio_out")))
FONT_CN = "宋体"
FONT_HEI = "黑体"
FONT_EN = "Times New Roman"
FONT_MATH = "Cambria Math"
HEADER_FILL = "F2F2F2"
BORDER_COLOR = "D9D9D9"
TOC_HEADER = ("章节与标题", "页码")
TOC_TAB_POS_TWIPS = 9412  # 16.6 cm text width (21.0 - 2.2 - 2.2)

# ---------------------------------------------------------------------------
# 行内下标映射（保留 ReH=235 / W0 / I0 / i0 等无下划线字串不被拆分）
# ---------------------------------------------------------------------------
_SUB_EXACT: List[Tuple[str, str, str]] = [
    ("A_transom", "A", "尾封"),
    ("P_allow", "P", "许"),
    ("M_s,ref", "M", "s,ref"),
    ("F_s,ref", "F", "s,ref"),
    ("W_bottom", "W", "底"),
    ("W_deck", "W", "甲"),
    ("σ_comp", "σ", "工作"),
    ("L_rule", "L", "规"),
    ("W_甲板", "W", "甲板"),
    ("x_mid", "x", "舯"),
    ("τ_max", "τ", "max"),
    ("M_min", "M", "min"),
    ("M_max", "M", "max"),
    ("N_min", "N", "min"),
    ("N_max", "N", "max"),
    ("y_hog", "y", "拱"),
    ("y_sag", "y", "垂"),
    ("x_AP", "x", "AP"),
    ("σ_cr", "σ", "cr"),
    ("τ_cr", "τ", "cr"),
    ("A_ov", "A", "ov"),
    ("W_甲", "W", "甲"),
    ("W_底", "W", "底"),
    ("M_s", "M", "s"),
    ("N_s", "N", "s"),
    ("M_w", "M", "w"),
    ("F_w", "F", "w"),
    ("M_1", "M", "1"),
    ("z_n", "z", "n"),
    ("z_T", "z", "T"),
    ("y_T", "y", "T"),
    ("z_D", "z", "D"),
    ("V_D", "V", "D"),
    ("σ_s", "σ", "s"),
    ("σ_1", "σ", "1"),
    ("σ_E", "σ", "E"),
    ("σ_u", "σ", "u"),
    ("τ_s", "τ", "s"),
    ("τ_1", "τ", "1"),
    ("K_F", "K", "F"),
    ("K_M", "K", "M"),
    ("K_w", "K", "w"),
    ("K_1", "K", "1"),
    ("K_2", "K", "2"),
    ("t_b", "t", "b"),
    ("t_1", "t", "1"),
    ("x_g", "x", "g"),
    ("x_b", "x", "b"),
    ("b_i", "b", "i"),
    ("l_i", "l", "i"),
    ("Q_y", "Q", "y"),
    ("Q_i", "Q", "i"),
    ("C_y", "C", "y"),
    ("C_b", "C", "b"),
    ("W_0", "W", "0"),
    ("I_0", "I", "0"),
    ("i_0", "i", "0"),
    ("A_0", "A", "0"),
]
_SUB_MAP: Dict[str, Tuple[str, str]] = {k: (b, s) for k, b, s in _SUB_EXACT}
_SUB_RE = re.compile(
    "(?<![A-Za-z_])(" + "|".join(re.escape(k) for k, _, _ in _SUB_EXACT) + ")(?![A-Za-z0-9_])"
)

# ---------------------------------------------------------------------------
# 短工程编号映射（替代 JSON snake_case ID）
# ---------------------------------------------------------------------------
_EXACT_SHORT_ID: Dict[str, str] = {
    "BH_wt_spacing_check": "BH-W0",
    "BH_wing_plate": "BH-W1",
    "BH_wing_stiffener": "BH-W2",
    "BH_wing_horizontal_girder": "BH-W3",
    "BH_swash_plate_fr46": "BH-S1",
    "BH_swash_stiffener_fr46": "BH-S2",
    # 平面水密横舱壁（按 Fr4/24/26/78/86 统一编号）
    "BH_fr4_aft_peak_bottom_strake": "BH4-1",
    "BH_fr4_aft_peak_top_strake": "BH4-2",
    "BH_fr4_aft_peak_stiffener": "BH4-3",
    "BH_fr4_aft_peak_vertical_girder": "BH4-4",
    "BH_fr4_aft_peak_horizontal_girder": "BH4-5",
    "BH_fr24_er_fwd_bottom_strake": "BH24-1",
    "BH_fr24_er_fwd_top_strake": "BH24-2",
    "BH_fr24_er_fwd_stiffener": "BH24-3",
    "BH_fr24_er_fwd_vertical_girder": "BH24-4",
    "BH_fr24_er_fwd_horizontal_girder": "BH24-5",
    "BH_fr26_cargo_aft_bottom_strake": "BH26-1",
    "BH_fr26_cargo_aft_top_strake": "BH26-2",
    "BH_fr26_cargo_aft_stiffener": "BH26-3",
    "BH_fr26_cargo_aft_vertical_girder": "BH26-4",
    "BH_fr26_cargo_aft_horizontal_girder": "BH26-5",
    "BH_fr78_cargo_fwd_bottom_strake": "BH78-1",
    "BH_fr78_cargo_fwd_top_strake": "BH78-2",
    "BH_fr78_cargo_fwd_stiffener": "BH78-3",
    "BH_fr78_cargo_fwd_vertical_girder": "BH78-4",
    "BH_fr78_cargo_fwd_horizontal_girder": "BH78-5",
    "BH_fr86_collision_bottom_strake": "BH86-1",
    "BH_fr86_collision_top_strake": "BH86-2",
    "BH_fr86_collision_stiffener": "BH86-3",
    "BH_fr86_collision_vertical_girder": "BH86-4",
    "BH_fr86_collision_horizontal_girder": "BH86-5",
    # 两层甲板室
    "DH1_wall_plate": "DH1-1",
    "DH1_deck_plate": "DH1-2",
    "DH1_wall_stiffener": "DH1-3",
    "DH1_wall_strong_stiffener": "DH1-4",
    "DH1_deck_beam": "DH1-5",
    "DH1_deck_girder": "DH1-6",
    "DH1_deck_strong_beam": "DH1-7",
    "DH2_wall_plate": "DH2-1",
    "DH2_deck_plate": "DH2-2",
    "DH2_wall_stiffener": "DH2-3",
    "DH2_wall_strong_stiffener": "DH2-4",
    "DH2_deck_beam": "DH2-5",
    "DH2_deck_girder": "DH2-6",
    "DH2_deck_strong_beam": "DH2-7",
}


def short_comp_id(cid: str) -> str:
    """将 JSON 内部构件键名转换为简洁规范的工程编号。"""
    s = str(cid).strip()
    if s in _EXACT_SHORT_ID:
        return _EXACT_SHORT_ID[s]
    m = re.match(r"^(G\d+|P\d+|ER\d+|EN\d+|B\d+)(?:_|$)", s)
    if m:
        return m.group(1)
    m_bh = re.match(r"^BH_fr(\d+)_.*?(bottom_strake|top_strake|stiffener|vertical_girder|horizontal_girder)$", s)
    if m_bh:
        idx = {"bottom_strake": 1, "top_strake": 2, "stiffener": 3,
               "vertical_girder": 4, "horizontal_girder": 5}[m_bh.group(2)]
        return f"BH{m_bh.group(1)}-{idx}"
    m_swp = re.match(r"^BH_swash_plate_fr(\d+)$", s)
    if m_swp:
        return f"BH-S{m_swp.group(1)}-1"
    m_sws = re.match(r"^BH_swash_stiffener_fr(\d+)$", s)
    if m_sws:
        return f"BH-S{m_sws.group(1)}-2"
    return s


# ---------------------------------------------------------------------------
# 文本/数值格式化（禁止 None 入表）
# ---------------------------------------------------------------------------
def cell_text(v, dash: str = "—") -> str:
    if v is None:
        return dash
    if isinstance(v, bool):
        return "满足" if v else "不满足"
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
    """从构件记录中动态提取选用型材名。"""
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
# 字体/行内上下标/段落/域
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


def add_rich_runs(paragraph, text: str, size: float = 10.5, bold: bool = False,
                  color: Optional[str] = None, cn: str = FONT_CN, en: str = FONT_EN,
                  italic: bool = False):
    """写入文本并自动将 M_s、z_n、V_D、σ_1、τ_max 等下划线工程符号转为真下标 run。"""
    s = str(text)
    if "_" not in s:
        r = paragraph.add_run(s)
        set_run_font(r, size=size, bold=bold, color=color, cn=cn, en=en, italic=italic)
        return
    pos = 0
    for m in _SUB_RE.finditer(s):
        if m.start() > pos:
            r = paragraph.add_run(s[pos:m.start()])
            set_run_font(r, size=size, bold=bold, color=color, cn=cn, en=en, italic=italic)
        base, sub = _SUB_MAP[m.group(1)]
        rb = paragraph.add_run(base)
        set_run_font(rb, size=size, bold=bold, color=color, cn=cn, en=en, italic=italic)
        rs = paragraph.add_run(sub)
        set_run_font(rs, size=size, bold=bold, color=color, cn=cn, en=en, italic=False)
        rs.font.subscript = True
        pos = m.end()
    if pos < len(s):
        r = paragraph.add_run(s[pos:])
        set_run_font(r, size=size, bold=bold, color=color, cn=cn, en=en, italic=italic)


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


def setup_document(top_cm: float = 2.05, bottom_cm: float = 2.05,
                   left_cm: float = 2.2, right_cm: float = 2.2,
                   header_dist_cm: float = 1.1, footer_dist_cm: float = 1.1,
                   first_page_diff: bool = True) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(top_cm)
    sec.bottom_margin = Cm(bottom_cm)
    sec.left_margin = Cm(left_cm)
    sec.right_margin = Cm(right_cm)
    sec.header_distance = Cm(header_dist_cm)
    sec.footer_distance = Cm(footer_dist_cm)
    sec.different_first_page_header_footer = first_page_diff

    normal = doc.styles["Normal"]
    _style_font(normal, 10.5, False)
    pf = normal.paragraph_format
    pf.line_spacing = 1.2
    pf.space_before = Pt(0)
    pf.space_after = Pt(1.5)
    pf.first_line_indent = Cm(0)

    specs = [
        ("Heading 1", 15.0, True, FONT_HEI, 12, 7, True),
        ("Heading 2", 12.5, True, FONT_HEI, 8, 4, False),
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

    settings = doc.settings.element
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)
    if settings.find(qn("w:doNotCompressPictures")) is None:
        settings.append(OxmlElement("w:doNotCompressPictures"))
    return doc


def add_landscape_figure_page(doc: Document, image_path: Path, fig_caption: str,
                              width_cm: float = 25.6, max_height_cm: float = 16.8,
                              restore_portrait: bool = True):
    """Insert a dedicated landscape A4 page for wide engineering figures."""
    from docx.enum.section import WD_ORIENT, WD_SECTION
    lsec = doc.add_section(WD_SECTION.NEW_PAGE)
    lsec.orientation = WD_ORIENT.LANDSCAPE
    lsec.page_width = Cm(29.7)
    lsec.page_height = Cm(21.0)
    lsec.top_margin = Cm(1.3)
    lsec.bottom_margin = Cm(1.2)
    lsec.left_margin = Cm(1.2)
    lsec.right_margin = Cm(1.2)
    lsec.header_distance = Cm(0.6)
    lsec.footer_distance = Cm(0.6)
    lsec.different_first_page_header_footer = False
    cp = add_figure(doc, image_path, fig_caption, width_cm=width_cm, max_height_cm=max_height_cm)
    if restore_portrait:
        psec = doc.add_section(WD_SECTION.NEW_PAGE)
        psec.orientation = WD_ORIENT.PORTRAIT
        psec.page_width = Cm(21.0)
        psec.page_height = Cm(29.7)
        psec.top_margin = Cm(2.05)
        psec.bottom_margin = Cm(2.05)
        psec.left_margin = Cm(2.2)
        psec.right_margin = Cm(2.2)
        psec.header_distance = Cm(1.1)
        psec.footer_distance = Cm(1.1)
        psec.different_first_page_header_footer = False
    return cp


def setup_header_footer(doc: Document, header_text: str):
    for idx, sec in enumerate(doc.sections):
        sec.header.is_linked_to_previous = False
        sec.footer.is_linked_to_previous = False
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        hp.paragraph_format.space_after = Pt(0)
        for r in list(hp.runs):
            r._r.getparent().remove(r._r)
        run = hp.add_run(header_text)
        set_run_font(run, size=9.0, color="404040")
        _para_bottom_border(hp, color="808080", sz=6)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fp.paragraph_format.space_before = Pt(0)
        for r in list(fp.runs):
            r._r.getparent().remove(r._r)
        r = fp.add_run("- 第 ")
        set_run_font(r, size=9.0, color="404040")
        _add_page_field(fp, placeholder="1", size=9.0)
        r = fp.add_run(" 页 -")
        set_run_font(r, size=9.0, color="404040")
        if idx == 0 and sec.different_first_page_header_footer:
            sec.first_page_header.paragraphs[0].text = ""
            sec.first_page_footer.paragraphs[0].text = ""
        else:
            sec.different_first_page_header_footer = False


def get_doc_meta(spec: Optional[Dict] = None) -> Dict[str, str]:
    """Return ship/class/cover metadata with priority: env SHIP_STUDIO_* > spec > defaults."""
    if spec is None:
        spec_env = os.environ.get("SHIP_STUDIO_SPEC")
        if spec_env and Path(spec_env).exists():
            try:
                spec = json.loads(Path(spec_env).read_text(encoding="utf-8"))
            except Exception:
                spec = {}
        else:
            d1_path = OUT / "design1_results.json"
            if d1_path.exists():
                try:
                    _d1 = json.loads(d1_path.read_text(encoding="utf-8"))
                    spec = {"project": {"ship_name": _d1.get("meta", {}).get("ship", ""),
                                        "class_name": _d1.get("meta", {}).get("class_name", "")}}
                except Exception:
                    spec = {}
            else:
                spec = {}
    proj = (spec or {}).get("project", {}) if isinstance(spec, dict) else {}
    ship_name = os.environ.get("SHIP_STUDIO_SHIP_NAME") or str(proj.get("ship_name") or "宁东湖 282")
    class_name = os.environ.get("SHIP_STUDIO_CLASS_NAME") or str(proj.get("class_name") or "船海 1 班")
    author = os.environ.get("SHIP_STUDIO_AUTHOR") or ""
    student_id = os.environ.get("SHIP_STUDIO_STUDENT_ID") or ""
    advisor = os.environ.get("SHIP_STUDIO_ADVISOR") or ""
    date_text = os.environ.get("SHIP_STUDIO_DATE") or "2026 年 12 月"
    _ga_ref = str((proj.get("drawing_no_ref") or {}).get("ga_lines") or "母型资料")
    _draw_ref = "4194G" if "4194G" in _ga_ref else _ga_ref
    _raw_lc = os.environ.get("SHIP_STUDIO_LOAD_CASE") or str(proj.get("load_case") or "满载出港工况")
    _lc_short = re.sub(r"[（(][^）)]*[）)]", "", _raw_lc).strip() or "满载出港工况"
    _lc_tag = _lc_short.replace("工况", "").strip() or "满载出港"
    return {
        "ship_name": ship_name,
        "ship_tag": ship_name.replace(" ", ""),
        "class_name": class_name,
        "author": author,
        "student_id": student_id,
        "advisor": advisor,
        "date_text": date_text,
        "nav_zone": str(proj.get("navigation_zone") or "A级航区"),
        "load_case": _raw_lc,
        "load_case_short": _lc_short,
        "load_case_tag": _lc_tag,
        "drawing_ref": _draw_ref,
    }


def add_cover(doc: Document, course: str, title: str, subtitle: str, meta_rows: Sequence[Tuple[str, str]],
              date_text: Optional[str] = None):
    _dm = get_doc_meta()
    if date_text is None:
        date_text = _dm["date_text"]

    def cp(text, size, bold=True, cn=FONT_HEI, before=0, after=8, color="000000"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold, cn=cn, color=color)
        return p

    cp("", 12, False, before=42, after=0)
    cp(course, 16.0, True, FONT_HEI, before=10, after=26)
    cp("船舶结构设计课程设计计算书", 13.0, False, FONT_HEI, before=0, after=20, color="333333")
    cp(title, 22.0, True, FONT_HEI, before=8, after=12)
    cp(subtitle, 12.5, False, FONT_CN, before=0, after=42, color="333333")

    full_rows: List[Tuple[str, str]] = [
        ("姓    名", _dm["author"]),
        ("学    号", _dm["student_id"]),
    ]
    has_teacher = any("教师" in k for k, _ in meta_rows)
    for k, v in meta_rows:
        full_rows.append((k, v))
        if "班" in k and not has_teacher:
            full_rows.append(("指导教师", _dm["advisor"]))
    full_rows.append(("编制日期", date_text))

    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = [4.0, 11.4]
    for label, value in full_rows:
        row = table.add_row()
        _set_row_cant_split(row)
        _cell_text(row.cells[0], f"{label}：", size=11.5, bold=False, align="right", cn=FONT_HEI)
        _cell_text(row.cells[1], value if value else " ", size=11.5, bold=False, align="left", cn=FONT_CN)
        _cell_bottom_border(row.cells[1], color="333333", sz=6)
        _cell_margins(row.cells[0], 68, 52, 60, 80)
        _cell_margins(row.cells[1], 68, 52, 80, 60)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for cell in table.columns[i].cells:
            cell.width = Cm(w)
    _tbl_no_borders(table)
    doc.add_page_break()


# ---------------------------------------------------------------------------
# 表格边框/三线表工具
# ---------------------------------------------------------------------------
def _tbl_borders(table, color: str = BORDER_COLOR, sz: int = 4):
    """标准工科三线表：顶底 1.5 pt 黑线、无竖线、内部极细浅灰横线。"""
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    spec = {
        "top": ("single", 12, "000000"),
        "bottom": ("single", 12, "000000"),
        "left": ("nil", 0, "auto"),
        "right": ("nil", 0, "auto"),
        "insideV": ("nil", 0, "auto"),
        "insideH": ("single", 2, color),
    }
    for edge, (val, width, col) in spec.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        if val != "nil":
            el.set(qn("w:sz"), str(width))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), col)
        borders.append(el)
    tblPr.append(borders)


def _tbl_no_borders(table):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblPr.append(borders)


def _cell_margins(cell, top=40, bottom=40, left=60, right=60):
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


def _cell_bottom_border(cell, color: str = "000000", sz: int = 6):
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
               align: str = "left", color: Optional[str] = None, cn: str = FONT_CN,
               rich: bool = True):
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
    pf.line_spacing = 1.05
    raw = str(text) if text == " " else cell_text(text)
    if rich and raw != " ":
        add_rich_runs(p, raw, size=size, bold=bold, color=color, cn=cn)
    else:
        run = p.add_run(raw)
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
    tblGrid = table._tbl.find(qn("w:tblGrid"))
    if tblGrid is not None:
        for gc in list(tblGrid):
            tblGrid.remove(gc)
        for w in widths:
            gc = OxmlElement("w:gridCol")
            gc.set(qn("w:w"), str(int(w / 2.54 * 1440)))
            tblGrid.append(gc)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for cell in table.columns[i].cells:
            cell.width = Cm(w)
            tcPr = cell._tc.get_or_add_tcPr()
            for old in tcPr.findall(qn("w:tcW")):
                tcPr.remove(old)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(int(w / 2.54 * 1440)))
            tcW.set(qn("w:type"), "dxa")
            tcPr.append(tcW)


# ---------------------------------------------------------------------------
# 无框点线制表位目录（标准高校课程设计样式，两遍导出回写页码）
# ---------------------------------------------------------------------------
def add_toc(doc: Document, entries: Sequence[Dict], title: str = "目    录"):
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.first_line_indent = Cm(0)
    p_title.paragraph_format.space_before = Pt(6)
    p_title.paragraph_format.space_after = Pt(14)
    rt = p_title.add_run(title)
    set_run_font(rt, size=15.0, bold=True, cn=FONT_HEI)

    for ent in entries:
        lvl = int(ent.get("level", 1))
        title_txt = str(ent["title"])
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0 if lvl == 1 else 0.74)
        pf.space_before = Pt(5 if lvl == 1 else 1)
        pf.space_after = Pt(2 if lvl == 1 else 1)
        pf.line_spacing = 1.25
        # 右对齐点线制表位
        pPr = p._p.get_or_add_pPr()
        tabs = OxmlElement("w:tabs")
        tab = OxmlElement("w:tab")
        tab.set(qn("w:val"), "right")
        tab.set(qn("w:leader"), "dot")
        tab.set(qn("w:pos"), str(TOC_TAB_POS_TWIPS))
        tabs.append(tab)
        pPr.append(tabs)

        r_title = p.add_run(title_txt)
        set_run_font(r_title, size=10.5, bold=(lvl == 1), cn=FONT_HEI if lvl == 1 else FONT_CN)
        r_tab = p.add_run()
        set_run_font(r_tab, size=10.5, bold=False, cn=FONT_CN)
        r_tab._r.append(OxmlElement("w:tab"))
        r_pg = p.add_run("··")
        set_run_font(r_pg, size=10.0, bold=False, cn=FONT_EN)
    return p_title


# ---------------------------------------------------------------------------
# 原生 Word OMML 公式构建器（Cambria Math 真分式/根号/上下标/积分/求和）
# ---------------------------------------------------------------------------
def _has_cjk(s: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in s)


def m_r(text: str, italic: Optional[bool] = None, sz_half_pt: int = 21) -> str:
    t = str(text)
    if italic is None:
        italic = (len(t) == 1 and t.isascii() and t.isalpha())
    sty = '<m:sty m:val="i"/>' if italic else '<m:nor/><m:sty m:val="p"/>'
    ea = FONT_CN if _has_cjk(t) else FONT_MATH
    return (
        f'<m:r>'
        f'<m:rPr>{sty}</m:rPr>'
        f'<w:rPr><w:rFonts w:ascii="{FONT_MATH}" w:hAnsi="{FONT_MATH}" w:eastAsia="{ea}"/>'
        f'<w:sz w:val="{sz_half_pt}"/><w:szCs w:val="{sz_half_pt}"/></w:rPr>'
        f'<m:t xml:space="preserve">{xml_escape(t)}</m:t>'
        f'</m:r>'
    )


def m_frac(num_xml: str, den_xml: str) -> str:
    return f'<m:f><m:num>{num_xml}</m:num><m:den>{den_xml}</m:den></m:f>'


def m_sub(base_xml: str, sub_xml: str) -> str:
    return f'<m:sSub><m:e>{base_xml}</m:e><m:sub>{sub_xml}</m:sub></m:sSub>'


def m_sup(base_xml: str, sup_xml: str) -> str:
    return f'<m:sSup><m:e>{base_xml}</m:e><m:sup>{sup_xml}</m:sup></m:sSup>'


def m_subsup(base_xml: str, sub_xml: str, sup_xml: str) -> str:
    return f'<m:sSubSup><m:e>{base_xml}</m:e><m:sub>{sub_xml}</m:sub><m:sup>{sup_xml}</m:sup></m:sSubSup>'


def m_rad(inner_xml: str) -> str:
    return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{inner_xml}</m:e></m:rad>'


def m_nary(op_char: str, expr_xml: str, sub_xml: Optional[str] = None, sup_xml: Optional[str] = None) -> str:
    sub_hide = "0" if sub_xml is not None else "1"
    sup_hide = "0" if sup_xml is not None else "1"
    sub_el = f"<m:sub>{sub_xml}</m:sub>" if sub_xml is not None else "<m:sub/>"
    sup_el = f"<m:sup>{sup_xml}</m:sup>" if sup_xml is not None else "<m:sup/>"
    return (
        f'<m:nary><m:naryPr>'
        f'<m:chr m:val="{xml_escape(op_char)}"/>'
        f'<m:limLoc m:val="subSup"/>'
        f'<m:subHide m:val="{sub_hide}"/><m:supHide m:val="{sup_hide}"/>'
        f'</m:naryPr>{sub_el}{sup_el}<m:e>{expr_xml}</m:e></m:nary>'
    )


def m_delim(inner_xml: str, beg: str = "(", end: str = ")") -> str:
    return (
        f'<m:d><m:dPr><m:begChr m:val="{xml_escape(beg)}"/><m:endChr m:val="{xml_escape(end)}"/></m:dPr>'
        f'<m:e>{inner_xml}</m:e></m:d>'
    )


def add_equation(doc: Document, omml_inner_xml: str, eq_no: Optional[str] = None,
                 space_before: float = 2.0, space_after: float = 2.0,
                 text_width_cm: float = 16.6):
    """插入居中原生 Word OMML 公式，可选右侧 (X-Y) 编号（无框 3 列表格布局）。"""
    side_w = 1.5
    mid_w = max(8.0, text_width_cm - 2 * side_w)
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _tbl_no_borders(table)
    row = table.rows[0]
    _set_row_cant_split(row)
    for idx, c in enumerate(row.cells):
        _cell_margins(c, int(space_before * 15), int(space_after * 15), 20, 20)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p_mid = row.cells[1].paragraphs[0]
    p_mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_mid.paragraph_format.first_line_indent = Cm(0)
    p_mid.paragraph_format.space_before = Pt(0)
    p_mid.paragraph_format.space_after = Pt(0)
    p_mid.paragraph_format.line_spacing = 1.05
    omath = parse_xml(f'<m:oMath {nsdecls("m", "w")}>{omml_inner_xml}</m:oMath>')
    p_mid._p.append(omath)

    if eq_no:
        p_no = row.cells[2].paragraphs[0]
        p_no.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_no.paragraph_format.first_line_indent = Cm(0)
        p_no.paragraph_format.space_before = Pt(0)
        p_no.paragraph_format.space_after = Pt(0)
        rn = p_no.add_run(f"({eq_no})")
        set_run_font(rn, size=10.0, en=FONT_EN)

    _fixed_table(table, [side_w, mid_w, side_w])
    return table


# ---------------------------------------------------------------------------
# 正文/公式/表格/插图
# ---------------------------------------------------------------------------
def heading(doc: Document, text: str, level: int = 1, page_break_before: Optional[bool] = None):
    p = doc.add_paragraph(style=f"Heading {level}")
    if page_break_before is not None:
        p.paragraph_format.page_break_before = page_break_before
    r = p.add_run(text)
    set_run_font(r, size={1: 15.0, 2: 12.5, 3: 11.0}[level], bold=True,
                 cn=FONT_HEI, color="000000")
    return p


def para(doc: Document, text: str, indent: bool = True, size: float = 10.5,
         bold: bool = False, align: str = "justify", space_after: float = 3.0,
         line_spacing: float = 1.3):
    p = doc.add_paragraph()
    p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "left": WD_ALIGN_PARAGRAPH.LEFT,
                   "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0.74 if indent else 0)
    pf.line_spacing = line_spacing
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    add_rich_runs(p, str(text), size=size, bold=bold)
    return p


def bullet(doc: Document, text: str, size: float = 10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(0.74)
    pf.first_line_indent = Cm(-0.4)
    pf.line_spacing = 1.3
    pf.space_after = Pt(2.0)
    add_rich_runs(p, "• " + str(text), size=size)
    return p


def formula(doc: Document, text: str, size: float = 10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(2)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.15
    add_rich_runs(p, str(text), size=size, en=FONT_MATH)
    return p


def caption(doc: Document, text: str, before: float = 4.0, after: float = 4.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.05
    r = p.add_run(text)
    set_run_font(r, size=9.5, bold=False, cn=FONT_CN)
    return p


def add_table(doc: Document, headers: Sequence[str], rows: Sequence[Sequence[object]],
              widths: Sequence[float], title: Optional[str] = None,
              font_size: float = 8.5, header_size: Optional[float] = None,
              aligns: Optional[Sequence[str]] = None, row_height_pt: Optional[float] = None,
              cell_pad: int = 35):
    if title:
        cp = caption(doc, title, before=4.0, after=2.5)
        cp.paragraph_format.keep_with_next = True
        for r in cp.runs:
            r.font.bold = True
    header_size = header_size or font_size
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _tbl_borders(table, color=BORDER_COLOR, sz=2)
    hdr = table.rows[0]
    _set_row_cant_split(hdr)
    _set_repeat_header(hdr)
    hdr_pad = min(45, cell_pad + 8)
    for j, h in enumerate(headers):
        _shade_cell(hdr.cells[j], HEADER_FILL)
        _cell_bottom_border(hdr.cells[j], color="000000", sz=6)
        _cell_text(hdr.cells[j], h, size=header_size, bold=True, align="center",
                   color="000000", cn=FONT_HEI, rich=False)
        _cell_margins(hdr.cells[j], hdr_pad, hdr_pad, 48, 48)
    if row_height_pt:
        hdr.height = Pt(row_height_pt)
    aligns = list(aligns or ["left"] * len(headers))
    for row_vals in rows:
        row = table.add_row()
        _set_row_cant_split(row)
        for j, val in enumerate(row_vals):
            _cell_text(row.cells[j], cell_text(val), size=font_size, bold=False,
                       align=aligns[j] if j < len(aligns) else "left")
            _cell_margins(row.cells[j], cell_pad, cell_pad, 48, 48)
        if row_height_pt:
            row.height = Pt(row_height_pt)
    _fixed_table(table, widths)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(0)
    sp.paragraph_format.line_spacing = 1.0
    sp_run = sp.add_run("")
    set_run_font(sp_run, size=2.5)
    return table


def add_figure(doc: Document, image_path: Optional[Path], fig_caption: str,
               width_cm: float = 14.0, max_height_cm: float = 18.0):
    if image_path is None or not Path(image_path).exists():
        cp = caption(doc, f"{fig_caption}（当前为离线无渲染图模式，附图略）", before=3.0, after=4.0)
        return cp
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
    _dm = get_doc_meta()
    cp = doc.core_properties
    cp.title = title
    cp.subject = subject
    cp.author = _dm["author"] or _dm["class_name"].replace(" ", "")
    cp.last_modified_by = cp.author
    cp.keywords = f"船舶结构设计;{_dm['ship_tag']};CCS 2026"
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
