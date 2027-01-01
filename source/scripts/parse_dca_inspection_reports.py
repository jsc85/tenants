"""
Turn the state's inspection report PDFs (dca_inspection_reports/*.pdf) into one table of cited items (Dec 13).

Each item in a report: violation ID (8 digits), area (Common / Unit / Exterior ...), the unit if any, the inspector's
location and order text, the code section in [brackets], and the life-safety flag (Yes / No).
Output: dca_inspection_items.csv (one row per item) and dca_inspection_reports_summary.csv (one row per report:
items, life-safety items, apartments cited, apartments listed clean, top code sections).
Needs: pip install pypdf
Usage: python parse_dca_inspection_reports.py [folder]
"""
import collections, csv, glob, os, re, sys
from pypdf import PdfReader

FOLDER = sys.argv[1] if len(sys.argv) > 1 else "dca_inspection_reports"
items, summ = [], []
for f in sorted(glob.glob(os.path.join(FOLDER, "0906[0-9][0-9][0-9][0-9][0-9][0-9]_*.pdf"))):
    txt = "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
    reg = (re.search(r"Registration #:\s*(\d{10})", txt) or [None, ""])[1]
    idate = (re.search(r"Inspection Date:\s*([\d/]+)", txt) or [None, ""])[1]
    itype = (re.search(r"Inspection Type:\s*(\w[\w\- ]*?)\s{2,}|Inspection Type:\s*(\w+)", txt) or [None, ""])
    itype = (itype[1] or itype[2] or "").strip() if itype[0] else ""
    units_total = (re.search(r"Total Units:\s*(\d+)", txt) or [None, ""])[1]
    building, rows, cur, sect = "", [], None, ""
    clean_units = 0

    def close(c):
        """An item runs from its ID line to the next ID line; the life-safety column (Yes/No, or Y/N in 2018) lands
        either on a line of its own or at the end of one of the item's lines, depending on the layout (Dec 13)."""
        ls, kept = "", []
        for x in c.pop("body"):
            t = re.match(r"^(.*?)\s*\b(Yes|No|Y|N)$", x)
            if t and not ls and (t.group(1) == "" or t.group(2) in ("Yes", "No")):
                ls = t.group(2); x = t.group(1)
            if x: kept.append(x)
        body = re.sub(r"\s+", " ", " ".join(kept)).strip()
        if c["area"] == "Building":                         # 2018: "Building 1 <address> Unit APT 1407, ..."
            bm = re.match(r"(\d+)\s*(.*)", body); c["building"] = "Building " + (bm.group(1) if bm else "")
            am = re.search(r"\b(Unit|Common|Exterior|Site|Basement|Roof|Building)\b", bm.group(2) if bm else body)
            c["area"] = am.group(1) if am else ""
        codes = [re.sub(r"\s+", "", re.sub(r"N\.J\.[AS]\.C?\.?", "", k)) for k in re.findall(r"\[([^\]]+)\]", body)]
        unit = re.match(r"\s*([\w\-]+)\s+(?:RENT|OWN)\b", body) or re.search(r"\bAPT\.?\s*#?\s*([\w\-]+)", body, re.I) or re.search(r"\bUNIT\s*#?\s*(?!APT)([\w\-]+)", body, re.I) or re.match(r"\s*([\w\-]+)\s*,\s*Floor", body)
        ten = re.match(r"\s*[\w\-]+\s+(RENT|OWN)\b", body)     # co-ops (Metropolis) mark each apartment rented or owner-occupied
        c.update(tenure=ten.group(1) if ten else "", unit=unit.group(1) if unit and c["area"].lower() == "unit" else "", code_section=codes[-1] if codes else "",
                 life_safety="Yes" if ls in ("Yes", "Y") else ("No" if ls else ""), text=re.sub(r"\[[^\]]+\]", "", body).strip()[:600])
        rows.append(c)

    for ln in txt.splitlines():
        u = ln.strip()
        if u in ("OPEN VIOLATIONS", "UNITS/AREAS WITH NO VIOLATIONS") or u.startswith("VIOLATIONS - REINSPECTION"):
            if cur: close(cur)
            sect, cur = u, None; continue
        if sect == "UNITS/AREAS WITH NO VIOLATIONS":
            clean_units += len(re.findall(r"\bAPT\b", u, re.I)); continue
        if sect != "OPEN VIOLATIONS": continue
        b = re.match(r"BUILDING - (.+?) - \d+ UNITS", u)          # 2024 layout: one heading per building
        if b:
            if cur: close(cur); cur = None
            building = b.group(1).strip(); continue
        m = re.match(r"^(\*?)(\d{7,8})\s+(\S+)\s*(.*)$", u)   # 2018 layout: 7-digit ids, "Building 1" after the id;
        # "*" before the id: an older violation id carried into this report (not fixed since an earlier inspection)
        if m:
            if cur: close(cur)
            cur = dict(file=os.path.basename(f), registration=reg, inspection_type=itype, inspection_date=idate,
                       building=building, violation_id=m.group(2), carried_over="Yes" if m.group(1) else "",
                       area=m.group(3), body=[m.group(4)])
            continue
        if cur is not None and not u.startswith("Page ") and "Violation ID" not in u and u not in ("Violation", "ID", "Safety", "Life", "Life Safety") \
                and not re.match(r"^(Bldg #|Violation ID)", u):
            cur["body"].append(u)
    if cur: close(cur)
    items += rows
    cited_units = {(r["building"], r["unit"]) for r in rows if r["unit"]}
    top = collections.Counter(r["code_section"] for r in rows).most_common(5)
    summ.append(dict(file=os.path.basename(f), registration=reg, inspection_type=itype, inspection_date=idate,
                     total_units=units_total, items=len(rows), carried_over_items=sum(r["carried_over"] == "Yes" for r in rows), life_safety_items=sum(r["life_safety"] == "Yes" for r in rows),
                     apartments_cited=len(cited_units), apartments_listed_clean=clean_units, top_code_sections="; ".join(f"{c} ({n})" for c, n in top)))
    print(f"{os.path.basename(f)}: {len(rows)} items, {summ[-1]['life_safety_items']} life safety, {len(cited_units)} apartments cited")
for name, data in (("dca_inspection_items.csv", items), ("dca_inspection_reports_summary.csv", summ)):
    if data:
        with open(name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
        print(name, len(data), "rows")
