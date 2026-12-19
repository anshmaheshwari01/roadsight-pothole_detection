"""Build the final IEEE conference paper directly inside a copy of IEEE_Template.docx
preserving ISO/IEC 29500 Strict OOXML namespaces, styles, margins, two-column sections,
embedded 300-dpi PNG figures, native OMML math equations, IEEE tables, and clean footer.
Also exports PDF via Microsoft Word COM and renders PNG page previews via Windows WinRT PDF.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
TEMPLATE = RES / "archive" / "source_backup_2026-12-17" / "IEEE_Template.docx"
OUT_DOCX = RES / "RoadSight_IEEE_Paper.docx"
OUT_PDF = RES / "RoadSight_IEEE_Paper.pdf"
PAGE_IMG_DIR = RES / "paper_pages"
FIG_DIR = RES / "figures"

W_NS = "http://purl.oclc.org/ooxml/wordprocessingml/main"
R_NS = "http://purl.oclc.org/ooxml/officeDocument/relationships"
WP_NS = "http://purl.oclc.org/ooxml/drawingml/wordprocessingDrawing"
A_NS = "http://purl.oclc.org/ooxml/drawingml/main"
PIC_NS = "http://purl.oclc.org/ooxml/drawingml/picture"
M_NS = "http://purl.oclc.org/ooxml/officeDocument/math"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

# Column widths in twips (1 pt = 20 twips, 1 in = 1440 twips)
# Page 612pt, 2-col body margins 45.35pt L/R -> usable width 521.3pt = 7.24in = 10426 dxa
# Each column = (521.3 - 18) / 2 = 251.65pt = 3.495in = 5033 dxa
COL_IN = 3.49
FULL_IN = 7.22
COL_DXA = 5020
FULL_DXA = 10400


def wtag(name):
    return f"{{{W_NS}}}{name}"


def mtag(name):
    return f"{{{M_NS}}}{name}"


def wptag(name):
    return f"{{{WP_NS}}}{name}"


def atag(name):
    return f"{{{A_NS}}}{name}"


def pictag(name):
    return f"{{{PIC_NS}}}{name}"


def rtag(name):
    return f"{{{R_NS}}}{name}"


def add_run(p, text, bold=False, italic=False, sz_half_pt=None, sup=False, sub=False, font=None):
    r = ET.SubElement(p, wtag("r"))
    if bold or italic or sz_half_pt or sup or sub or font:
        rPr = ET.SubElement(r, wtag("rPr"))
        if font:
            rf = ET.SubElement(rPr, wtag("rFonts"))
            rf.attrib[wtag("ascii")] = font
            rf.attrib[wtag("hAnsi")] = font
            rf.attrib[wtag("cs")] = font
        if bold:
            ET.SubElement(rPr, wtag("b"))
            ET.SubElement(rPr, wtag("bCs"))
        if italic:
            ET.SubElement(rPr, wtag("i"))
            ET.SubElement(rPr, wtag("iCs"))
        if sz_half_pt is not None:
            s1 = ET.SubElement(rPr, wtag("sz"))
            s1.attrib[wtag("val")] = str(sz_half_pt)
            s2 = ET.SubElement(rPr, wtag("szCs"))
            s2.attrib[wtag("val")] = str(sz_half_pt)
        if sup:
            va = ET.SubElement(rPr, wtag("vertAlign"))
            va.attrib[wtag("val")] = "superscript"
        elif sub:
            va = ET.SubElement(rPr, wtag("vertAlign"))
            va.attrib[wtag("val")] = "subscript"
    parts = text.split("\n")
    for idx_p, seg in enumerate(parts):
        if seg:
            t = ET.SubElement(r, wtag("t"))
            t.attrib[XML_SPACE] = "preserve"
            t.text = seg
        if idx_p < len(parts) - 1:
            ET.SubElement(r, wtag("br"))
    return r


def add_rich_runs(p, text):
    """Support inline tokens: <i>...</i>, <sub>...</sub>, <sup>...</sup> (including <i> inside sub/sup)."""
    tokens = re.split(r"(<sub>.*?</sub>|<sup>.*?</sup>|<i>.*?</i>)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("<sub>") and tok.endswith("</sub>"):
            inner = tok[5:-6]
            is_it = inner.startswith("<i>") and inner.endswith("</i>")
            add_run(p, inner[3:-4] if is_it else inner, italic=is_it, sub=True)
        elif tok.startswith("<sup>") and tok.endswith("</sup>"):
            inner = tok[5:-6]
            is_it = inner.startswith("<i>") and inner.endswith("</i>")
            add_run(p, inner[3:-4] if is_it else inner, italic=is_it, sup=True)
        elif tok.startswith("<i>") and tok.endswith("</i>"):
            add_run(p, tok[3:-4], italic=True)
        else:
            add_run(p, tok)


def make_p(style=None, jc=None, space_before=None, space_after=None, first_line=None, suppress_num=False, keep_next=False, keep_lines=False):
    p = ET.Element(wtag("p"))
    pPr = ET.SubElement(p, wtag("pPr"))
    if style:
        ps = ET.SubElement(pPr, wtag("pStyle"))
        ps.attrib[wtag("val")] = style
    if keep_next:
        ET.SubElement(pPr, wtag("keepNext"))
    if keep_lines:
        ET.SubElement(pPr, wtag("keepLines"))
    if suppress_num:
        np_el = ET.SubElement(pPr, wtag("numPr"))
        nid = ET.SubElement(np_el, wtag("numId"))
        nid.attrib[wtag("val")] = "0"
    if space_before is not None or space_after is not None:
        sp = ET.SubElement(pPr, wtag("spacing"))
        if space_before is not None:
            sp.attrib[wtag("before")] = f"{space_before}"
        if space_after is not None:
            sp.attrib[wtag("after")] = f"{space_after}"
    if first_line is not None:
        ind = ET.SubElement(pPr, wtag("ind"))
        ind.attrib[wtag("firstLine")] = f"{first_line}"
    if jc:
        j = ET.SubElement(pPr, wtag("jc"))
        j.attrib[wtag("val")] = jc
    return p


def add_sect_break(parent_p, cols_num=2, cols_space="18pt", mar_lr="45.35pt", is_first=False, footer_rid=None):
    pPr = parent_p.find(wtag("pPr"))
    if pPr is None:
        pPr = ET.SubElement(parent_p, wtag("pPr"))
    sp = ET.SubElement(pPr, wtag("sectPr"))
    if footer_rid:
        fr = ET.SubElement(sp, wtag("footerReference"))
        fr.attrib[wtag("type")] = "first"
        fr.attrib[rtag("id")] = footer_rid
    if not is_first:
        tp = ET.SubElement(sp, wtag("type"))
        tp.attrib[wtag("val")] = "continuous"
    pg = ET.SubElement(sp, wtag("pgSz"))
    pg.attrib[wtag("w")] = "612pt"
    pg.attrib[wtag("h")] = "792pt"
    pg.attrib[wtag("code")] = "1"
    mar = ET.SubElement(sp, wtag("pgMar"))
    mar.attrib[wtag("top")] = "54pt"
    mar.attrib[wtag("right")] = mar_lr
    mar.attrib[wtag("bottom")] = "72pt"
    mar.attrib[wtag("left")] = mar_lr
    mar.attrib[wtag("header")] = "36pt"
    mar.attrib[wtag("footer")] = "36pt"
    mar.attrib[wtag("gutter")] = "0pt"
    cols = ET.SubElement(sp, wtag("cols"))
    if cols_num > 1:
        cols.attrib[wtag("num")] = str(cols_num)
    cols.attrib[wtag("space")] = cols_space
    if is_first:
        ET.SubElement(sp, wtag("titlePg"))
    dg = ET.SubElement(sp, wtag("docGrid"))
    dg.attrib[wtag("linePitch")] = "360"


def make_styled_para(style, text, bold_prefix=None, italic_prefix=None, keep_next=False, keep_lines=False):
    p = make_p(style=style, keep_next=keep_next, keep_lines=keep_lines)
    if italic_prefix:
        add_run(p, italic_prefix, italic=True)
    if bold_prefix:
        add_run(p, bold_prefix, bold=True)
    add_rich_runs(p, text)
    return p


def add_inline_image(img_path: Path, target_width_in: float, rel_id: str, doc_pr_id: int, max_height_in: float = None):
    with Image.open(img_path) as im:
        w_px, h_px = im.size
    aspect = h_px / w_px
    w_in = target_width_in
    h_in = w_in * aspect
    if max_height_in and h_in > max_height_in:
        h_in = max_height_in
        w_in = h_in / aspect
    cx = int(round(w_in * 914400))
    cy = int(round(h_in * 914400))

    p = make_p(style="Normal", jc="center", space_before="4pt", space_after="2pt", first_line="0pt", keep_next=True)
    r = ET.SubElement(p, wtag("r"))
    drw = ET.SubElement(r, wtag("drawing"))
    inl = ET.SubElement(drw, wptag("inline"))
    inl.attrib["distT"] = "0"
    inl.attrib["distB"] = "0"
    inl.attrib["distL"] = "0"
    inl.attrib["distR"] = "0"
    ext = ET.SubElement(inl, wptag("extent"))
    ext.attrib["cx"] = str(cx)
    ext.attrib["cy"] = str(cy)
    ef = ET.SubElement(inl, wptag("effectExtent"))
    for k in ("l", "t", "r", "b"):
        ef.attrib[k] = "0"
    dp = ET.SubElement(inl, wptag("docPr"))
    dp.attrib["id"] = str(doc_pr_id)
    dp.attrib["name"] = img_path.stem
    cnv = ET.SubElement(inl, wptag("cNvGraphicFramePr"))
    gfl = ET.SubElement(cnv, atag("graphicFrameLocks"))
    gfl.attrib["noChangeAspect"] = "1"

    gr = ET.SubElement(inl, atag("graphic"))
    gd = ET.SubElement(gr, atag("graphicData"))
    gd.attrib["uri"] = PIC_NS
    pic = ET.SubElement(gd, pictag("pic"))
    nv = ET.SubElement(pic, pictag("nvPicPr"))
    cpr = ET.SubElement(nv, pictag("cNvPr"))
    cpr.attrib["id"] = str(doc_pr_id)
    cpr.attrib["name"] = img_path.name
    ET.SubElement(nv, pictag("cNvPicPr"))

    bf = ET.SubElement(pic, pictag("blipFill"))
    bl = ET.SubElement(bf, atag("blip"))
    bl.attrib[rtag("embed")] = rel_id
    st = ET.SubElement(bf, atag("stretch"))
    ET.SubElement(st, atag("fillRect"))

    sp = ET.SubElement(pic, pictag("spPr"))
    xf = ET.SubElement(sp, atag("xfrm"))
    off = ET.SubElement(xf, atag("off"))
    off.attrib["x"] = "0"
    off.attrib["y"] = "0"
    ext2 = ET.SubElement(xf, atag("ext"))
    ext2.attrib["cx"] = str(cx)
    ext2.attrib["cy"] = str(cy)
    prst = ET.SubElement(sp, atag("prstGeom"))
    prst.attrib["prst"] = "rect"
    ET.SubElement(prst, atag("avLst"))
    return p


def make_figure_caption(fig_num: int, caption_text: str):
    # Suppress auto numId=2 so Fig. numbers follow exact paper assignment (Fig. 1..5) cleanly
    p = make_p(style="figurecaption", suppress_num=True)
    add_run(p, f"Fig. {fig_num}. ")
    add_run(p, caption_text)
    return p


def make_omml_r(txt, italic=False):
    mr = ET.Element(mtag("r"))
    if not italic:
        mrPr = ET.SubElement(mr, mtag("rPr"))
        sty = ET.SubElement(mrPr, mtag("sty"))
        sty.attrib[mtag("val")] = "p"
    wrPr = ET.SubElement(mr, wtag("rPr"))
    rf = ET.SubElement(wrPr, wtag("rFonts"))
    rf.attrib[wtag("ascii")] = "Cambria Math"
    rf.attrib[wtag("hAnsi")] = "Cambria Math"
    mt = ET.SubElement(mr, mtag("t"))
    mt.attrib[XML_SPACE] = "preserve"
    mt.text = txt
    return mr


def make_omml_sub(base_txt, sub_txt, base_italic=True):
    s = ET.Element(mtag("sSub"))
    e = ET.SubElement(s, mtag("e"))
    e.append(make_omml_r(base_txt, italic=base_italic))
    sub = ET.SubElement(s, mtag("sub"))
    sub.append(make_omml_r(sub_txt, italic=False))
    return s


def make_omml_frac(num_els, den_els):
    f = ET.Element(mtag("f"))
    num = ET.SubElement(f, mtag("num"))
    for el in num_els:
        num.append(el)
    den = ET.SubElement(f, mtag("den"))
    for el in den_els:
        den.append(el)
    return f


def make_equation_1_para():
    # d_norm(b_i, c_j) = ||p(b_i) - p(c_j)||_2 / (0.5 * (l(b_i) + l(c_j)))   (1)
    p = make_p(style="equation", space_before="6pt", space_after="6pt")
    r_tab1 = ET.SubElement(p, wtag("r"))
    ET.SubElement(r_tab1, wtag("tab"))

    om = ET.SubElement(p, mtag("oMath"))
    om.append(make_omml_sub("d", "norm", base_italic=True))
    om.append(make_omml_r("("))
    om.append(make_omml_sub("b", "i"))
    om.append(make_omml_r(", "))
    om.append(make_omml_sub("c", "j"))
    om.append(make_omml_r(") = "))
    num = [
        make_omml_r("‖p("),
        make_omml_sub("b", "i"),
        make_omml_r(") − p("),
        make_omml_sub("c", "j"),
        make_omml_r(")"),
        make_omml_sub("‖", "2", base_italic=False),
    ]
    den = [
        make_omml_r("0.5 (ℓ("),
        make_omml_sub("b", "i"),
        make_omml_r(") + ℓ("),
        make_omml_sub("c", "j"),
        make_omml_r("))"),
    ]
    om.append(make_omml_frac(num, den))

    r_tab2 = ET.SubElement(p, wtag("r"))
    ET.SubElement(r_tab2, wtag("tab"))
    add_run(p, "(1)", font="Times New Roman")
    return p


def make_equation_2_para():
    # IoU(b_i, c_j) >= tau_iou or d_norm(b_i, c_j) <= tau_dist   (2)
    p = make_p(style="equation", space_before="6pt", space_after="6pt")
    r_tab1 = ET.SubElement(p, wtag("r"))
    ET.SubElement(r_tab1, wtag("tab"))

    om = ET.SubElement(p, mtag("oMath"))
    om.append(make_omml_r("IoU("))
    om.append(make_omml_sub("b", "i"))
    om.append(make_omml_r(", "))
    om.append(make_omml_sub("c", "j"))
    om.append(make_omml_r(") ≥ "))
    om.append(make_omml_sub("τ", "iou"))
    om.append(make_omml_r("  ∨  "))
    om.append(make_omml_sub("d", "norm", base_italic=True))
    om.append(make_omml_r("("))
    om.append(make_omml_sub("b", "i"))
    om.append(make_omml_r(", "))
    om.append(make_omml_sub("c", "j"))
    om.append(make_omml_r(") ≤ "))
    om.append(make_omml_sub("τ", "dist"))

    r_tab2 = ET.SubElement(p, wtag("r"))
    ET.SubElement(r_tab2, wtag("tab"))
    add_run(p, "(2)", font="Times New Roman")
    return p


def build_table(col_widths_dxa, headers, rows, align_cols=None, super_marks=None, keep_together=True):
    """Build IEEE styled table matching IEEE_Template.docx."""
    tbl = ET.Element(wtag("tbl"))
    tblPr = ET.SubElement(tbl, wtag("tblPr"))
    tblW = ET.SubElement(tblPr, wtag("tblW"))
    tblW.attrib[wtag("w")] = f"{sum(col_widths_dxa)}"
    tblW.attrib[wtag("type")] = "dxa"
    jc = ET.SubElement(tblPr, wtag("jc"))
    jc.attrib[wtag("val")] = "center"

    # Clean IEEE academic horizontal rules + subtle light insideH / template single borders
    bdr = ET.SubElement(tblPr, wtag("tblBorders"))
    for side, sz in (("top", "6"), ("bottom", "6"), ("insideH", "2")):
        el = ET.SubElement(bdr, wtag(side))
        el.attrib[wtag("val")] = "single"
        el.attrib[wtag("sz")] = sz
        el.attrib[wtag("space")] = "0"
        el.attrib[wtag("color")] = "000000" if sz == "6" else "BFBFBF"
    for side in ("start", "end", "insideV"):
        el = ET.SubElement(bdr, wtag(side))
        el.attrib[wtag("val")] = "none"

    cm = ET.SubElement(tblPr, wtag("tblCellMar"))
    for k, v in (("top", "35"), ("bottom", "35"), ("start", "65"), ("end", "65")):
        m = ET.SubElement(cm, wtag(k))
        m.attrib[wtag("w")] = v
        m.attrib[wtag("type")] = "dxa"

    lay = ET.SubElement(tblPr, wtag("tblLayout"))
    lay.attrib[wtag("type")] = "fixed"

    grid = ET.SubElement(tbl, wtag("tblGrid"))
    for w in col_widths_dxa:
        gc = ET.SubElement(grid, wtag("gridCol"))
        gc.attrib[wtag("w")] = str(w)

    def make_row(cells, is_header=False, r_idx=-1):
        tr = ET.SubElement(tbl, wtag("tr"))
        trPr = ET.SubElement(tr, wtag("trPr"))
        ET.SubElement(trPr, wtag("cantSplit"))
        if is_header:
            ET.SubElement(trPr, wtag("tblHeader"))
        for c_i, val in enumerate(cells):
            tc = ET.SubElement(tr, wtag("tc"))
            tcPr = ET.SubElement(tc, wtag("tcPr"))
            tcW = ET.SubElement(tcPr, wtag("tcW"))
            tcW.attrib[wtag("w")] = str(col_widths_dxa[c_i])
            tcW.attrib[wtag("type")] = "dxa"
            if is_header:
                tcb = ET.SubElement(tcPr, wtag("tcBorders"))
                bt = ET.SubElement(tcb, wtag("bottom"))
                bt.attrib[wtag("val")] = "single"
                bt.attrib[wtag("sz")] = "4"
                bt.attrib[wtag("space")] = "0"
                bt.attrib[wtag("color")] = "000000"
            va = ET.SubElement(tcPr, wtag("vAlign"))
            va.attrib[wtag("val")] = "center"
            col_jc = "center" if is_header else (align_cols[c_i] if align_cols else "left")
            p = make_p(
                style="tablecolhead" if is_header else "tablecopy",
                jc=col_jc,
                space_before="0pt",
                space_after="0pt",
                first_line="0pt",
                keep_next=(keep_together and (is_header or r_idx < len(rows) - 1)),
            )
            sup_mark = super_marks.get((r_idx, c_i)) if super_marks else None
            if sup_mark and val.endswith(sup_mark):
                base_txt = val[: -len(sup_mark)]
                add_run(p, base_txt, bold=(r_idx == len(rows) - 1 and False))
                add_run(p, sup_mark, sup=True)
            else:
                add_run(p, val)
            tc.append(p)
        return tr

    make_row(headers, is_header=True)
    for r_i, row in enumerate(rows):
        make_row(row, is_header=False, r_idx=r_i)
    return tbl


def build_document_content(leak_seeded=None):
    # Load real Phase 3 baselines, Phase 2 counting check, and latency results directly from disk
    baselines = {r["model_key"]: r for r in csv.DictReader((RES / "baselines_summary.csv").open(encoding="utf-8"))}
    counting = json.loads((RES / "counting" / "counting_check_summary.json").read_text(encoding="utf-8"))
    lat_rows = {r["metric"]: r for r in csv.DictReader((RES / "latency_summary.csv").open(encoding="utf-8"))}

    b26 = baselines["yolo26n_coco"]
    b11 = baselines["yolo11n_coco"]
    b8 = baselines["yolov8n_coco"]
    b26r = baselines["yolo26n_runD_init"]
    brd = baselines["runD_deployed"]

    def fmt_ms(k, col_m, col_s, dec=4):
        return f"{float(k[col_m]):.{dec}f} ± {float(k[col_s]):.{dec}f}"

    # Extract Phase 3 seeded 2x2 leakage results (or fixed-width placeholder while GPU training runs)
    if leak_seeded and "summary_2x2" in leak_seeded:
        s2x2 = {(r["train_split"], r["test_split"]): r for r in leak_seeded["summary_2x2"]}
        ii = s2x2[("image_level", "image_level")]
        ig = s2x2[("image_level", "group_level")]
        gi = s2x2[("group_level", "image_level")]
        gg = s2x2[("group_level", "group_level")]
        ii_m50 = f"{ii['mAP50_mean']:.4f} ± {ii['mAP50_std']:.4f}"
        ii_m95 = f"{ii['mAP50_95_mean']:.4f} ± {ii['mAP50_95_std']:.4f}"
        ig_m50 = f"{ig['mAP50_mean']:.4f} ± {ig['mAP50_std']:.4f}"
        ig_m95 = f"{ig['mAP50_95_mean']:.4f} ± {ig['mAP50_95_std']:.4f}"
        gi_m50 = f"{gi['mAP50_mean']:.4f} ± {gi['mAP50_std']:.4f}"
        gi_m95 = f"{gi['mAP50_95_mean']:.4f} ± {gi['mAP50_95_std']:.4f}"
        gg_m50 = f"{gg['mAP50_mean']:.4f} ± {gg['mAP50_std']:.4f}"
        gg_m95 = f"{gg['mAP50_95_mean']:.4f} ± {gg['mAP50_95_std']:.4f}"
        abs_leak = f"mAP@0.50 {ii_m50} vs {gg_m50}"
    else:
        ii_m50 = ig_m50 = gi_m50 = gg_m50 = "0.XXXX ± 0.XXXX"
        ii_m95 = ig_m95 = gi_m95 = gg_m95 = "0.XXXX ± 0.XXXX"
        abs_leak = "mAP@0.50 0.XXXX ± 0.XXXX vs 0.XXXX ± 0.XXXX"

    p3_3125 = counting["passes"]["3_125fps"]["trackers"]
    p3_25 = counting["passes"]["25fps"]["trackers"]

    elems = []

    # 1. TITLE SECTION (single column)
    elems.append(make_styled_para(
        "papertitle",
        "RoadSight: Pothole Detection and Counting with a Deduplicated Multi-Source Dataset and Low-Frame-Rate Tracking Using YOLO26n"
    ))
    p_sep1 = make_p(style="Author", space_before="0pt", space_after="0pt")
    add_sect_break(p_sep1, cols_num=1, cols_space="36pt", mar_lr="44.65pt", is_first=True, footer_rid="rId8")
    elems.append(p_sep1)

    # 2. 3-AUTHOR SECTION (3 columns continuous)
    p_auth = make_p(style="Author", space_before="4pt", space_after="6pt")
    authors = [
        ("Ansh Maheshwari", "[TODO: Dept., University]", "[TODO: City, Country]", "anshmaheshwari0112@gmail.com"),
        ("Agraj Pachauri", "[TODO: Dept., University]", "[TODO: City, Country]", "[TODO: email]"),
        ("Dr. Manish Verma", "[TODO: Dept., University]", "[TODO: City, Country]", "[TODO: email]"),
    ]
    for idx, (nm, dept, city, email) in enumerate(authors):
        add_run(p_auth, nm + "\n", sz_half_pt=20)
        add_run(p_auth, dept + "\n", italic=True, sz_half_pt=18)
        add_run(p_auth, city + "\n", italic=True, sz_half_pt=18)
        add_run(p_auth, email, italic=True, sz_half_pt=18)
        if idx < len(authors) - 1:
            r_col = ET.SubElement(p_auth, wtag("r"))
            ET.SubElement(r_col, wtag("br")).attrib[wtag("type")] = "column"
    add_sect_break(p_auth, cols_num=3, cols_space="10.80pt", mar_lr="44.65pt")
    elems.append(p_auth)

    # Helper to wrap wide table/figure blocks in 1-col continuous section cleanly
    def start_wide_block():
        p_end2c = make_p(style="Normal", space_before="0pt", space_after="0pt", first_line="0pt")
        add_sect_break(p_end2c, cols_num=2, cols_space="18pt", mar_lr="45.35pt")
        elems.append(p_end2c)

    def end_wide_block():
        p_end1c = make_p(style="Normal", space_before="0pt", space_after="0pt", first_line="0pt")
        add_sect_break(p_end1c, cols_num=1, cols_space="36pt", mar_lr="45.35pt")
        elems.append(p_end1c)

    # 3. ABSTRACT & KEYWORDS (in 2-col body section, ~170 words)
    p_abs = make_p(style="Abstract")
    add_run(p_abs, "Abstract", italic=True, bold=True)
    add_run(p_abs, f"—Combined public pothole datasets often contain near-duplicate reposts across train and test splits, and low-frame-rate browser feeds challenge trackers tuned for dense video rates. We present RoadSight, a baseline prototype combining a deduplicated multi-source dataset (clean2_web, 4,236 images built from seven public pothole collections and 1,250 RDD2022 empty-road frames via 64-bit dHash grouping) with a frame-to-frame matching module (StickyTracker). Across 3 seeded 40-epoch runs on clean2_test, COCO-pretrained YOLO26n attains {float(b26['mAP50_mean']):.4f} ± {float(b26['mAP50_std']):.4f} mAP@0.50, scoring above the deployed prototype checkpoint Run-D (0.6837 mAP@0.50). A 3-seed split experiment compares 77.17% near-copy overlap under random image splitting against 0.13% under group splitting ({abs_leak}) alongside cross-test checks. At 3.125 frames/s in our FastAPI-SQLite system, StickyTracker emits {p3_3125['sticky_tracker_s1_config']['unique_ids']} unique IDs across {p3_3125['sticky_tracker_s1_config']['detections_kept']}/164 boxes while default ByteTrack keeps {p3_3125['bytetrack_default']['detections_kept']}/164 ({p3_3125['bytetrack_default']['unique_ids']} IDs). Because no physical pothole count was annotated for the clip, these counts are descriptive rather than counting accuracy, and test evaluation uses web photographs rather than dedicated dashcam video.", bold=True)
    elems.append(p_abs)

    p_kw = make_p(style="Keywords")
    add_run(p_kw, "Keywords—", bold=True, italic=True)
    add_run(p_kw, "convolutional neural networks, data deduplication, multi-object tracking, object detection, pothole detection, road inspection", bold=True, italic=True)
    elems.append(p_kw)

    # 4. I. INTRODUCTION
    elems.append(make_styled_para("Heading1", "Introduction"))
    elems.append(make_styled_para(
        "BodyText",
        "Pavement potholes create hazards for road safety, accelerate tire and suspension wear, and raise municipal road maintenance expenses. Conventional manual condition surveys depend on trained inspectors covering roadways in person, making frequent network-wide monitoring slow and costly, while dedicated sensor-instrumented survey vans require substantial capital and upkeep [1], [2]. Camera-based inspection using dashboard or smartphone video offers a lightweight, repeatable alternative for logging surface distress during routine driving [1], [2]."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Deep-learning object detectors have made automated pavement localization practical [3], following single-stage real-time designs introduced by You Only Look Once (YOLO) [4]. While small or distant potholes are a recognized detection challenge in prior road-distress literature [3], aggregating public web collections also risks train-test leakage from near-duplicate reposts, and live cellular browser feeds operate at low frame rates (2–4 frames/s) where larger inter-frame box shifts challenge high-frame-rate trackers."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "This paper presents three modest, measurement-backed contributions within a working prototype: (1) a deduplicated multi-source dataset (clean2_web, 4,236 images) built from seven public pothole sets and 1,250 RDD2022 empty-road negatives using 64-bit difference hashing (dHash), alongside a controlled comparison of image-level versus group-level split leakage; (2) a standardized 3-seed evaluation on clean2_web comparing the deployed YOLO26n prototype checkpoint (Run-D) [5] with same-schedule COCO-initialized baselines (YOLO26n, YOLO11n, YOLOv8n) and an identically initialized replication; and (3) a transparent frame-to-frame matching rule (StickyTracker) embedded in a FastAPI-SQLite system with measured GPU and HTTP latency and a descriptive behavioural comparison against default ByteTrack at 3.125 frames/s."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Section II reviews five foundational works in distress datasets, detection, and tracking. Section III covers clean2_web construction, training settings, counting formulation, and software design. Section IV presents results, leakage quantification, tracking checks, and error analysis, followed by limitations and future work in Section V and conclusion in Section VI."
    ))

    # 5. II. LITERATURE REVIEW
    elems.append(make_styled_para("Heading1", "Literature Review"))
    elems.append(make_styled_para(
        "BodyText",
        "As summarized in Table I, Maeda et al. [6] demonstrated automated smartphone road inspection by releasing 9,053 road images containing 15,435 annotated damage instances across eight classes (with D40 grouping potholes, rutting, bumps, and separations) and fine-tuning Single Shot MultiBox Detector (SSD) backbones. Their SSD-MobileNet detector achieved 1.5 s per-frame inference on a Nexus 5X smartphone, though class D40 suffered low recall relative to cracks because D40 had few training examples and groups visually overlapping 2D damage patterns [6]. Because that work evaluated still municipal frames from Japan, cross-source deduplication and temporal pothole counting were not examined."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Arya et al. [7] scaled crowdsourced smartphone collection in RDD2022 to 47,420 road images across six countries for the Crowdsensing-based Road Damage Detection Challenge (CRDDC'22). In CRDDC'22, the winning ensemble (ShiYu_SeaView) achieved an F1-score of 0.769 on the multi-national challenge test set [7]. Challenge ground-truth test annotations remain non-public and class frequencies skew toward crack categories in certain countries, leaving cross-dataset duplicate removal and multi-frame tracking unaddressed."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Dib et al. [8] contributed an open UK pothole dataset in Data in Brief containing 713 images with 1,152 manually labeled boxes covering dry, muddy, and water-filled potholes alongside two dashcam videos. While offering clear visual variety across surface conditions, as a data article it reports no baseline YOLO mAP metrics, empty-road negative sampling rates, or deduplication checks [8]."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Bhavana et al. [9] introduced POT-YOLO, combining YOLOv8 with edge segmentation and a Contrast Stretching Adaptive Gaussian Star Filter (CAGF), evaluated on a 75-image test split from the Ouma and Hahn pothole dataset. The authors reported 99.10% accuracy, 97.60% precision, 93.52% recall, and 90.2% F1-score on that test subset [9]. Evaluation over 75 images does not report multi-seed variance, COCO mAP@0.50:0.95, cross-source duplicate filtering, or video tracking behavior."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Zhang et al. [10] proposed ByteTrack, linking Kalman motion prediction with Intersection-over-Union (IoU) assignment for both high- and low-confidence detections. On pedestrian tracking benchmarks, ByteTrack reported 80.3 MOTA and 77.3 IDF1 on MOT17 (at 30 FPS running speed on a V100 GPU) and 77.8 MOTA and 75.2 IDF1 on MOT20 [10]. Because its Kalman motion model and association thresholds assume continuous dense video frames, behavior under ~3 frames/s subsampled streams is not evaluated in [10]."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Across these five works, two empirical gaps remain in the literature: aggregated public pothole collections lack systematic near-duplicate filtering with seeded multi-backbone comparisons under uniform settings, and high-frame-rate multi-object trackers remain untested under low-frame-rate road video sampling."
    ))

    # Wide TABLE I
    start_wide_block()
    elems.append(make_styled_para("tablehead", "Summary of Reviewed Works in Road Distress Detection and Tracking", keep_next=True))
    elems.append(build_table(
        [1350, 3250, 2900, 2900],
        ["Reference", "Method and Data", "Reported Result", "Observed Gap"],
        [
            ["Maeda et al. [6]", "SSD-InceptionV2 & SSD-MobileNet on 9,053 smartphone images (15,435 instances, 8 classes)", "1.5 s/frame on Nexus 5X; low D40 recall (few samples, grouped 2D damage)", "Single-frame Japan set; no duplicate screening or video counting"],
            ["Arya et al. [7]", "RDD2022 crowdsourced benchmark (47,420 images across six countries, 4 damage classes)", "Winning ShiYu_SeaView ensemble reached 0.769 F1 on CRDDC'22 test set", "Hidden challenge test labels; crack-skewed; no video tracking"],
            ["Dib et al. [8]", "Open UK dataset: 713 images, 1,152 dry/muddy/water-filled boxes + 2 dashcam clips", "Multi-condition imagery and raw dashcam sequences released openly", "Data descriptor without detector mAP, negatives, or dedup audit"],
            ["Bhavana et al. [9]", "POT-YOLO (YOLOv8 + CAGF + edge segmentation) on 75 Ouma–Hahn test images", "99.10% Acc, 97.60% P, 93.52% R, 90.2% F1 on 75 test images", "Small 75-image test; no mAP@0.50:0.95, seeds, or tracking"],
            ["Zhang et al. [10]", "ByteTrack Kalman + IoU matching over high- and low-confidence boxes", "MOT17: 80.3 MOTA, 77.3 IDF1 (30 FPS V100); MOT20: 77.8 MOTA, 75.2 IDF1", "Continuous pedestrian video assumptions; ~3 fps feed untested"],
        ],
        align_cols=["left", "left", "left", "left"],
    ))
    end_wide_block()

    # 6. III. METHODOLOGY AND SETUP
    elems.append(make_styled_para("Heading1", "Methodology and Setup"))
    elems.append(make_styled_para("Heading2", "Dataset Construction"))
    elems.append(make_styled_para(
        "BodyText",
        "Prior multi-country road-damage benchmarks such as RDD2020 [11], [12] documented strong regional and class skew across smartphone collections. To build a dedicated single-class pothole benchmark (class 0: pothole) free of cross-split duplication, seven public datasets were audited and merged into clean2_web (Fig. 1, Table II): five Roboflow Universe sets (Pothole665 [13], Rf_bba [14], Rf_yeeun [15], Rf_kartik [16], Rf_anantawijaya [17]), Mendeley Kent [18], and Kaggle_potholes [19] totaled 7,873 images. Removing 42 Rf_yeeun files with invalid labels left 7,831 valid images with Kent labels already mapped to normalized YOLO boxes."
    ))
    elems.append(make_styled_para(
        "BodyText",
        "Because public YOLO repositories repost identical photographs, we computed 64-bit dHash descriptors (9 × 8 grayscale horizontal-gradient bits) for each image and its horizontal flip, linking pairs within Hamming distance ≤ 8 via union-find. This grouped 7,831 valid images into 2,988 visual clusters. Cross-set overlap was severe: 100.0% of Pothole665 (665/665) and Rf_bba (327/327), 97.9% of Rf_kartik (1,417/1,448), and 58.6% of Rf_anantawijaya (845/1,441) matched Kaggle_potholes, while internal duplication reached 86.7% in Rf_kartik and 76.3% in Kaggle_potholes. Excluding two groups matching an external 17-image check set (google_test) left 2,986 representative web images (one per group), split 80:10:10 by group (2,388 train, 299 val, 299 test). Adding 1,250 empty-road frames from RDD2022 [7], [20] (1,000 train, 150 val, 100 test) yielded 4,236 images in clean2_web: 3,388 train (2,161 positive, 1,227 empty, 6,898 boxes), 449 val (272 positive, 177 empty, 1,060 boxes), and 399 test-list images (263 positive, 136 empty, 898 GT boxes). Ultralytics ignores three Kent test images (Pothole-262.jpg, 268.jpg, 271.jpg; 7 boxes) with coordinates exceeding 1.0, leaving 396 evaluated images and 891 boxes on clean2_test. Split lists and preprocessing scripts allow exact subset reconstruction; users redistributing combined derivatives should note that upstream ODbL v1.0 (Pothole665) and CC BY-SA 4.0 mirror (RDD2022) sources may carry share-alike obligations."
    ))

    # Fig 1 inside single column!
    elems.append(add_inline_image(FIG_DIR / "fig1_dataset_pipeline.png", COL_IN, "rId20", 101))
    elems.append(make_figure_caption(1, "Pipeline constructing clean2_web (4,236 images) from seven public pothole sets and RDD2022 empty-road negatives via 64-bit dHash grouping."))

    # Wide TABLE II (all rows 1 single line; fits URLs, Platform, and License without wrapping!)
    start_wide_block()
    elems.append(make_styled_para("tablehead", "Public Dataset Sources, Licenses, and Kept Counts in clean2_web", keep_next=True))
    elems.append(build_table(
        [1360, 1280, 4120, 1140, 560, 1940],
        ["Source", "Platform", "Reference URL / DOI", "License", "Raw", "Kept (Tr / Val / Te)"],
        [
            ["Pothole665 [13]", "Roboflow / GH", "universe.roboflow.com/brad-dwyer/pothole-voxrl", "ODbL v1.0", "665", "652 (529 / 62 / 61)"],
            ["Rf_bba [14]", "Roboflow", "universe.roboflow.com/bba-capstone/pothole-yolov8-iogu4", "CC BY 4.0", "327", "277 (229 / 24 / 24)"],
            ["Rf_yeeun [15]", "Roboflow", "universe.roboflow.com/yeeun-kim-fyvoj/pothole-vhmow", "CC BY 4.0", "1,302", "786 (623 / 80 / 83)"],
            ["Rf_kartik [16]", "Roboflow", "universe.roboflow.com/kartik-zvust/pothole-detection-yolo-v8", "CC BY 4.0", "1,448", "199 (150 / 26 / 23)"],
            ["Rf_ananta. [17]", "Roboflow", "universe.roboflow.com/anantawijaya/potholedetectionyolov8-gxvtv", "CC BY 4.0", "1,441", "479 (373 / 53 / 53)"],
            ["Kent [18]", "Mendeley Data", "doi.org/10.17632/tp95cdvgm8.1", "CC BY 4.0", "713", "591 (483 / 54 / 54)"],
            ["Kaggle_poth. [19]", "Kaggle", "kaggle.com/datasets/anggadwisunarto/potholes-detection-yolov8", "CC0 1.0", "1,977", "2 (1 / 0 / 1)"],
            ["RDD2022 neg. [20]", "Figshare / GDJ", "doi.org/10.6084/m9.figshare.21431547 (empty)", "CC BY-SA 4.0a", "1,250", "1,250 (1,000 / 150 / 100)"],
            ["Total clean2_web", "Combined", "7 pothole sets + empty negatives", "Mixed (above)", "9,123", "4,236 (3,388 / 449 / 399)"],
        ],
        align_cols=["left", "left", "left", "left", "right", "right"],
        super_marks={(7, 3): "a"},
    ))
    p_fn2 = make_p(style="tablefootnote", suppress_num=True)
    add_run(p_fn2, "aOfficial Figshare release [20] carries CC BY 4.0; the standardized YOLO export mirror bundled locally specifies CC BY-SA 4.0.")
    elems.append(p_fn2)
    end_wide_block()

    # III-B Detector Training Setup
    elems.append(make_styled_para("Heading2", "Detector Training Setup"))
    elems.append(make_styled_para(
        "BodyText",
        "The deployed prototype checkpoint (Run-D) uses Ultralytics YOLO26n [5] (2,504,190 parameters across 260 unfused layers; 5.89 GFLOPs at 640 × 640). Weights were initialized from weights pre-trained on RDD2022 pothole images and fine-tuned on clean2_web for 40 epochs with AdamW (Table III; Run-D used workers=4, patience=15 with all 40 epochs completed). For controlled comparisons, YOLO26n, YOLO11n, and YOLOv8n from official COCO weights—plus a 3-seed replication of YOLO26n with the same initialization—were trained across seeds 0, 1, and 2 under identical hyperparameters (40 epochs, patience=0, imgsz 640, batch 16, lr0 5e-4, close_mosaic 10, workers=2, RTX 3050 6 GB GPU)."
    ))

    # TABLE III compact 1-col
    elems.append(make_styled_para("tablehead", "Run-D Training Configuration and Software Environment", keep_next=True))
    elems.append(build_table(
        [1850, 3170],
        ["Setting", "Value Used"],
        [
            ["Architecture", "YOLO26n (2,504,190 params, 5.89 GFLOPs)"],
            ["Schedule / Input", "40 epochs, 640 × 640 px, batch size 16"],
            ["Optimizer / LR", "AdamW, lr0 = 5e-4, lrf = 0.1, warmup 1 ep"],
            ["Augmentation", "Mosaic 1.0 (off last 10 ep), fliplr 0.5, scale 0.5"],
            ["Color / Geom.", "HSV (0.015, 0.7, 0.4), translate 0.1, erase 0.4"],
            ["Hardware", "Windows 11, RTX 3050 6 GB Laptop GPU"],
            ["Software Stack", "Python 3.13.14, PyTorch 2.11.0+cu128, CUDA 12.8"],
            ["Packages / Seed", "Ultralytics 8.4.171, FastAPI 0.143.2; seed 0"],
        ],
        align_cols=["left", "left"],
    ))

    # III-C Low-Frame-Rate Counting
    elems.append(make_styled_para("Heading2", "Low-Frame-Rate Counting"))
    elems.append(make_styled_para(
        "BodyText",
        "Over live ~3 frames/s mobile feeds, vehicle advance shifts bounding boxes significantly between frames, causing small distant boxes to lose overlap rapidly. StickyTracker matches each detection box <i>b</i><sub><i>i</i></sub> = [<i>x</i><sub>1</sub>, <i>y</i><sub>1</sub>, <i>x</i><sub>2</sub>, <i>y</i><sub>2</sub>] to active candidate box <i>c</i><sub><i>j</i></sub> without Kalman velocity extrapolation using normalized center distance relative to average box diagonal:"
    ))
    elems.append(make_equation_1_para())
    elems.append(make_styled_para(
        "BodyText",
        "where p(·) = ((<i>x</i><sub>1</sub> + <i>x</i><sub>2</sub>)/2, (<i>y</i><sub>1</sub> + <i>y</i><sub>2</sub>)/2) is the pixel box center, ||·||<sub>2</sub> is Euclidean distance, and ℓ(·) = max(((<i>x</i><sub>2</sub> − <i>x</i><sub>1</sub>)<sup>2</sup> + (<i>y</i><sub>2</sub> − <i>y</i><sub>1</sub>)<sup>2</sup>)<sup>1/2</sup>, 10<sup>−6</sup>) is box diagonal length. Pair (<i>b</i><sub><i>i</i></sub>, <i>c</i><sub><i>j</i></sub>) qualifies as a match when:"
    ))
    elems.append(make_equation_2_para())
    elems.append(make_styled_para(
        "BodyText",
        "with config.py deployed settings τ<sub>iou</sub> = 0.20 (LIVE_MATCH_IOU) and τ<sub>dist</sub> = 1.00 (LIVE_CENTER_THRESH). Qualifying pairs are sorted by descending IoU and matched greedily one-to-one. Unmatched detections start new track IDs, tracks absent for <i>M</i><sub>max</sub> = 4 sampled frames are removed, and matching across <i>S</i><sub>conf</sub> = 1 frame increments the unique count once while returning exactly one tuple per input box in original order to preserve per-box confidence alignment."
    ))

    # III-D System Overview + Fig 2 (renumbered in order of citation!)
    elems.append(make_styled_para("Heading2", "System Overview"))
    elems.append(make_styled_para(
        "BodyText",
        "Fig. 2 summarizes the RoadSight prototype architecture. A web client uploads still photographs (/predict) or ~3 frames/s live camera frames (/live/frame) via HTTP to a FastAPI (0.143.2) backend. After 5.08 s startup GPU warmup, Run-D executes inference at 640 × 640 px, filtering boxes below confidence 0.40 and applying duplicate-box NMS at IoU 0.50. Live detections pass through StickyTracker to assign track IDs across frames, and kept annotations, counts, and timestamps are stored in SQLite (3.50.4)."
    ))
    elems.append(add_inline_image(FIG_DIR / "fig2_system_overview.png", 3.15, "rId21", 102))
    elems.append(make_figure_caption(2, "RoadSight prototype software architecture linking web capture, FastAPI service endpoints, Run-D inference with StickyTracker, and SQLite storage."))

    # 7. IV. EXPERIMENTS AND RESULTS
    elems.append(make_styled_para("Heading1", "Experiments and Results"))

    # Paragraph 1 (Fig 3 + Table IV)
    elems.append(make_styled_para(
        "BodyText",
        f"Fig. 3 illustrates Run-D convergence across 40 epochs and its precision-recall profile on clean2_test (0.6837 mAP@0.50, 0.3390 mAP@0.50:0.95; model-only validation forward inference 5.11 ms standalone vs 4.29 ms in the Table IV validation batch, excluding 0.35 ms preprocess and 1.03 ms postprocess). Under identical 40-epoch settings (Table IV), COCO-initialized YOLO26n attains higher accuracy at {float(b26['mAP50_mean']):.4f} ± {float(b26['mAP50_std']):.4f} mAP@0.50 ({float(b26['mAP50_95_mean']):.4f} ± {float(b26['mAP50_95_std']):.4f} mAP@0.50:0.95), exceeding YOLOv8n ({float(b8['mAP50_mean']):.4f} ± {float(b8['mAP50_std']):.4f}) beyond one standard deviation while closely matching YOLO11n ({float(b11['mAP50_mean']):.4f} ± {float(b11['mAP50_std']):.4f}) within overlapping variance using fewer parameters (2.50M vs 2.59M and 3.01M) and FLOPs (5.89 vs 6.50 and 8.19 GFLOPs). By contrast, 3-seed YOLO26n with RDD2022-pothole initialization scores {float(b26r['mAP50_mean']):.4f} ± {float(b26r['mAP50_std']):.4f} mAP@0.50; thus Run-D serves solely as the deployed prototype checkpoint rather than the top-scoring detector (baseline training took 25.4–33.4 min/run on the RTX 3050)."
    ))

    # Wide Fig 3 + Table IV (break between them if needed so Table IV never pulls Fig 3 alone!)
    start_wide_block()
    elems.append(add_inline_image(FIG_DIR / "fig3_training_and_pr.png", FULL_IN, "rId22", 103))
    elems.append(make_figure_caption(3, "Run-D training loss and validation accuracy over 40 epochs (left) and precision-recall curve on clean2_test (right)."))

    elems.append(make_styled_para("tablehead", "Detector Comparison on clean2_test (396 Evaluated Images, 891 Boxes; Mean ± SD Over 3 Seeds)", keep_next=True))
    elems.append(build_table(
        [1680, 1280, 1200, 1200, 1200, 1200, 720, 760, 1160],
        ["Model", "Init Weights", "Precisionb", "Recallb", "mAP@0.50", "mAP@0.50:95", "Params", "GFLOPs", "Inf (ms)c"],
        [
            ["YOLO26n (COCO)", "COCO init", fmt_ms(b26, "P_mean", "P_std"), fmt_ms(b26, "R_mean", "R_std"), fmt_ms(b26, "mAP50_mean", "mAP50_std"), fmt_ms(b26, "mAP50_95_mean", "mAP50_95_std"), "2.50M", "5.89", fmt_ms(b26, "inference_ms_mean", "inference_ms_std", 2)],
            ["YOLO11n (COCO)", "COCO init", fmt_ms(b11, "P_mean", "P_std"), fmt_ms(b11, "R_mean", "R_std"), fmt_ms(b11, "mAP50_mean", "mAP50_std"), fmt_ms(b11, "mAP50_95_mean", "mAP50_95_std"), "2.59M", "6.50", fmt_ms(b11, "inference_ms_mean", "inference_ms_std", 2)],
            ["YOLOv8n (COCO)", "COCO init", fmt_ms(b8, "P_mean", "P_std"), fmt_ms(b8, "R_mean", "R_std"), fmt_ms(b8, "mAP50_mean", "mAP50_std"), fmt_ms(b8, "mAP50_95_mean", "mAP50_95_std"), "3.01M", "8.19", fmt_ms(b8, "inference_ms_mean", "inference_ms_std", 2)],
            ["YOLO26n (3-seed)", "RDD2022 inita", fmt_ms(b26r, "P_mean", "P_std"), fmt_ms(b26r, "R_mean", "R_std"), fmt_ms(b26r, "mAP50_mean", "mAP50_std"), fmt_ms(b26r, "mAP50_95_mean", "mAP50_95_std"), "2.50M", "5.89", fmt_ms(b26r, "inference_ms_mean", "inference_ms_std", 2)],
            ["Run-D (deployed)", "RDD2022 inita", f"{float(brd['P_mean']):.4f}", f"{float(brd['R_mean']):.4f}", f"{float(brd['mAP50_mean']):.4f}", f"{float(brd['mAP50_95_mean']):.4f}", "2.50M", "5.89", f"{float(brd['inference_ms_mean']):.2f}"],
        ],
        align_cols=["left", "left", "center", "center", "center", "center", "right", "right", "right"],
        super_marks={(-1, 2): "b", (-1, 3): "b", (-1, 8): "c", (3, 1): "a", (4, 1): "a"},
    ))
    p_fn = make_p(style="tablefootnote", suppress_num=True)
    add_run(p_fn, "aInitialized from weights pre-trained on RDD2022 pothole images. bPrecision and recall are Ultralytics validation values at max-F1 confidence, not at deployed conf = 0.40 (P = 0.8315, R = 0.4875 for Run-D). cModel-only forward inference at batch 16 (pre/postprocessing excluded). All baselines trained 40 epochs (AdamW, lr 5e-4, batch 16, imgsz 640).")
    elems.append(p_fn)
    end_wide_block()

    # Paragraph 2 (Phase 3 Seeded 2x2 Leakage check)
    ov_hi_vals = [float(ii["mAP50_mean"]), float(ig["mAP50_mean"]), float(gi["mAP50_mean"])]
    elems.append(make_styled_para(
        "BodyText",
        f"To separate split leakage from test-set difficulty across the 7,618 valid non-external web images (2,986 groups) plus 1,250 RDD2022 empty negatives, YOLO26n (COCO, seeds 0–2) was trained on an 80:10:10 image-level split (7,094 train; 862 test, 860 evaluated after skipping corrupt GIF pothole_731.jpg and out-of-bounds Pothole-261.jpg) versus a group-level split (7,085 train; 890 test, 889 evaluated after skipping pothole_731.jpg) and cross-evaluated on both test sets. On own test sets, image splitting (77.17% overlap) averages {ii_m50} mAP@0.50 ({ii_m95} mAP@0.50:0.95) versus {gg_m50} mAP@0.50 ({gg_m95} mAP@0.50:0.95) for group splitting (0.13% overlap). On the identical group-level test set, image-level models (95.44% overlap) reach {ig_m50} mAP@0.50 ({ig_m95} mAP@0.50:0.95) versus {gg_m50} without leakage, while group-level models on the image-level test set (79.00% overlap) score {gi_m50} mAP@0.50 ({gi_m95} mAP@0.50:0.95), indicating that all three overlapping evaluations ({min(ov_hi_vals):.4f}–{max(ov_hi_vals):.4f} mAP@0.50) score above the leak-free split ({gg_m50})."
    ))

    # Paragraph 3 (Descriptive Counting Check & Latency + wide Table V)
    st1_3 = p3_3125["sticky_tracker_s1_config"]
    st2_3 = p3_3125["sticky_tracker_s2_sensitivity"]
    bt_3 = p3_3125["bytetrack_default"]
    btl_3 = p3_3125["bytetrack_live_yaml"]
    st1_25 = p3_25["sticky_tracker_s1_config"]
    st2_25 = p3_25["sticky_tracker_s2_sensitivity"]
    bt_25 = p3_25["bytetrack_default"]
    btl_25 = p3_25["bytetrack_live_yaml"]

    elems.append(make_styled_para(
        "BodyText",
        f"Tracker behavior was examined on a 15.0 s clip (1280 × 720, 25 fps, 375 frames) using Run-D boxes (conf ≥ 0.40, IoU 0.50) at 3.125 fps (47 frames, 164 boxes) and 25 fps (375 frames, 1,294 boxes), summarized in Table V and Fig. 4. Because no physical pothole count was made, metrics describe tracker behavior only; higher ID counts may reflect over-counting. At 3.125 fps, default ByteTrack and tracker_live.yaml drop 150 and 159 boxes (tracker_live raises new_track_thresh to 0.45 and sets match_thresh = 0.50, causing 82.5% 1-frame churn at 25 fps), whereas StickyTracker (s = 1) outputs {st1_3['unique_ids']} IDs ({st1_3['single_frame_tracks']} 1-frame) and s = 2 removes all 1-frame IDs ({st2_3['unique_ids']} IDs at 3.125 fps; {st2_25['unique_ids']} at 25 fps). Separately, batch=1 CUDA predict() averages {float(lat_rows['gpu_single_image_predict_ms']['mean_ms']):.2f} ± {float(lat_rows['gpu_single_image_predict_ms']['std_ms']):.2f} ms (med 13.69 ms), /predict HTTP averages 62.90/59.81 ms (save off/on), and 640 × 360 /live/frame HTTP averages 33.36/39.09 ms RT (18.85/19.55 ms server)."
    ))

    # Wide TABLE V (single-line crisp rows!)
    start_wide_block()
    elems.append(make_styled_para("tablehead", "Descriptive Counting Check (15.0 s Clip; No Physical GT) and System Latency Profile", keep_next=True))
    elems.append(build_table(
        [2180, 860, 480, 1060, 1000, 980, 1440, 2400],
        ["Tracker / Endpoint", "Rate", "IDs", "Kept / Drop", "Mean / Med", "1-Fr (%)", "S>0 / E<T / Bothb", "Notes / Latency"],
        [
            ["ByteTrack (default)", "3.125 fps", str(bt_3["unique_ids"]), f"{bt_3['detections_kept']} / {bt_3['detections_dropped']}", f"{bt_3['mean_obs_per_track']:.2f} / {bt_3['median_obs_per_track']:.1f}", f"{bt_3['single_frame_tracks']} ({bt_3['single_frame_share_pct']:.1f}%)", f"{bt_3['ids_started_after_first_frame']} / {bt_3['ids_ended_before_last_frame']} / {bt_3['ids_started_and_ended_during_clip']}", "47 fr., 164 boxes"],
            ["ByteTrack (tracker_live)", "3.125 fps", str(btl_3["unique_ids"]), f"{btl_3['detections_kept']} / {btl_3['detections_dropped']}", f"{btl_3['mean_obs_per_track']:.2f} / {btl_3['median_obs_per_track']:.1f}", f"{btl_3['single_frame_tracks']} ({btl_3['single_frame_share_pct']:.1f}%)", f"{btl_3['ids_started_after_first_frame']} / {btl_3['ids_ended_before_last_frame']} / {btl_3['ids_started_and_ended_during_clip']}", "Same 164 boxes"],
            ["StickyTracker (config, s=1)", "3.125 fps", str(st1_3["unique_ids"]), f"{st1_3['detections_kept']} / {st1_3['detections_dropped']}", f"{st1_3['mean_obs_per_track']:.2f} / {st1_3['median_obs_per_track']:.1f}", f"{st1_3['single_frame_tracks']} ({st1_3['single_frame_share_pct']:.1f}%)", f"{st1_3['ids_started_after_first_frame']} / {st1_3['ids_ended_before_last_frame']} / {st1_3['ids_started_and_ended_during_clip']}", "confirm_streak = 1"],
            ["StickyTracker (sens., s=2)a", "3.125 fps", str(st2_3["unique_ids"]), f"{st2_3['detections_kept']} / {st2_3['detections_dropped']}", f"{st2_3['mean_obs_per_track']:.2f} / {st2_3['median_obs_per_track']:.1f}", f"{st2_3['single_frame_tracks']} ({st2_3['single_frame_share_pct']:.1f}%)", f"{st2_3['ids_started_after_first_frame']} / {st2_3['ids_ended_before_last_frame']} / {st2_3['ids_started_and_ended_during_clip']}", "4 cand. dropped"],
            ["ByteTrack (default)", "25.0 fps", str(bt_25["unique_ids"]), f"{bt_25['detections_kept']} / {bt_25['detections_dropped']}", f"{bt_25['mean_obs_per_track']:.2f} / {bt_25['median_obs_per_track']:.1f}", f"{bt_25['single_frame_tracks']} ({bt_25['single_frame_share_pct']:.1f}%)", f"{bt_25['ids_started_after_first_frame']} / {bt_25['ids_ended_before_last_frame']} / {bt_25['ids_started_and_ended_during_clip']}", "375 fr., 1,294 boxes"],
            ["ByteTrack (tracker_live)", "25.0 fps", str(btl_25["unique_ids"]), f"{btl_25['detections_kept']} / {btl_25['detections_dropped']}", f"{btl_25['mean_obs_per_track']:.2f} / {btl_25['median_obs_per_track']:.1f}", f"{btl_25['single_frame_tracks']} ({btl_25['single_frame_share_pct']:.1f}%)", f"{btl_25['ids_started_after_first_frame']} / {btl_25['ids_ended_before_last_frame']} / {btl_25['ids_started_and_ended_during_clip']}", "Same 1,294 boxes"],
            ["StickyTracker (config, s=1)", "25.0 fps", str(st1_25["unique_ids"]), f"{st1_25['detections_kept']} / {st1_25['detections_dropped']}", f"{st1_25['mean_obs_per_track']:.2f} / {st1_25['median_obs_per_track']:.1f}", f"{st1_25['single_frame_tracks']} ({st1_25['single_frame_share_pct']:.1f}%)", f"{st1_25['ids_started_after_first_frame']} / {st1_25['ids_ended_before_last_frame']} / {st1_25['ids_started_and_ended_during_clip']}", "confirm_streak = 1"],
            ["StickyTracker (sens., s=2)a", "25.0 fps", str(st2_25["unique_ids"]), f"{st2_25['detections_kept']} / {st2_25['detections_dropped']}", f"{st2_25['mean_obs_per_track']:.2f} / {st2_25['median_obs_per_track']:.1f}", f"{st2_25['single_frame_tracks']} ({st2_25['single_frame_share_pct']:.1f}%)", f"{st2_25['ids_started_after_first_frame']} / {st2_25['ids_ended_before_last_frame']} / {st2_25['ids_started_and_ended_during_clip']}", "15 cand. dropped"],
            ["GPU predict() (batch 1)", "—", "—", "—", "—", "—", "n = 100 clean2_test", "18.77 ± 19.83 ms (med 13.69)c"],
            ["/predict & /live/frame HTTP", "—", "—", "—", "—", "—", "Save off / on", "62.90/59.81 ms; 33.36/39.09 msd"],
        ],
        align_cols=["left", "center", "center", "center", "center", "center", "center", "right"],
        super_marks={(3, 0): "a", (7, 0): "a", (-1, 6): "b", (8, 7): "c", (9, 7): "d"},
    ))
    p_fn5 = make_p(style="tablefootnote", suppress_num=True)
    add_run(p_fn5, "Note: No physical pothole count was made; metrics describe tracker behavior only. aCounts confirmed tracks (streak ≥ 2); dropped boxes are 1-frame candidates. bIDs starting after first frame / ending before last frame / both within clip. cIncludes pre/postprocessing. d/predict full clean2_test JPEGs (n=30/20); /live/frame 640×360 JPEG-70 (n=47).")
    elems.append(p_fn5)
    end_wide_block()

    # Fig 4 (tracking visual, strictly sequential after Table V citation!)
    elems.append(add_inline_image(FIG_DIR / "fig4_tracking_example.png", COL_IN, "rId23", 104))
    elems.append(make_figure_caption(4, "ByteTrack defaults (left) versus StickyTracker (right) at 3.125 fps. Solid boxes show active track IDs (BT#, ST#); dashed yellow boxes show unconfirmed detections dropped by ByteTrack."))

    # Paragraph 4 (Error Analysis + google_test -> cites Fig 5)
    elems.append(make_styled_para(
        "BodyText",
        "At operational threshold conf = 0.40 (IoU = 0.50) on clean2_test, Run-D matched 405 and missed 486 (54.55%) of 891 evaluated ground-truth boxes (407/898 found, 491 missed over all 399 listed images), with 73 (14.93%) false alarms (75/493 over 399 images) and 0/136 false alarms on empty-road test images (100 from the same RDD2022 pool that supplied training negatives, and 36 from empty web labels). Missed ground-truth boxes were 5.6× smaller by median normalized area than detected boxes (0.0092 vs 0.0520). Failures (Fig. 5c–f) stem mainly from shallow aggregate, unlabeled secondary depressions, or nested sub-box predictions. On google_test (17 images, 16 unique), Run-D boxed 16/17 (15/16 unique; 0 on one cracked pavement scene) and visually matched 52/64 potholes (46/57 unique; complete in 9/16 scenes, missing distant ones in 7/16)."
    ))

    # Wide Fig 5 (qualitative detections + error analysis, cited in Paragraph 4!)
    start_wide_block()
    elems.append(add_inline_image(FIG_DIR / "fig5_qualitative_errors.png", FULL_IN, "rId24", 105))
    elems.append(make_figure_caption(5, "Qualitative Run-D detections (a, b: external web images, blue conf ≥ 0.40) and clean2_test failure modes (c–f: green ground truth, red failure predictions), illustrating near-field true positives, missed small or shallow damage, unlabeled secondary distress, and nested box predictions."))
    end_wide_block()

    # 8. V. LIMITATIONS AND FUTURE WORK (Phase 1a, zero banned terms!)
    elems.append(make_styled_para("Heading1", "Limitations and Future Work"))
    elems.append(make_styled_para(
        "BodyText",
        "This study has five limitations: (1) the external google_test check covers 17 images (16 unique scenes); (2) test images are web photos, and 100 of 136 empty-road test frames share the same RDD2022 pool as training negatives; (3) the video counting check is descriptive without ground-truth physical counts; (4) no dedicated Indian road or dashcam test split is evaluated; and (5) Run-D reflects a single run without multi-seed variance. Future work will extend detection to other pavement distress types and collect annotated multi-clip video."
    ))

    # 9. VI. CONCLUSION (Phase 1b, 1f, 4)
    elems.append(make_styled_para("Heading1", "Conclusion"))
    elems.append(make_styled_para(
        "BodyText",
        f"This paper presented RoadSight, an empirical baseline prototype for pothole detection and low-frame-rate tracking. Grouping seven public pothole sets by 64-bit dHash with 1,250 RDD2022 empty-road frames built the 4,236-image clean2_web benchmark; 3-seed split comparisons showed lower mAP@0.50 without leakage (0.13% overlap, {gg_m50}) than under image-level own-test (77.17% overlap, {ii_m50}) or cross-test evaluation on the same group-level test set (95.44% overlap, {ig_m50}). On clean2_test, COCO-initialized YOLO26n scored higher ({float(b26['mAP50_mean']):.4f} ± {float(b26['mAP50_std']):.4f} mAP@0.50) than the deployed Run-D prototype checkpoint (0.6837 mAP@0.50; 0/136 false alarms on empty-road frames, including 100 shared-pool RDD2022 negatives). Without physical video ground truth, the clip test documented StickyTracker and ByteTrack behavior at 3.125 and 25 fps within a 33.36–39.09 ms FastAPI /live/frame path."
    ))

    # 10. ACKNOWLEDGMENT (Phase 1h)
    elems.append(make_styled_para("Heading5", "Acknowledgment"))
    elems.append(make_styled_para(
        "BodyText",
        "[TODO: AI-use disclosure per venue policy]"
    ))

    # 11. REFERENCES (20 entries, IEEE 6+ et al. rule, keep_lines=True, clean URL breaks)
    elems.append(make_styled_para("Heading5", "References"))
    refs = [
        "C. Koch and I. Brilakis, “Pothole detection in asphalt pavement images,” Adv. Eng. Inform., vol. 25, no. 3, pp. 507–515, Aug. 2011, doi: 10.1016/j.aei.2011.01.002.",
        "N. Ma et al., “Computer vision for road imaging and pothole detection: a state-of-the-art review of systems and algorithms,” Transp. Saf. Environ., vol. 4, no. 4, pp. 1–16, Dec. 2022, doi: 10.1093/tse/tdac026.",
        "M. Rathee, B. Bačić, and M. Doborjeh, “Automated road defect and anomaly detection for traffic safety: A systematic review,” Sensors, vol. 23, no. 12, Art. no. 5656, Jun. 2023, doi: 10.3390/s23125656.",
        "J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, “You Only Look Once: Unified, real-time object detection,” in Proc. IEEE Conf. Comput. Vis. Pattern Recognit. (CVPR), Las Vegas, NV, USA, Jun. 2016, pp. 779–788, doi: 10.1109/CVPR.2016.91.",
        "G. Jocher et al., “Ultralytics YOLO26: Unified real-time end-to-end vision models,” arXiv preprint arXiv:2606.03748, 2026. [Online]. Available: https://docs.ultralytics.com/models/yolo26",
        "H. Maeda, Y. Sekimoto, T. Seto, T. Kashiyama, and H. Omata, “Road damage detection and classification using deep neural networks with smartphone images,” Comput.-Aided Civ. Infrastruct. Eng., vol. 33, no. 12, pp. 1127–1141, Dec. 2018, doi: 10.1111/mice.12387.",
        "D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal, and Y. Sekimoto, “RDD2022: A multi-national image dataset for automatic road damage detection,” Geosci. Data J., vol. 11, no. 4, pp. 846–862, 2024, doi: 10.1002/gdj3.260.",
        "J. Dib, K. Sirlantzis, and G. Howells, “An annotated water-filled, and dry potholes dataset for deep learning applications,” Data in Brief, vol. 48, Art. no. 109206, Jun. 2023, doi: 10.1016/j.dib.2023.109206.",
        "N. Bhavana et al., “POT-YOLO: Real-time road potholes detection using edge segmentation-based Yolo V8 network,” IEEE Sensors J., vol. 24, no. 15, pp. 24802–24809, Aug. 2024, doi: 10.1109/JSEN.2024.3399008.",
        "Y. Zhang et al., “ByteTrack: Multi-object tracking by associating every detection box,” in Computer Vision – ECCV 2022, LNCS vol. 13662, Cham, Switzerland: Springer, 2022, pp. 1–21, doi: 10.1007/978-3-031-20047-2_1.",
        "D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal, and Y. Sekimoto, “RDD2020: An annotated image dataset for automatic road damage detection using deep learning,” Data in Brief, vol. 36, Art. no. 107133, Jun. 2021, doi: 10.1016/j.dib.2021.107133.",
        "D. Arya et al., “Deep learning-based road damage detection and classification for multiple countries,” Autom. Constr., vol. 132, Art. no. 103935, Dec. 2021, doi: 10.1016/j.autcon.2021.103935.",
        "A. R. Chitholian, “Potholes-Detection dataset (Pothole665),” GitHub (chitholian/Potholes-Detection), mirrored by B. Dwyer on Roboflow Universe. [Online]. Available: https://universe.roboflow.com/\u200bbrad-dwyer/\u200bpothole-voxrl (License: ODbL v1.0).",
        "BBA Capstone, “Pothole YOLOv8 dataset (Rf_bba, v1),” Roboflow Universe, exported Oct. 28, 2026. [Online]. Available: https://universe.roboflow.com/\u200bbba-capstone/\u200bpothole-yolov8-iogu4 (License: CC BY 4.0).",
        "Yeeun Kim, “pothole dataset (Rf_yeeun, v18),” Roboflow Universe, exported Jun. 11, 2024. [Online]. Available: https://universe.roboflow.com/\u200byeeun-kim-fyvoj/\u200bpothole-vhmow (License: CC BY 4.0).",
        "Kartik, “pothole-detection-yolo-v8 dataset (Rf_kartik, v1),” Roboflow Universe, exported Sep. 22, 2023. [Online]. Available: https://universe.roboflow.com/\u200bkartik-zvust/\u200bpothole-detection-yolo-v8 (License: CC BY 4.0).",
        "Anantawijaya, “potholeDetectionYOLOv8 dataset (Rf_anantawijaya, v1),” Roboflow Universe, exported Apr. 8, 2025. [Online]. Available: https://universe.roboflow.com/\u200banantawijaya/\u200bpotholedetectionyolov8-gxvtv (License: CC BY 4.0).",
        "J. Dib, K. Sirlantzis, and G. Howells, “An Annotated Water-Filled, and Dry Potholes Dataset for Deep Learning Applications,” Mendeley Data, V1, 2023, doi: 10.17632/tp95cdvgm8.1 (License: CC BY 4.0).",
        "A. DwiSunarto, “Potholes Detection YOLOv8,” Kaggle. [Online]. Available: https://www.kaggle.com/datasets/anggadwisunarto/\u200bpotholes-detection-yolov8 (License: CC0 1.0 Public Domain).",
        "D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal, and Y. Sekimoto, “RDD2022 - The multi-national Road Damage Dataset released through CRDDC'2022,” Figshare, 2022, doi: 10.6084/m9.figshare.21431547 (CC BY 4.0 / YOLO mirror: CC BY-SA 4.0).",
    ]
    for r_txt in refs:
        elems.append(make_styled_para("references", r_txt, keep_lines=True))

    # Closing body sectPr (2 columns!)
    body_sect = ET.Element(wtag("sectPr"))
    tp = ET.SubElement(body_sect, wtag("type"))
    tp.attrib[wtag("val")] = "continuous"
    pg = ET.SubElement(body_sect, wtag("pgSz"))
    pg.attrib[wtag("w")] = "612pt"
    pg.attrib[wtag("h")] = "792pt"
    pg.attrib[wtag("code")] = "1"
    mar = ET.SubElement(body_sect, wtag("pgMar"))
    mar.attrib[wtag("top")] = "54pt"
    mar.attrib[wtag("right")] = "45.35pt"
    mar.attrib[wtag("bottom")] = "72pt"
    mar.attrib[wtag("left")] = "45.35pt"
    mar.attrib[wtag("header")] = "36pt"
    mar.attrib[wtag("footer")] = "36pt"
    mar.attrib[wtag("gutter")] = "0pt"
    cols = ET.SubElement(body_sect, wtag("cols"))
    cols.attrib[wtag("num")] = "2"
    cols.attrib[wtag("space")] = "18pt"
    dg = ET.SubElement(body_sect, wtag("docGrid"))
    dg.attrib[wtag("linePitch")] = "360"
    elems.append(body_sect)

    return elems


def write_docx(leak_seeded=None):
    ET.register_namespace("w", W_NS)
    ET.register_namespace("r", R_NS)
    ET.register_namespace("wp", WP_NS)
    ET.register_namespace("a", A_NS)
    ET.register_namespace("pic", PIC_NS)
    ET.register_namespace("m", M_NS)

    tmp_dir = RES / "_docx_stage"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True)

    with zipfile.ZipFile(TEMPLATE, "r") as z:
        z.extractall(tmp_dir)

    # 1. Clear template copyright line in word/footer1.xml while preserving exact XML namespaces/Ignorable
    ftr_path = tmp_dir / "word" / "footer1.xml"
    ftr_raw = ftr_path.read_text(encoding="utf-8")
    ftr_raw = re.sub(r"<w:t[^>]*>.*?</w:t>", "<w:t/>", ftr_raw, flags=re.S)
    ftr_path.write_text(ftr_raw, encoding="utf-8")

    # 2. Copy embedded PNGs into word/media/ and update rels + Content_Types
    media_dir = tmp_dir / "word" / "media"
    media_dir.mkdir(exist_ok=True)
    fig_map = {
        "rId20": FIG_DIR / "fig1_dataset_pipeline.png",
        "rId21": FIG_DIR / "fig2_system_overview.png",
        "rId22": FIG_DIR / "fig3_training_and_pr.png",
        "rId23": FIG_DIR / "fig4_tracking_example.png",
        "rId24": FIG_DIR / "fig5_qualitative_errors.png",
    }
    for rid, src in fig_map.items():
        if src.exists():
            shutil.copy2(src, media_dir / src.name)

    rels_path = tmp_dir / "word" / "_rels" / "document.xml.rels"
    rels_root = ET.fromstring(rels_path.read_text(encoding="utf-8"))
    REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
    ET.register_namespace("", REL_NS)
    # Remove template dummy external hyperlinks rId9, rId10
    for ch in list(rels_root):
        if ch.attrib.get("Id") in ("rId9", "rId10"):
            rels_root.remove(ch)
    for rid, src in fig_map.items():
        if src.exists():
            rel = ET.SubElement(rels_root, f"{{{REL_NS}}}Relationship")
            rel.attrib["Id"] = rid
            rel.attrib["Type"] = "http://purl.oclc.org/ooxml/officeDocument/relationships/image"
            rel.attrib["Target"] = f"media/{src.name}"
    rels_path.write_text('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(rels_root, encoding="unicode"), encoding="utf-8")

    ct_path = tmp_dir / "[Content_Types].xml"
    ct_text = ct_path.read_text(encoding="utf-8")
    if 'Extension="png"' not in ct_text:
        ct_text = ct_text.replace("</Types>", '<Default Extension="png" ContentType="image/png"/></Types>')
        ct_path.write_text(ct_text, encoding="utf-8")

    # 3. Replace <w:body> inside word/document.xml while keeping exact template root attributes
    doc_path = tmp_dir / "word" / "document.xml"
    raw_doc = doc_path.read_text(encoding="utf-8")
    m_open = re.search(r"<w:document\b[^>]*>", raw_doc)
    doc_open = m_open.group(0)
    for pfx, uri in (("w", W_NS), ("r", R_NS), ("wp", WP_NS), ("a", A_NS), ("pic", PIC_NS), ("m", M_NS)):
        if f'xmlns:{pfx}=' not in doc_open:
            doc_open = doc_open[:-1] + f' xmlns:{pfx}="{uri}">'

    body_el = ET.Element(wtag("body"))
    for el in build_document_content(leak_seeded):
        body_el.append(el)
    body_xml = ET.tostring(body_el, encoding="unicode")
    # Strip duplicated root xmlns declarations on <w:body ...> since <w:document> declares them
    body_xml = re.sub(r"^<w:body\b[^>]*>", "<w:body>", body_xml)
    final_xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n{doc_open}{body_xml}</w:document>'
    ET.fromstring(final_xml.encode("utf-8"))  # self-validate well-formedness!
    doc_path.write_text(final_xml, encoding="utf-8")

    # 4. Pack docx cleanly
    if OUT_DOCX.exists():
        OUT_DOCX.unlink()
    with zipfile.ZipFile(OUT_DOCX, "w", zipfile.ZIP_DEFLATED) as zout:
        for fp in sorted(tmp_dir.rglob("*")):
            if fp.is_file():
                zout.write(fp, fp.relative_to(tmp_dir).as_posix())
    shutil.rmtree(tmp_dir)
    print(f"Built {OUT_DOCX} ({OUT_DOCX.stat().st_size} bytes)")


def export_pdf_and_render():
    ps_script = RES / "_export_pdf.ps1"
    if OUT_PDF.exists():
        OUT_PDF.unlink()
    if PAGE_IMG_DIR.exists():
        shutil.rmtree(PAGE_IMG_DIR)
    PAGE_IMG_DIR.mkdir(parents=True)

    ps_script.write_text(f"""
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {{
    $doc = $word.Documents.Open('{OUT_DOCX}', $false, $true)
    $doc.SaveAs([ref]'{OUT_PDF}', [ref]17)
    $pages = $doc.ComputeStatistics(2)
    Write-Output "WORD_PAGE_COUNT=$pages"
    $doc.Close($false)
}} finally {{
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}}

