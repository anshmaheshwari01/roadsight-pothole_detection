"""Automated Phase 10 audit script:
Checks DOCX template properties, citation ordering & completeness, banned claims,
JOURNAL-ONLY leak scan across text and figures, and n-gram similarity against
the original summary document. Writes results/deliverables/PHASE10_AUDIT.txt.
"""
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
DOCX = RES / "RoadSight_IEEE_Paper.docx"
ORIG = RES / "archive" / "source_backup_2026-12-17" / "original_summary_2026-12-17.txt"
OUT = RES / "deliverables" / "PHASE10_AUDIT.txt"
OUT.parent.mkdir(parents=True, exist_ok=True)


def extract_docx_data(docx_path: Path):
    z = zipfile.ZipFile(docx_path, "r")
    doc_xml = z.read("word/document.xml").decode("utf-8")
    ftr_xml = z.read("word/footer1.xml").decode("utf-8")
    root = ET.fromstring(doc_xml)
    W = "{http://purl.oclc.org/ooxml/wordprocessingml/main}"
    body = root.find(f"{W}body")

    paras = []
    tables = []
    sect_info = []
    for ch in body:
        if ch.tag == f"{W}p":
            pPr = ch.find(f"{W}pPr")
            sty = ""
            if pPr is not None:
                ps = pPr.find(f"{W}pStyle")
                if ps is not None:
                    sty = ps.attrib.get(f"{W}val", "")
                sp = pPr.find(f"{W}sectPr")
                if sp is not None:
                    cols = sp.find(f"{W}cols")
                    mar = sp.find(f"{W}pgMar")
                    pg = sp.find(f"{W}pgSz")
                    sect_info.append({
                        "cols": cols.attrib if cols is not None else {},
                        "mar": mar.attrib if mar is not None else {},
                        "pg": pg.attrib if pg is not None else {},
                    })
            txt = "".join(t.text or "" for t in ch.iter(f"{W}t"))
            paras.append((sty, txt))
        elif ch.tag == f"{W}tbl":
            rows_txt = []
            for tr in ch.findall(f"{W}tr"):
                cells = ["".join(t.text or "" for t in tc.iter(f"{W}t")) for tc in tr.findall(f"{W}tc")]
                rows_txt.append(cells)
            tables.append(rows_txt)
        elif ch.tag == f"{W}sectPr":
            cols = ch.find(f"{W}cols")
            mar = ch.find(f"{W}pgMar")
            pg = ch.find(f"{W}pgSz")
            sect_info.append({
                "cols": cols.attrib if cols is not None else {},
                "mar": mar.attrib if mar is not None else {},
                "pg": pg.attrib if pg is not None else {},
            })

    ftr_root = ET.fromstring(ftr_xml)
    ftr_txt = "".join(t.text or "" for t in ftr_root.iter(f"{W}t")).strip()
    media = [n for n in z.namelist() if n.startswith("word/media/")]
    return paras, tables, sect_info, ftr_txt, media


