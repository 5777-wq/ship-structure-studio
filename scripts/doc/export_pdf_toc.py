# -*- coding: utf-8 -*-
"""M4 三份计算书 Word COM 导出 + 两遍目录真实页码回写。

流程（每份文档）：
1) Word COM 打开含目录占位符的 DOCX，导出 Pass 1 临时 PDF；
2) PyMuPDF 在正文页中定位每条目录标题的真实页码；
3) 回写 DOCX 目录表页码单元格并保存；
4) Word COM 再次导出最终 PDF，复核最终 PDF 标题页码与目录页码 0 误差。
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import docx
import pymupdf
try:
    import win32com.client
except ImportError:
    win32com = None

import argparse
import os

_ap = argparse.ArgumentParser(description="M4 Word COM 导出与目录页码两遍回写")
_ap.add_argument("--out-dir", default=None)
_ap.add_argument("--no-word", action="store_true")
_CLI, _REST = _ap.parse_known_args()
if _CLI.out_dir:
    os.environ["SHIP_STUDIO_OUT"] = str(Path(_CLI.out_dir).resolve())
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(_CLI.out_dir).resolve() if _CLI.out_dir else (Path.cwd() / "studio_out")
TMP = OUT / "_work" / "m4_tmp"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_common import get_doc_meta  # noqa: E402

_DM = get_doc_meta()
_TAG = _DM["ship_tag"]

DOCS = [
    {
        "key": "design1",
        "docx": OUT / f"《船舶结构设计1》大作业计算书-{_TAG}.docx",
        "toc": OUT / f"《船舶结构设计1》大作业计算书-{_TAG}.toc.json",
        "pdf": OUT / f"《船舶结构设计1》大作业计算书-{_TAG}.pdf",
    },
    {
        "key": "structure",
        "docx": OUT / f"《结构规范计算书》-{_TAG}.docx",
        "toc": OUT / f"《结构规范计算书》-{_TAG}.toc.json",
        "pdf": OUT / f"《结构规范计算书》-{_TAG}.pdf",
    },
    {
        "key": "modulus",
        "docx": OUT / f"《总纵强度计算书》-{_TAG}.docx",
        "toc": OUT / f"《总纵强度计算书》-{_TAG}.toc.json",
        "pdf": OUT / f"《总纵强度计算书》-{_TAG}.pdf",
    },
]


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s).replace("\u00a0", " "))


def pdf_texts(pdf_path: Path):
    doc = pymupdf.open(str(pdf_path))
    return doc, [pg.get_text() for pg in doc]


def toc_page_indices(texts):
    idx = []
    for i, t in enumerate(texts[:5]):
        nt = norm(t)
        if "目录" in nt[:40]:
            idx.append(i)
    return idx


def heading_pages(pdf_path: Path, entries):
    doc, texts = pdf_texts(pdf_path)
    toc_idx = toc_page_indices(texts)
    body_start = (max(toc_idx) + 1) if toc_idx else 2
    pages = {}
    details = []
    norm_pages = [norm(t) for t in texts]
    for ent in entries:
        title = ent["title"]
        nt = norm(title)
        found = None
        for pi in range(body_start, len(texts)):
            if nt in norm_pages[pi]:
                found = pi + 1  # 1-based PDF page
                break
        if found is None:
            # 回退：去掉前导编号后匹配
            alt = re.sub(r"^[第\d\.\s]+", "", nt)
            for pi in range(body_start, len(texts)):
                if alt and alt in norm_pages[pi]:
                    found = pi + 1
                    break
        if found is None:
            raise RuntimeError(f"heading not found in PDF {pdf_path.name}: {title!r}")
        pages[title] = found
        details.append({"key": ent.get("key"), "title": title, "page": found})
    doc.close()
    return pages, details, body_start


def update_docx_toc(docx_path: Path, entries, pages):
    doc = docx.Document(str(docx_path))
    # 优先模式：无框点线制表位目录段落（位于“目 录”与首个 Heading 1 之间）
    in_toc = False
    toc_paras = []
    for p in doc.paragraphs:
        st_name = (p.style.name if p.style else "") or ""
        nt = norm(p.text)
        if not in_toc:
            if nt == "目录":
                in_toc = True
            continue
        if st_name.startswith("Heading 1"):
            break
        if "<w:tab/>" in p._p.xml or "\t" in p.text:
            toc_paras.append(p)
    if len(toc_paras) >= len(entries) and len(entries) > 0:
        for ent, p in zip(entries, toc_paras):
            if norm(ent["title"]) not in norm(p.text):
                raise RuntimeError(f"TOC paragraph mismatch: expected {ent['title']!r}, got {p.text!r}")
            page_s = str(pages[ent["title"]])
            if p.runs:
                p.runs[-1].text = page_s
            else:
                from docx.shared import Pt
                r = p.add_run(page_s)
                r.font.size = Pt(10)
        doc.save(str(docx_path))
        return

    # 兼容回退：旧版目录表格
    toc_tbl = None
    for tbl in doc.tables:
        if len(tbl.rows) >= 1 and len(tbl.columns) >= 2:
            c0 = norm(tbl.rows[0].cells[0].text)
            c1 = norm(tbl.rows[0].cells[1].text)
            if ("章节" in c0 or "标题" in c0) and "页码" in c1:
                toc_tbl = tbl
                break
    if toc_tbl is None:
        raise RuntimeError(f"TOC paragraphs/table not found in {docx_path}")
    if len(toc_tbl.rows) < len(entries) + 1:
        raise RuntimeError(f"TOC rows short: {len(toc_tbl.rows)} vs {len(entries)+1}")
    for i, ent in enumerate(entries, start=1):
        cell = toc_tbl.rows[i].cells[1]
        p = cell.paragraphs[0]
        page_s = str(pages[ent["title"]])
        if p.runs:
            p.runs[0].text = page_s
            for r in p.runs[1:]:
                r._r.getparent().remove(r._r)
        else:
            r = p.add_run(page_s)
            from docx.shared import Pt
            r.font.size = Pt(10)
    doc.save(str(docx_path))


def word_export(word, src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    d = word.Documents.Open(str(src.resolve()), ReadOnly=True, AddToRecentFiles=False, ConfirmConversions=False)
    try:
        d.Repaginate()
        d.ExportAsFixedFormat(str(dst.resolve()), 17)
    finally:
        try:
            d.Close(False)
        except Exception:
            pass
    doc_pdf = pymupdf.open(str(dst))
    try:
        return len(doc_pdf)
    finally:
        doc_pdf.close()


def process_doc(word, cfg):
    t0 = time.time()
    if not cfg["docx"].exists():
        raise FileNotFoundError(cfg["docx"])
    side = json.loads(cfg["toc"].read_text(encoding="utf-8"))
    entries = side["entries"]
    TMP.mkdir(parents=True, exist_ok=True)
    pass1 = TMP / f"{cfg['key']}_pass1.pdf"
    pages1 = word_export(word, cfg["docx"], pass1)
    mapping, details, body_start = heading_pages(pass1, entries)
    print(f"[{cfg['key']}] pass1 pdf_pages={pages1} body_start={body_start} headings={len(mapping)}")
    update_docx_toc(cfg["docx"], entries, mapping)
    final_pages = word_export(word, cfg["docx"], cfg["pdf"])
    mapping2, details2, body_start2 = heading_pages(cfg["pdf"], entries)
    changed = [t for t in mapping if mapping[t] != mapping2.get(t)]
    if changed:
        # 若回写后分页变化，按最终 PDF 再回写一次并重导（正常情况下不触发）
        print(f"[{cfg['key']}] pagination changed after TOC rewrite: {changed[:3]} -> rewrite")
        update_docx_toc(cfg["docx"], entries, mapping2)
        final_pages = word_export(word, cfg["docx"], cfg["pdf"])
        mapping2, details2, body_start2 = heading_pages(cfg["pdf"], entries)
        changed2 = [t for t in mapping2 if mapping[t] != mapping2.get(t)]
        if changed2:
            raise RuntimeError(f"page numbers unstable: {changed2[:3]}")
    # 更新 sidecar
    for ent in entries:
        ent["page"] = mapping2[ent["title"]]
    side["toc_pages"] = [i + 1 for i in toc_page_indices(pdf_texts(cfg["pdf"])[1])]
    side["body_start_page"] = body_start2
    side["pdf_pages"] = final_pages
    side["verified"] = True
    cfg["toc"].write_text(json.dumps(side, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{cfg['key']}] final pdf_pages={final_pages} toc_pages={side['toc_pages']} pages={[e['page'] for e in entries]} ({time.time()-t0:.1f}s)")


def main():
    if _CLI.no_word or win32com is None:
        print("[export_pdf_toc] --no-word (or win32com unavailable): skip Word COM export")
        return
    keys = set(_REST) if _REST else {c["key"] for c in DOCS}
    selected = [c for c in DOCS if c["key"] in keys]
    if not selected:
        raise SystemExit(f"no matching docs for {keys}")
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        for cfg in selected:
            process_doc(word, cfg)
    finally:
        try:
            word.Quit()
        except Exception:
            pass
    print("ALL DONE")


if __name__ == "__main__":
    main()
