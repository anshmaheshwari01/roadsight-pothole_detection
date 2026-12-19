"""Inspect IEEE_Template.docx XML structure (paragraphs, styles, tables, sectPr, headers/footers)
without modifying anything, and save map to results/archive/template_structure.txt.
"""
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

DOCX = Path(r"C:\dev\roadsight-ai\results\archive\source_backup_2026-12-17\IEEE_Template.docx")
OUT = Path(r"C:\dev\roadsight-ai\results\archive\template_structure.txt")

W_NS = "http://purl.oclc.org/ooxml/wordprocessingml/main"
NS = {"w": W_NS}


def qname(tag):
    return f"{{{W_NS}}}{tag}"


lines = []
with zipfile.ZipFile(DOCX, "r") as z:
    lines.append("ZIP ENTRIES:")
    for n in z.namelist():
        lines.append(f"  {n}")

    styles_root = ET.fromstring(z.read("word/styles.xml"))
    lines.append("\nSTYLES (id -> name, type):")
    for st in styles_root.iter():
        if st.tag.endswith("}style"):
            sid = st.attrib.get(qname("styleId"))
            stype = st.attrib.get(qname("type"))
            nm = ""
            for ch in st:
                if ch.tag.endswith("}name"):
                    nm = ch.attrib.get(qname("val"), "")
            lines.append(f"  [{stype}] {sid!r} -> {nm!r}")

    doc_root = ET.fromstring(z.read("word/document.xml"))
    lines.append(f"\ndoc_root tag: {doc_root.tag}")
    body = None
    for ch in doc_root:
        if ch.tag.endswith("}body"):
            body = ch
            break
    lines.append("\nBODY CHILDREN:")
    for idx, child in enumerate(body or []):
        tag = child.tag.split("}")[-1]
        if tag == "p":
            pPr = next((c for c in child if c.tag.endswith("}pPr")), None)
            pStyle = ""
            has_sect = False
            if pPr is not None:
                ps = next((c for c in pPr if c.tag.endswith("}pStyle")), None)
                if ps is not None:
                    pStyle = ps.attrib.get(qname("val"), "")
                has_sect = any(c.tag.endswith("}sectPr") for c in pPr)
            txt = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t"))
            sect_info = ""
            if has_sect:
                sp = next(c for c in pPr if c.tag.endswith("}sectPr"))
                cols = next((c for c in sp if c.tag.endswith("}cols")), None)
                pg = next((c for c in sp if c.tag.endswith("}pgSz")), None)
                mar = next((c for c in sp if c.tag.endswith("}pgMar")), None)
                stype = next((c for c in sp if c.tag.endswith("}type")), None)
                sect_info = f" [SECT type={stype.attrib if stype is not None else None} pgSz={pg.attrib if pg is not None else None} mar={mar.attrib if mar is not None else None} cols={cols.attrib if cols is not None else None}]"
            lines.append(f"  [{idx:03d}] p style={pStyle!r}{sect_info} | {txt[:100]!r}")
        elif tag == "tbl":
            rows = [c for c in child if c.tag.endswith("}tr")]
            first_txt = "".join(t.text or "" for t in rows[0].iter() if t.tag.endswith("}t")) if rows else ""
            lines.append(f"  [{idx:03d}] tbl rows={len(rows)} | row0={first_txt[:100]!r}")
        elif tag == "sectPr":
            cols = next((c for c in child if c.tag.endswith("}cols")), None)
            pg = next((c for c in child if c.tag.endswith("}pgSz")), None)
            mar = next((c for c in child if c.tag.endswith("}pgMar")), None)
            stype = next((c for c in child if c.tag.endswith("}type")), None)
            fref = [f.attrib for f in child if f.tag.endswith("}footerReference")]
            lines.append(f"  [{idx:03d}] BODY sectPr type={stype.attrib if stype is not None else None} pgSz={pg.attrib if pg is not None else None} mar={mar.attrib if mar is not None else None} cols={cols.attrib if cols is not None else None} footers={fref}")

    for fn in [n for n in z.namelist() if n.startswith("word/footer") or n.startswith("word/header")]:
        lines.append(f"\n{fn}:")
        froot = ET.fromstring(z.read(fn))
        txt = "".join(t.text or "" for t in froot.iter() if t.tag.endswith("}t"))
        lines.append(f"  text={txt!r}")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"Wrote {len(lines)} lines to {OUT}")
