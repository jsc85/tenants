"""
Severity of each building's latest state inspection, from the itemized reports (Dec 13).
Used by make_condition_score.py to weight the state counts .

Input:  research_files/dca_inspection_reports/dca_inspection_items.csv (parse_dca_inspection_reports.py),
        jc_lot_portfolios.csv (registrations per lot)
Rules:
  kind of problem    weight
    pests, leaks / mold, heat / hot water, electrical, structure / stairs, fire safety / exits,
    smoke / CO alarms, elevators                                     3
    walls / ceilings / floors / paint, plumbing fixtures, ventilation, other   1
    paperwork / postings                                             0.5
    no access                                                        0
  repeats count in full ( version; damping repeats with a square root favoured big
    buildings, which repeat codes simply by having more apartments; DAMP=1 still runs that version)
  carried-over items (marked * in the report: not fixed since an earlier inspection) count double
Output: out/report_severity_<date>.csv, one row per lot: report used, items, severity points, points per 10 homes,
        items by kind
Usage:  python make_report_severity.py 2026-12-12
"""
import collections, csv, math, os, re, sys

D = sys.argv[1] if len(sys.argv) > 1 else "2026-12-12"
SERIOUS = {"pests", "leaks / mold", "heat / hot water", "electrical", "structure / stairs", "fire safety / exits",
           "smoke / CO alarms", "elevators"}
W = {**{k: 3 for k in SERIOUS}, "paperwork / postings": 0.5, "no access": 0}


def kind(code, text):
    c, t = code or "", (text or "").lower()
    if c.startswith("5:10-1.10"): return "no access"
    if c.startswith(("5:10-1.12", "5:10-12.1(b)", "5:10-17.2")) or "post annual" in t: return "paperwork / postings"
    if re.search(r"rodent|roach|insect|vermin|infest|bed ?bug|mice", t) or c.startswith("5:10-10"): return "pests"
    if re.search(r"leak|mold|mildew|water damage|moisture", t): return "leaks / mold"
    if c.startswith("5:10-14") or "heat" in t or "hot water" in t: return "heat / hot water"
    if c.startswith("5:10-28"): return "smoke / CO alarms"
    if c.startswith(("5:70", "5:10-19", "5:10-20", "5:10-18")): return "fire safety / exits"
    if c.startswith("5:10-15") or re.search(r"electric|outlet|wiring", t): return "electrical"
    if c.startswith(("5:10-7", "5:10-9")) or re.search(r"structur|stair|railing|baluster", t): return "structure / stairs"
    if c.startswith("5:10-8"): return "walls, ceilings, floors, paint"
    if c.startswith("5:10-16"): return "ventilation"
    if c.startswith("5:10-21"): return "plumbing fixtures"
    if c.startswith("5:10-12"): return "elevators"
    return "other"


items = list(csv.DictReader(open("research_files/dca_inspection_reports/dca_inspection_items.csv", encoding="utf-8")))
# latest report per registration
def ymd(s):
    m = re.match(r"(\d+)/(\d+)/(\d{4})", s or ""); return (int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else (0, 0, 0)
latest = {}
for r in items:
    reg = r["registration"].zfill(10)
    if reg not in latest or ymd(r["inspection_date"]) > ymd(latest[reg][1]): latest[reg] = (r["file"], r["inspection_date"])
per = {}
for reg, (f, d) in latest.items():
    rs = [r for r in items if r["file"] == f]
    by = collections.Counter(); groups = collections.defaultdict(list)
    for r in rs:
        k = kind(r["code_section"], r["text"]); by[k] += 1; groups[(r["code_section"], k)].append(r)
    pts = 0.0
    # the state's own life-safety flag decides "serious" (x3), plus pests, leaks / mold
    # and heat / hot water whatever the flag; KINDS=1 runs the earlier code-based version (chain guards came out as fire
    # safety, an elevator mirror as an elevator problem)
    ser = mnr = 0
    for r in rs:
        k = kind(r["code_section"], r["text"])
        if k in ("no access", "paperwork / postings"): continue
        if r.get("life_safety") == "Yes" or k in ("pests", "leaks / mold", "heat / hot water"): ser += 1
        else: mnr += 1
    if os.environ.get("KINDS") != "1":
        for r in rs:
            k = kind(r["code_section"], r["text"])
            w = 0 if k == "no access" else 0.5 if k == "paperwork / postings" else \
                3 if (r.get("life_safety") == "Yes" or k in ("pests", "leaks / mold", "heat / hot water")) else 1
            pts += w * (2 if r.get("carried_over") == "Yes" else 1)
        groups = {}
    for (code, k), g in groups.items():
        n = len(g); co = sum(x.get("carried_over") == "Yes" for x in g)
        damp = math.sqrt(n) if os.environ.get("DAMP") == "1" else n   # repeats count in full (DAMP=1: sqrt)
        pts += W.get(k, 1) * damp * (1 + co / n)       # carried-over share doubles its part
    per[reg] = dict(report=f, report_date=d, report_items=len(rs), severity_points=round(pts, 1), serious_flagged=ser, minor_items=mnr,
                    serious_items=sum(v for k, v in by.items() if k in SERIOUS), **{f"n_{k}": by.get(k, 0) for k in
                    ["pests", "leaks / mold", "heat / hot water", "electrical", "structure / stairs", "fire safety / exits",
                     "smoke / CO alarms", "elevators", "walls, ceilings, floors, paint", "plumbing fixtures", "ventilation",
                     "paperwork / postings", "no access", "other"]})
import os
HOMES = {}
if os.path.exists(f"out/building_condition_scores_{D}.csv"):     # the score's home counts (merged lots, fixes)
    for r in csv.DictReader(open(f"out/building_condition_scores_{D}.csv", encoding="utf-8")):
        HOMES[r["lot_id"]] = r.get("homes_used")
out = []
for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
    regs = [x for x in (r.get("bhi_registrations") or "").replace(";", " ").split() if x in per]
    if not regs: continue
    agg = collections.Counter()
    for x in regs:
        for k, v in per[x].items():
            if isinstance(v, (int, float)): agg[k] += v
    try: homes = float(HOMES.get(r["lot_id"]) or r.get("units") or 0)
    except ValueError: homes = 0
    out.append(dict(lot_id=r["lot_id"], address=r.get("address", ""), reports="; ".join(per[x]["report"] for x in regs),
                    report_dates="; ".join(per[x]["report_date"] for x in regs), **{k: round(v, 1) for k, v in agg.items()},
                    severity_per_10_homes=round(10 * agg["severity_points"] / homes, 2) if homes else ""))
with open(f"out/report_severity_{D}.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(f"out/report_severity_{D}.csv: {len(out)} lots from {len(per)} registrations' latest reports")
