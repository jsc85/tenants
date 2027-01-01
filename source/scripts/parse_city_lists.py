"""Parse the city's three published lists (PDFs) into city_lists/*.csv.

Usage:   python parse_city_lists.py APRA.pdf VACANT_LOT.pdf VACANT_BUILDING.pdf
Output:  city_lists/apra_list.csv, vacant_lot_list.csv, vacant_building_list.csv
         (row_id, house_no, street, block, lot, lot_id, owner, ward)
Rows are read from `pdftotext -layout`: row id, house number, street, block, lot (may hold a dot or suffix), owner, ward.
Note: the APRA list has a wrong block-lot for 145 Grant Ave (kept as printed).
"""
import csv, os, re, subprocess, sys

ROW = re.compile(r"^\s*(\d+)\s+(\S+(?: A)?)\s+(.+?)\s{2,}(\d{1,5}(?:\.\d+)?)\s+([\w.&-]+)\s+(.+?)\s+([A-F])\s*$")


def key(b, l):
    def part(x):
        x = x.strip()
        if "." in x:
            a, c = x.split(".", 1)
            return f"{int(a) if a.isdigit() else a}.{c}"
        return str(int(x)) if x.isdigit() else x
    return f"{part(b)}-{part(l)}"


def parse(pdf):
    txt = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    out, bad = [], []
    for line in txt.splitlines():
        if not line.strip() or line.lstrip().startswith(("Row ID", "Page")):
            continue
        m = ROW.match(line)
        if not m:
            if re.match(r"^\s*\d+\s", line):
                bad.append(line.strip())
            continue
        rid, no, st, b, l, own, w = m.groups()
        out.append(dict(row_id=rid, house_no=no, street=st.strip(), block=b, lot=l, lot_id=key(b, l),
                        owner=own.strip(), ward=w))
    return out, bad


if __name__ == "__main__":
    os.makedirs("city_lists", exist_ok=True)
    for pdf, name in zip(sys.argv[1:4], ("apra_list", "vacant_lot_list", "vacant_building_list")):
        rows, bad = parse(pdf)
        with open(f"city_lists/{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        print(f"{name}: {len(rows)} rows; unparsed {len(bad)}", bad[:3])
