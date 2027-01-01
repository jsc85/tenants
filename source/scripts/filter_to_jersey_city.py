"""
Filter a large DCA statewide file (e.g. Raw Permit Data) down to Jersey City rows.

Works on .csv, .txt (tab or comma) and .xlsx / .xlsm (streamed, so a huge workbook doesn't fill memory).
A row is kept when any cell is exactly "Jersey City" / "JERSEY CITY" (any case), or a municipality code cell is 0906 / 906.

Usage:   python filter_to_jersey_city.py <big file> [output.csv]
Needs:   Python 3; for .xlsx also openpyxl  (pip install openpyxl)
Old .xls files: open in Excel and "Save As" .xlsx or .csv first.
"""
import csv, os, re, sys

src = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(os.path.basename(src))[0] + "_jersey_city.csv"
CODE_HEADER = re.compile(r"muni|mun\b|code|pmun|county.?muni", re.I)


def is_jc(row, code_cols):
    for i, v in enumerate(row):
        s = str(v).strip() if v is not None else ""
        if s.upper() in ("JERSEY CITY", "JERSEY CITY CITY", "JERSEY CITY, HUDSON") or s.upper().startswith("JERSEY CITY,"):
            return True
        if i in code_cols and s.lstrip("0") in ("906", "906.0"):
            return True
    return False


def rows_from(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                yield ws.title, list(r)
    else:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            sample = f.read(4096); f.seek(0)
            delim = "\t" if sample.count("\t") > sample.count(",") else ","
            for r in csv.reader(f, delimiter=delim):
                yield "", r


header, code_cols, kept, seen, sheet_hdr = None, set(), 0, 0, {}
with open(out, "w", newline="", encoding="utf-8") as fo:
    w = csv.writer(fo)
    for sheet, row in rows_from(src):
        seen += 1
        if sheet not in sheet_hdr:                                 # first non-empty row with 3+ text cells = header
            if sum(1 for v in row if isinstance(v, str) and v.strip()) >= 3:
                sheet_hdr[sheet] = row
                code_cols = {i for i, v in enumerate(row) if isinstance(v, str) and CODE_HEADER.search(v)}
                if header is None:
                    header = row
                    w.writerow((["sheet"] if sheet else []) + [("" if v is None else v) for v in row])
            continue
        if is_jc(row, code_cols):
            w.writerow(([sheet] if sheet else []) + [("" if v is None else v) for v in row])
            kept += 1
        if seen % 200000 == 0:
            print(f"  {seen:,} rows read, {kept:,} Jersey City rows kept")
print(f"done: {seen:,} rows read, {kept:,} Jersey City rows written to {out}")
