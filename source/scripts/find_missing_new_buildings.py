"""Newer buildings (built 1987+, 5+ homes) that are in our lot data but have no rent-control status, so are missing from the
Rent control tab. Excludes condo associations / unit owners, public housing, and lots with no building yet.
Writes missing_new_buildings.csv (review list)."""
import csv, collections, re, sys

r = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
pl = {x["block_lot"]: x for x in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}


import os
# lots already given a status by make_new_building_status.py stay in this list, so that script can be re-run
KEEP = {x["lot_id"] for x in csv.DictReader(open("rent_control_inputs/manual_status_2026-11-26.csv", encoding="utf-8"))} \
    if os.path.exists("rent_control_inputs/manual_status_2026-11-26.csv") else set()


def n(x):
    try:
        return int(float(x))
    except Exception:
        return 0


NOTBUILT = re.compile(r"^\s*(PR\.|PROP|PR\b|FOUNDATION|VACANT|PAVED|PARKING|MISC)", re.I)
rows = []
for x in r:
    if x["rent_controlled_now"] and x["lot_id"] not in KEEP:
        continue
    u = n(x["units"]); y = x["year_built"]
    yy = int(y[:4]) if y[:4].isdigit() else None
    ysrc = x["year_source"][:40]
    if not yy:                                              # no tax-record year: use the state registry's build year (MM/YYYY)
        _b = re.search(r"(1[6-9]|20)\d\d", x["bhi_built"] or "")
        if _b: yy = int(_b.group(0)); ysrc = "state registry (tax record has no year)"
    if u < 5 or not yy or yy < 1987:
        continue
    o = x["owner"]
    if x["public_housing"] or "HOUSING AUTHORITY" in o or NOTBUILT.search(x["building"]):
        continue
    if re.search(r"\.\d{3}$", x["lot_id"]) and x["owner_type"] == "individual":
        continue
    assoc = bool(re.search(r"CONDO|\bCOND\b|\bCOA\b|HORIZONTAL|\bCO-?OP\b|HOMEOWNERS?|UNIT OWNERS?", o))   # "ASSOC" alone is an LLC ("Associates"), not a condo association
    p = pl.get(x["lot_id"], {})
    rows.append(dict(lot_id=x["lot_id"], address=x["address"], homes=u, year_built=yy, year_source=ysrc,
                     owner=o, building=x["building"], condo_assoc=int(assoc), registered=int(bool(x["bhi_registrations"])),
                     plan=(p.get("redevelopment_plan") or "").strip() or x["plan_area"], plan_adopted=(p.get("plan_adopted") or "")[:4]))
w = csv.DictWriter(open("missing_new_buildings.csv", "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]))
w.writeheader(); w.writerows(rows)
print(len(rows), collections.Counter((x["condo_assoc"], x["registered"]) for x in rows))
for x in sorted(rows, key=lambda x: (x["condo_assoc"], -x["homes"])):
    print("A" if x["condo_assoc"] else " ", x["lot_id"], x["address"][:24], x["homes"], x["year_built"], x["plan"][:20], x["plan_adopted"],
          x["owner"][:24], "R" if x["registered"] else "-", x["building"][:10], x["year_source"][:16])
