"""Convert results/deliverables/Viva_Study_Guide_Theory_and_QA.md into a clean formatted Word DOCX and PDF."""
import re
import subprocess
from pathlib import Path
import zipfile
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(r"C:\dev\roadsight-ai")
MD = ROOT / "results" / "deliverables" / "Viva_Study_Guide_Theory_and_QA.md"
OUT_DOCX = ROOT / "results" / "RoadSight_Viva_Study_Guide.docx"
OUT_PDF = ROOT / "results" / "RoadSight_Viva_Study_Guide.pdf"

# Build simple clean WordprocessingML document cleanly using Transitional OOXML (compatible with all Word versions)
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
ET.register_namespace("w", W_NS)


def w(t):
    return f"{{{W_NS}}}{t}"


def clean_math_text(s):
    rep = {
        r"\mathrm{IoU}": "IoU", r"\mathrm{Area}": "Area", r"\mathrm{norm}": "norm",
        r"\text{Precision}": "Precision", r"\text{Recall}": "Recall",
        r"\frac{TP}{TP + FP}": "TP / (TP + FP)", r"\frac{TP}{TP + FN}": "TP / (TP + FN)",
        r"\frac{": "(", r"\mathbf{p}": "p", r"\bigl(": "(", r"\bigr)": ")",
        r"\cap": "∩", r"\cup": "∪", r"\in": "∈", r"\ge": "≥", r"\le": "≤",
        r"\lor": "∨", r"\cdot": "·", r"\tau_": "τ_", r"\ell": "ℓ",
        r"\|": "‖", r"\;": " ", r"}{": ") / (", r"}": "", r"{": "",
    }
    for k, v in rep.items():
        s = s.replace(k, v)
    return s


def add_formatted_runs(p, txt, base_sz=20, base_bold=False, base_italic=False):
    txt = clean_math_text(txt)
    # Clean markdown bold/italic/code **...**, *...*, `...`
    parts = re.split(r"(\*\*.*?\*\*|\*[^*]+\*|`[^`]+`)", txt)
    for pt in parts:
        if not pt:
            continue
        b, it = base_bold, base_italic
        font = "Calibri"
        s = pt
        if s.startswith("**") and s.endswith("**"):
            b = True
            s = s[2:-2]
        elif s.startswith("*") and s.endswith("*") and len(s) > 2:
            it = True
            s = s[1:-1]
        elif s.startswith("`") and s.endswith("`"):
            font = "Consolas"
            s = s[1:-1]
        r = ET.SubElement(p, w("r"))
        rPr = ET.SubElement(r, w("rPr"))
        rf = ET.SubElement(rPr, w("rFonts"))
        rf.attrib[w("ascii")] = font
        rf.attrib[w("hAnsi")] = font
        sz = ET.SubElement(rPr, w("sz"))
        sz.attrib[w("val")] = str(base_sz if font == "Calibri" else base_sz - 2)
        if b:
            ET.SubElement(rPr, w("b"))
        if it:
            ET.SubElement(rPr, w("i"))
        t_el = ET.SubElement(r, w("t"))
        t_el.attrib[XML_SPACE] = "preserve"
        t_el.text = s


def make_p(txt, sz=20, bold=False, italic=False, before=60, after=80, left_ind=0, bg=None):
    p = ET.Element(w("p"))
    pPr = ET.SubElement(p, w("pPr"))
    sp = ET.SubElement(pPr, w("spacing"))
    sp.attrib[w("before")] = str(before)
    sp.attrib[w("after")] = str(after)
    sp.attrib[w("line")] = "264"
    sp.attrib[w("lineRule")] = "auto"
    if left_ind:
        ind = ET.SubElement(pPr, w("ind"))
        ind.attrib[w("left")] = str(left_ind)
    if bg:
        shd = ET.SubElement(pPr, w("shd"))
        shd.attrib[w("val")] = "clear"
        shd.attrib[w("fill")] = bg
    add_formatted_runs(p, txt, base_sz=sz, base_bold=bold, base_italic=italic)
    return p