def main():
    paras, tables, sect_info, ftr_txt, media = extract_docx_data(DOCX)
    all_body_lines = [t for _, t in paras]
    for tbl in tables:
        for r in tbl:
            all_body_lines.extend(r)
    full_text = "\n".join(all_body_lines)

    # Separate main paper body before References to check citations & section II
    ref_idx = next((i for i, (s, t) in enumerate(paras) if s == "Heading5" and t == "References"), len(paras))
    body_before_refs = "\n".join(t for _, t in paras[:ref_idx]) + "\n" + "\n".join(" ".join(r) for tbl in tables for r in tbl)
    refs_list = [t for s, t in paras[ref_idx + 1:] if s == "references" and t.strip()]

    lines = ["=== PHASE 10 AUTOMATED AUDIT ===", ""]

    # 1. Abstract word count
    abs_txt = next((t for s, t in paras if s == "Abstract"), "")
    abs_words = len(abs_txt.replace("Abstract—", "").split())
    lines.append(f"Abstract words (after 'Abstract—'): {abs_words} (target ~150-200)")

    # 2. References count & order of first citation
    cite_matches = [int(m) for m in re.findall(r"\[(\d+)\]", body_before_refs)]
    first_order = []
    seen = set()
    for c in cite_matches:
        if c not in seen:
            seen.add(c)
            first_order.append(c)
    lines.append(f"References count: {len(refs_list)} (target 15-20)")
    lines.append(f"Citation order of first appearance: {first_order}")
    expected = list(range(1, len(refs_list) + 1))
    lines.append(f"Citations strictly sequential [1..N]: {first_order == expected}")
    uncited = [i for i in expected if i not in seen]
    lines.append(f"Uncited references: {uncited}")

    # 3. Section II isolation & Table I citation check
    sec2_start = next((i for i, (s, t) in enumerate(paras) if s == "Heading1" and "Literature" in t), None)
    sec3_start = next((i for i, (s, t) in enumerate(paras) if s == "Heading1" and "Methodology" in t), None)
    if sec2_start is not None and sec3_start is not None:
        sec2_txt = "\n".join(t for _, t in paras[sec2_start:sec3_start])
        sec2_leaks = re.findall(r"\b(we|our|ours|RoadSight|Run-D|StickyTracker|clean2_web|google_test)\b", sec2_txt, re.I)
        has_tbl1 = "Table I" in sec2_txt
        lines.append(f"Section II self/project mentions: {sec2_leaks} | cites Table I: {has_tbl1}")

    # 3b. Figure citation sequence check
    fig_cites = [int(m) for m in re.findall(r"\bFig\.\s*(\d+)", body_before_refs)]
    fig_first = []
    for f in fig_cites:
        if f not in fig_first:
            fig_first.append(f)
    lines.append(f"Figure order of first citation: {fig_first} (sequential={fig_first == list(range(1, len(fig_first) + 1))})")

    # 4. Banned hype words check (outside Reference titles)
    hype = re.findall(r"\b(novel|robust|robustness|state-of-the-art|outperforms|outperform|to the best of our knowledge)\b", body_before_refs, re.I)
    lines.append(f"Banned hype terms in body/tables: {hype}")

    # 5. Journal-only terms scan (Rule 6: zero allowed even in Future Work)
    journal_word_terms = [
        r"\bweather[a-z-]*\b", r"\bcondition-adaptive\b", r"\bdarkness\b", r"\bfog\w*\b", r"\brain[a-z-]*\b",
        r"\blow[\s-]light\b", r"\bday[\s-]night\b", r"\bclahe\b", r"\bseverity\b", r"\bpriority\s+score\b",
        r"\bdrift\b", r"\bheatmap\w*\b", r"\bheat\s+map\w*\b", r"\b1280\s*px\b", r"\bgps\b", r"\blatitude\b",
        r"\blongitude\b", r"\bleaflet\b", r"\b25\s*m\b", r"\broad\s+survey\b", r"\bdamaged\s+road\s+area\b",
        r"\bruna\b", r"\brunb\b", r"\brunc\b", r"\brune\b", r"\bbaseline-4class\b", r"\bdomain[\s-]collapse\b",
        r"\bday[\s-]night\b", r"\bindia\b", r"\bkent\s+dashcam\b", r"\bscrypt\b", r"\bjwt\b", r"\bhmac\b",
        r"\brate\s+limit\w*\b", r"\blighthouse\b", r"\bvitest\b", r"\bonnx\b", r"\balligator\b", r"\b363\b",
        r"\bbharat\w*\b"
    ]
    found_j = {}
    low_body = body_before_refs.lower()
    for pat in journal_word_terms:
        hits = re.findall(pat, low_body)
        if hits:
            found_j[pat] = hits
    lines.append(f"Journal-only banned terms (word-boundary) in body/tables: {found_j}")
    # Also scan full document text before refs excluding Author block for India? Note India in Country field is fine if needed, check prose!

    # 6. Pending markers
    pending = re.findall(r"\[(?:TODO|PENDING)[^\]]*\]", full_text)
    lines.append(f"Markers ([TODO]/[PENDING]) count={len(pending)}: {pending}")

    # 7. Footer, Media, Styles used
    lines.append(f"Footer1 text: {ftr_txt!r}")
    lines.append(f"Embedded media files: {media}")
    styles_used = Counter(s for s, _ in paras)
    lines.append(f"Styles summary: {dict(styles_used)}")

    # 8. Text similarity vs original summary (word 5-gram Jaccard & containment)
    if ORIG.exists():
        w_new = re.findall(r"[a-z0-9]+", full_text.lower())
        w_old = re.findall(r"[a-z0-9]+", ORIG.read_text(encoding="utf-8").lower())
        ng_new = set(zip(*(w_new[i:] for i in range(5))))
        ng_old = set(zip(*(w_old[i:] for i in range(5))))
        inter = ng_new & ng_old
        jacc = len(inter) / max(len(ng_new | ng_old), 1)
        cont = len(inter) / max(len(ng_new), 1)
        lines.append(f"5-gram Jaccard vs original summary: {jacc:.4f} | Paper 5-gram containment from original: {cont:.4f} ({len(inter)}/{len(ng_new)} 5-grams)")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
