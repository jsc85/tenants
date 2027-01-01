"""
Opening dates for buildings built since 2019 ("delink it from complaints, same for anything else that predates opening").

A building's opening date is, in order of preference:
  1. the first certificate of occupancy (temporary or final) the city issued for the lot (energov "Certificate-CO"
     cases with status CO Issued / TCO Issued, issued 2019 or later) - the date people can legally move in
  2. the state's initial-registration bill for its registration (dca_portal_results/*bills*.csv)
  3. Jan 1 of the year built
City code cases and SeeClickFix reports dated before the opening date are about the empty site, the construction or
the old building, so city_code_cases_summary.py and build_reports.py unlink them from the lot (the record is kept,
with no lot). Older buildings are not given an opening date.

Input:  jc_lot_portfolios.csv (from the previous run: year built, state registration), energov_pull/*records*.csv,
        dca_portal_results/*bills*.csv
Output: opening_dates.csv (lot_id, address, year_built, opened, source)
"""
import csv, glob, re
from datetime import date

L = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))


def yr(v):
    m = re.search(r"(\d{4})(?:\.0)?\s*$", str(v or ""))
    return int(m.group(1)) if m and 1800 <= int(m.group(1)) <= 2100 else None


def d10(v):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    if m:
        return date(*map(int, m.groups()))
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(v or ""))
    return date(int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else None


co = {}
for f in glob.glob("energov_pull/*records*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        if r.get("CaseType") != "Certificate-CO" or not re.match(r"T?CO Issued", r.get("CaseStatus") or ""):
            continue
        d = d10(r.get("IssueDate"))
        lid = r.get("_block_lot", "")
        if d and d.year >= 2019 and lid and (lid not in co or d < co[lid]):
            co[lid] = d
reg0 = {}
for f in glob.glob("dca_portal_results/*bills*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        if "Initial Registration" in (r.get("ultra_legacyassessmenttype") or ""):
            d = d10(r.get("ultra_billdate"))
            reg = r.get("bhi_registration", "")
            if d and (reg not in reg0 or d < reg0[reg]):
                reg0[reg] = d

# phased complexes on one lot: the tax year is the newest tower, the older ones were lived in for years
NO_OPENING = {"9501-23": "Journal Squared: towers opened 2017, 2019 and 2025 on one lot"}
out = []
for r in L:
    y = yr(r.get("year_built")) or yr(r.get("bhi_built"))
    if not y or y < 2019 or "proposed / under construction" in (r.get("units_source") or ""):
        continue
    lid = r["lot_id"]
    if lid in NO_OPENING:
        continue
    regs = [reg0[x] for x in (r.get("bhi_registrations") or "").replace(";", " ").split() if x in reg0]
    # the city's portal only has recent certificates, so a "first" one years after the building was finished or
    # registered is a later certificate (88 Regent: built 2022, registered, first portal CO 2026); used only when it
    # falls by the year after the year built and within a year of the state registration
    if lid in co and co[lid].year <= y + 1 and (not regs or (co[lid] - min(regs)).days <= 365):
        d, s = co[lid], "first certificate of occupancy (city)"
    elif regs and min(regs).year <= y + 1:      # a registration years after the build year is a late one (399 Halladay)
        d, s = min(regs), "state initial registration"
    else:
        d, s = date(y, 1, 1), "Jan 1 of year built"
    out.append(dict(lot_id=lid, address=r.get("address", ""), year_built=y, opened=d.isoformat(), source=s))
with open("opening_dates.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
import collections
print(f"opening_dates.csv: {len(out)} buildings built since 2019;", dict(collections.Counter(o["source"] for o in out)))