def build_tbl(rows):
    tbl = ET.Element(w("tbl"))
    tblPr = ET.SubElement(tbl, w("tblPr"))
    tw = ET.SubElement(tblPr, w("tblW"))
    tw.attrib[w("w")] = "9360"
    tw.attrib[w("type")] = "dxa"
    bdr = ET.SubElement(tblPr, w("tblBorders"))
    for s in ("top", "bottom", "left", "right", "insideH", "insideV"):
        b = ET.SubElement(bdr, w(s))
        b.attrib[w("val")] = "single"
        b.attrib[w("sz")] = "4"
        b.attrib[w("color")] = "CCCCCC"
    cm = ET.SubElement(tblPr, w("tblCellMar"))
    for s, v in (("top", "50"), ("bottom", "50"), ("left", "80"), ("right", "80")):
        m = ET.SubElement(cm, w(s))
        m.attrib[w("w")] = v
        m.attrib[w("type")] = "dxa"

    ncols = len(rows[0])
    col_w = 9360 // ncols
    for r_i, row in enumerate(rows):
        tr = ET.SubElement(tbl, w("tr"))
        for val in row:
            tc = ET.SubElement(tr, w("tc"))
            tcPr = ET.SubElement(tc, w("tcPr"))
            tcW = ET.SubElement(tcPr, w("tcW"))
            tcW.attrib[w("w")] = str(col_w)
            tcW.attrib[w("type")] = "dxa"
            if r_i == 0:
                sh = ET.SubElement(tcPr, w("shd"))
                sh.attrib[w("val")] = "clear"
                sh.attrib[w("fill")] = "EEF2F7"
            tc.append(make_p(val, sz=18, bold=(r_i == 0), before=20, after=20))
    return tbl


def main():
    lines = MD.read_text(encoding="utf-8").splitlines()
    doc = ET.Element(w("document"))
    body = ET.SubElement(doc, w("body"))

    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln or ln == "---":
            i += 1
            continue
        if ln.startswith("$$") and ln.endswith("$$"):
            body.append(make_p(ln.strip("$ "), sz=20, italic=True, before=80, after=80, left_ind=360, bg="F7F7F7"))
            i += 1
        elif ln.startswith("$$"):
            eq_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().endswith("$$"):
                eq_lines.append(lines[i].strip())
                i += 1
            body.append(make_p(" ".join(eq_lines), sz=20, italic=True, before=80, after=80, left_ind=360, bg="F7F7F7"))
            i += 1
        elif ln.startswith("|"):
            tbl_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row_s = lines[i].strip()
                if not re.match(r"^\|[\s\-:|]+\|$", row_s):
                    cells = [c.strip() for c in row_s.strip("|").split("|")]
                    tbl_rows.append(cells)
                i += 1
            if tbl_rows:
                body.append(build_tbl(tbl_rows))
        elif ln.startswith("# "):
            body.append(make_p(ln[2:], sz=32, bold=True, before=120, after=120))
            i += 1
        elif ln.startswith("## "):
            body.append(make_p(ln[3:], sz=24, bold=True, before=180, after=80))
            i += 1
        elif ln.startswith("### "):
            body.append(make_p(ln[4:], sz=21, bold=True, before=120, after=50))
            i += 1
        elif ln.startswith("> "):
            body.append(make_p(ln[2:], sz=20, italic=True, before=60, after=80, left_ind=360, bg="F3F6FA"))
            i += 1
        elif re.match(r"^\s*[-*]\s+", ln) or re.match(r"^\s*\d+\.\s+", ln):
            indent = 540 if ln.startswith("  ") else 320
            clean = re.sub(r"^\s*[-*]\s+", "• ", ln)
            body.append(make_p(clean, sz=20, before=30, after=40, left_ind=indent))
            i += 1
        else:
            body.append(make_p(ln, sz=20, before=40, after=60))
            i += 1

    sect = ET.SubElement(body, w("sectPr"))
    pg = ET.SubElement(sect, w("pgSz"))
    pg.attrib[w("w")] = "12240"
    pg.attrib[w("h")] = "15840"
    mar = ET.SubElement(sect, w("pgMar"))
    for k, v in (("top", "1080"), ("bottom", "1080"), ("left", "1080"), ("right", "1080")):
        mar.attrib[w(k)] = v

    ct = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    doc_xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(doc, encoding="unicode")

    with zipfile.ZipFile(OUT_DOCX, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc_xml)
    print(f"Built {OUT_DOCX}")

    ps_cmd = f"$w=New-Object -ComObject Word.Application;$w.Visible=$false;$w.DisplayAlerts=0;try{{$d=$w.Documents.Open('{OUT_DOCX}',$false,$true);$d.SaveAs([ref]'{OUT_PDF}',[ref]17);$p=$d.ComputeStatistics(2);Write-Output ('VIVA_PAGES='+$p);$d.Close($false)}}finally{{$w.Quit()}}"
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr)


if __name__ == "__main__":
    main()