# Render PDF pages to PNG via Windows WinRT PDF
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($WinRtTask, $ResultType) {{
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}
$asTaskAction = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' }})[0]
function AwaitAction($WinRtTask) {{
    $netTask = $asTaskAction.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
}}

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{OUT_PDF}')) ([Windows.Storage.StorageFile])
$pdf = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
Write-Output ("PDF_PAGE_COUNT=" + $pdf.PageCount)
for ($i = 0; $i -lt $pdf.PageCount; $i++) {{
    $pg = $pdf.GetPage($i)
    $outPath = '{PAGE_IMG_DIR}\\page_' + ($i + 1) + '.png'
    $mem = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $opts = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $opts.DestinationWidth = 2400
    AwaitAction ($pg.RenderToStreamAsync($mem, $opts))
    $mem.Seek(0)
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($mem)
    $fs = [System.IO.File]::Create($outPath)
    $stream.CopyTo($fs)
    $fs.Close()
    $mem.Dispose()
    $pg.Dispose()
}}
""", encoding="utf-8")

    res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script)],
                         capture_output=True, text=True)
    ps_script.unlink(missing_ok=True)
    print(res.stdout)
    if res.returncode != 0:
        print("STDERR:", res.stderr)
        raise RuntimeError("PDF export/render failed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()
    leak_path = RES / "leakage_seeded_summary.json"
    leak_data = json.loads(leak_path.read_text(encoding="utf-8")) if leak_path.exists() else None
    write_docx(leak_data)
    if not args.no_export:
        export_pdf_and_render()
