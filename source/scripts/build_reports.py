"""
Place SeeClickFix reports on Jersey City tax lots, then add owners, landlords and units.

Inputs: SeeClickFix pull CSV (from pull_jersey_city_seeclickfix.py)
         lots.geojson                (lot shapes, owners, units: jct.rbw.sh)
         ward_map.kml                (wards A-F)
         "Hudson 26 RE.txt"          (NJ MOD-IV tax list: condo/unit records for unit counts)
         jc_address_lookup.csv       (from build_address_lookup.py)
         jc_lot_portfolios.csv, jc_portfolios.csv, jc_mailing_address_flags.csv, owner_overrides.csv
                                     (from build_portfolios.py; optional on the first run)
Outputs: jc_housing_reports_with_lots.csv   one row per report: lot by map pin, lot by address, best lot,
                                            location check, owner and landlord
         jc_housing_buildings.csv           one row per building (lot) with reports

Usage (run order; build_portfolios.py reads the reports file for complaint counts):
    python build_address_lookup.py "Hudson 26 RE.txt" lots.geojson
    python build_reports.py jc_housing.csv lots.geojson ward_map.kml "Hudson 26 RE.txt"
    python build_portfolios.py lots.geojson jc_mailing_addresses.csv jc_housing_reports_with_lots.csv
    python build_reports.py jc_housing.csv lots.geojson ward_map.kml "Hudson 26 RE.txt"   # again, adds landlords
"""
from partner_join import load_neighborhoods, hood_name
_rov_path = "report_overrides.csv"
ROV = {}
import csv as _csv, os as _os
if _os.path.exists(_rov_path):
    ROV = {r["report_id"]: r for r in _csv.DictReader(open(_rov_path, encoding="utf-8"))}
HOODS = load_neighborhoods()
import collections, csv, datetime, json, math, os, re, statistics, sys
OPEN_D = {r["lot_id"]: r["opened"] for r in csv.DictReader(open("opening_dates.csv", encoding="utf-8"))} \
    if os.path.exists("opening_dates.csv") else {}
from match_address import Matcher

PULL, LOTS, KML, MODIV = sys.argv[1:5]
NEAREST_M = 25          # a pin within 25 m of a lot (sidewalk, street) is placed on that lot


# ------------------------------------------------------------------ geometry
def rings(geom):
    return [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]


def inside_ring(r, x, y):
    c = False
    for i in range(len(r) - 1):
        x1, y1 = r[i][:2]; x2, y2 = r[i + 1][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def inside(poly, x, y):
    return inside_ring(poly[0], x, y) and not any(inside_ring(h, x, y) for h in poly[1:])


KX = math.cos(math.radians(40.72))


def dist_m(r, x, y):
    best = 1e18
    for i in range(len(r) - 1):
        x1, y1 = r[i][:2]; x2, y2 = r[i + 1][:2]
        ax, ay, bx, by = (x1 - x) * KX, y1 - y, (x2 - x) * KX, y2 - y
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1)))
        best = min(best, (ax + t * dx) ** 2 + (ay + t * dy) ** 2)
    return math.sqrt(best) * 111000


feats = {}
CELL = 0.002
grid = collections.defaultdict(list)
for f in json.load(open(LOTS))["features"]:
    p = f["properties"]
    lid = f'{p["block"]}-{p["lot"]}'
    polys = rings(f["geometry"])
    xs = [q[0] for poly in polys for q in poly[0]]; ys = [q[1] for poly in polys for q in poly[0]]
    feats[lid] = dict(p=p, polys=polys, bb=(min(xs), min(ys), max(xs), max(ys)))
    for gx in range(math.floor(min(xs) / CELL), math.floor(max(xs) / CELL) + 1):
        for gy in range(math.floor(min(ys) / CELL), math.floor(max(ys) / CELL) + 1):
            grid[(gx, gy)].append(lid)


def locate(x, y):
    gx, gy = math.floor(x / CELL), math.floor(y / CELL)
    for lid in grid.get((gx, gy), []):
        F = feats[lid]; b = F["bb"]
        if b[0] <= x <= b[2] and b[1] <= y <= b[3] and any(inside(poly, x, y) for poly in F["polys"]):
            return lid, 0.0, "inside"
    best = (None, 1e9)
    for ix in (gx - 1, gx, gx + 1):
        for iy in (gy - 1, gy, gy + 1):
            for lid in grid.get((ix, iy), []):
                d = min(dist_m(poly[0], x, y) for poly in feats[lid]["polys"])
                if d < best[1]:
                    best = (lid, d)
    if best[0] and best[1] <= NEAREST_M:
        return best[0], round(best[1], 1), "nearest"
    return "", round(best[1], 1), "none"


# ------------------------------------------------------------------ wards
src = open(KML).read()
wards = {}
for name, coords in re.findall(r"<Placemark>\s*<name>(.*?)</name>.*?<coordinates>(.*?)</coordinates>", src, re.S):
    wards[name.split()[-1]] = [tuple(map(float, c.split(",")[:2])) for c in coords.split()]


def ward_of(x, y):
    for k, ring in wards.items():
        if inside_ring(ring, x, y):
            return k
    return ""


# ------------------------------------------------------------------ units from the tax list (condo / unit records)
def key_part(s):
    s = s.rstrip(); b, suf = s[:5].strip(), s[5:].strip()
    return (b.lstrip("0") or "0") + ("." + suf if suf else "")


unit_descs = collections.defaultdict(list)
for line in open(MODIV, encoding="latin-1"):
    if not line.startswith("0906"):
        continue
    q = line[22:33].strip()
    if not q or q.endswith("X"):          # no qualifier = the lot itself; "X" = exempt part of the same building
        continue
    unit_descs[f"{key_part(line[4:13])}-{key_part(line[13:22])}"].append(line[84:98].strip())


def tax_list_units(lid):
    ds = unit_descs.get(lid, [])
    ns = [int(m.group(1)) for d in ds for m in [re.search(r"(\d+)U\b", d)] if m]
    if not ns:
        return 0
    # one building repeated on every condo-unit record ("6U" x 6) vs. separate buildings (297U + 230U)
    return max(max(ns), len(ds)) if len(set(ns)) == 1 else sum(ns)


# ------------------------------------------------------------------ optional ownership files
def load(path, key):
    return {r[key]: r for r in csv.DictReader(open(path, encoding="utf-8"))} if os.path.exists(path) else {}


LP = load("jc_lot_portfolios.csv", "lot_id")
PF = load("jc_portfolios.csv", "portfolio_id")
FLAGS = load("jc_mailing_address_flags.csv", "mailing_key")
OV = load("owner_overrides.csv", "lot_id")
have_owners = bool(LP)

# ------------------------------------------------------------------ reports
matcher = Matcher("jc_address_lookup.csv")
TYPES = {"Tenant & Landlord Rights issue/Inquiry": "tenant_landlord", "Housing Repair/Maintenance Concern": "repair_maintenance",
         "Rent Control Status Request": "rent_control", "Illegal Apartment(s)": "illegal_apartment",
         "Short-Term Rental complaints/issues(AirBnB, etc)": "short_term_rental",
         "Health Conditions in Business or Residential": "health_conditions", "Rodent Infestation": "rodent_infestation",
         "Heat Complaint": "heat", "Hot Water Concern": "hot_water", "Broken Elevator": "broken_elevator",
         "Vacant Building/Lot": "vacant_building", "Lead-Based Paint Inspection Inquiry": "lead_paint",
         "Driveways": "driveways", "Tall Weeds/Grass": "tall_weeds",
         "Construction": "construction", "Other": "other", "Water Quality Issue": "water_quality", "Flooding": "flooding"}
out, cache = [], {}
for r in csv.DictReader(open(PULL, encoding="utf-8")):
    x, y = float(r["lng"]), float(r["lat"])
    pin, d, how = locate(x, y)
    m = cache.get(r["address"]) or cache.setdefault(r["address"], matcher.match(r["address"]))
    alot = m["lot_id"]
    same_block = alot and pin and alot.split("-")[0] == pin.split("-")[0]
    if alot and alot == pin:
        best, bsrc = pin, "both agree"
    elif alot and m["confidence"] == "high" and same_block:
        best, bsrc = alot, "address (map pin on next lot)"
    elif pin:
        best, bsrc = pin, "map pin"
    else:
        best, bsrc = alot, "address (no lot at map pin)"
    # needs a person to check: the address points to a different block, or the address can't be matched
    # and the pin landed on a lot whose street isn't the one typed
    check = ""
    if alot and pin and not same_block and alot != pin:
        check = "address and map pin point to different blocks"
    elif alot and pin and alot != pin and bsrc == "map pin":
        check = "address points to a neighboring lot (often a corner building)"
    elif m["number"] is None and pin:
        check = "no house number; placed by map pin"
    elif not alot and pin:
        lot_street = matcher.match((feats[pin]["p"].get("addr") or ""))["street"]
        if m["street"] and lot_street and m["street"] != lot_street:
            check = "address not found; pin is on a lot on another street"
        elif not m["street"]:
            check = "no usable address; placed by map pin"
    elif not best:
        check = "not placed"
    ro = ROV.get(r.get("id"), {})                       # reviewed scope / relocation (report_overrides.csv)
    if ro.get("move_to"):
        best, bsrc, check = ro["move_to"], "reviewed (report_overrides.csv)", ""
    # reports from before a new building opened are about the site or the construction: kept, with no lot (opening_dates.csv)
    if best and OPEN_D.get(best) and (r.get("created_at") or "")[:10] < OPEN_D[best]:
        best, bsrc, check = "", f"before the building opened ({OPEN_D[best]}); was lot {best}", ""
    p = feats.get(best, {}).get("p", {})
    row = dict(r)
    row["report_scope"] = ro.get("scope", "")
    # Ward: the lot's parcel ward (exact along streets; the ward map is half a block off in places). Parcels of
    # 6,000 m2+ can straddle a ward line (rail, highway, Route 440 tracts, Newport piers): use the ward map there.
    big = (p.get("area_sqft") or 0) >= 64583
    row.update(ward=(ward_of(x, y) if big or not p.get("ward") else p["ward"]) or p.get("ward", ""),
               ward_source="ward map (large parcel)" if big or not p.get("ward") else "parcel",
               request_type_short=TYPES.get(r["request_type"], ""),
               lot_id_by_map_pin=pin, map_pin_match=how, map_pin_distance_m=d,
               standardized_address=(f'{m["number"]} {m["street"]}' if m["number"] is not None else m["street"]),
               lot_id_by_address=alot, address_match=m["method"], address_match_confidence=m["confidence"],
               lot_id_best=best, lot_id_best_source=bsrc, needs_location_check=check,
               lot_address=p.get("addr", ""))
    if have_owners and best in LP:
        L = LP[best]; P = PF.get(L["portfolio_id"], {})
        multi = L["portfolio_lots"] and int(L["portfolio_lots"]) > 1
        row.update(building_name=OV.get(best, {}).get("building_name", ""), owner=L["owner"],
                   owner_as_listed=L["owner_raw"], owner_type=L["owner_type"],
                   portfolio_id=L["portfolio_id"] if multi else "", landlord=P.get("portfolio_name", "") if multi else "",
                   landlord_confidence=P.get("confidence", "") if multi else "")
    out.append(row)

with open("jc_housing_reports_with_lots.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
print(f"reports: {len(out)} | placed: {sum(1 for r in out if r['lot_id_best'])} | "
      f"best-lot source: {dict(collections.Counter(r['lot_id_best_source'] for r in out))} | "
      f"location checks: {sum(1 for r in out if r['needs_location_check'])}")
if not have_owners:
    print("No jc_lot_portfolios.csv yet: run build_portfolios.py, then this script again for owners and buildings.")
    sys.exit()

# ------------------------------------------------------------------ buildings
def dt(s):
    return datetime.datetime.fromisoformat(s) if s else None


by = collections.defaultdict(list)
for r in out:
    if r["lot_id_best"]:
        by[r["lot_id_best"]].append(r)
EXTRA = ["owner_occupied", "public_housing", "tenure", "manager", "manager_source", "licensed_facility",
         "affordable_development", "affordable_program", "affordable_units", "affordable_manager",
         "bhi_registrations", "bhi_units", "bhi_units_vs_ours", "bhi_status", "bhi_owner", "bhi_owner_vs_tax",
         "bhi_agent", "bhi_last_inspection", "bhi_built", "bhi_lead_local_inspection", "bhi_url",
         "permits", "last_permit_date", "alteration_permits", "new_construction_permits", "units_net_certified",
         "bhi_owner_portfolio", "dca_last_inspection", "dca_last_inspection_violations", "dca_inspection_history",
         "dca_max_violations", "dca_violations_since_2019", "dca_penalties_billed", "dca_continuing_violation_penalties",
         "dca_open_balance", "dca_written_off", "dca_open_judgments", "dca_open_judgment_amount", "dca_next_inspection_due",
         "city_housing_complaints", "city_housing_complaints_since_2021", "city_pest_complaints",
         "city_mold_leak_complaints", "city_heat_complaints", "city_open_housing_cases", "city_violation_notices", "city_summonses", "city_vacant_notices", "city_escalated_cases", "city_construction_code_cases",
         "city_zoning_code_cases", "city_vacant_property", "city_lead_safe_certificate", "city_last_housing_complaint",
         "subsidy_programs", "hud_assisted_units", "lihtc_low_income_units", "affordability_end_year",
         "fha_insured_now", "federal_rent_preemption", "njhmfa_regulated",
         "rent_controlled_now", "rent_control_reason", "rent_control_exemption", "rent_control_exemption_end",
         "rent_control_confidence"]
rows = []
for lid, rs in by.items():
    p = feats.get(lid, {}).get("p", {}); L = LP.get(lid, {}); o = OV.get(lid, {})
    multi = L.get("portfolio_lots") and int(L["portfolio_lots"]) > 1
    P = PF.get(L.get("portfolio_id", ""), {}) if multi else {}
    if L.get("units") and int(L["units"]):
        units, usrc = int(L["units"]), L.get("units_source", "")      # set in build_portfolios.py
    elif o.get("units_override"):
        units, usrc = int(o["units_override"]), "researched (owner_overrides.csv)"
    elif p.get("units"):
        units, usrc = int(p["units"]), "map data"
    else:
        units = tax_list_units(lid); usrc = "tax list unit records" if units else ""
    c = collections.Counter(r["request_type_short"] for r in rs)
    acks = [(dt(r["acknowledged_at"]) - dt(r["created_at"])).total_seconds() / 86400 for r in rs if r["acknowledged_at"]]
    fl = FLAGS.get(L.get("mailing_key", ""), {})
    rows.append({
        "lot_id": lid, "building_name": o.get("building_name", ""), "address": p.get("addr", ""),
        "ward": p.get("ward") or rs[0]["ward"], "neighborhood": HOODS.get(lid) or hood_name(p.get("hood")),
        "owner": L.get("owner", ""), "owner_as_listed": L.get("owner_raw", ""), "owner_type": L.get("owner_type", ""),
        "owner_source": o.get("source", "") or ("map data (jct.rbw.sh)" if L.get("owner_raw") else ""),
        "portfolio_id": L.get("portfolio_id", "") if multi else "", "landlord": P.get("portfolio_name", ""),
        "landlord_confidence": P.get("confidence", ""), "landlord_lots": P.get("lots", ""), "landlord_units": P.get("units", ""),
        "units": units or "", "units_source": usrc, "building": p.get("bldg_desc", ""),
        "year_built": L.get("year_built") or p.get("yr_built", "") or "",
        "tax_status": L.get("tax_status", ""), "redevelopment_plan": L.get("plan_area", ""),
        "plan_source": L.get("plan_area_source", ""), "last_deed_date": L.get("last_deed_date", ""),
        "deeds_since_2019": L.get("deeds_since_2019", ""),
        "reports": len(rs), "reports_per_100_units": round(100 * len(rs) / units, 1) if units else "",
        **{t: c.get(t, 0) for t in TYPES.values() if any(x["request_type_short"] == t for x in out)},
        "open_or_acknowledged": sum(1 for r in rs if r["status"] in ("Open", "Acknowledged")),
        "first_report": min(r["created_at"][:10] for r in rs), "last_report": max(r["created_at"][:10] for r in rs),
        "median_days_to_acknowledge": round(statistics.median(acks), 1) if acks else "",
        "reports_needing_location_check": sum(1 for r in rs if r["needs_location_check"]),
        "addresses_as_reported": "; ".join(sorted({re.sub(r",.*|\s+Jersey City.*", "", r["address"]) for r in rs}))[:200],
        "mailing_address_2026": L.get("mailing_raw", ""), "lots_at_mailing_address": fl.get("lots", ""),
        "owner_names_at_mailing_address": fl.get("owner_names", ""),
        "mailing_address_used_as_link": L.get("mailing_key_used_as_link", ""),
        # Nov 11-12: context carried from the lot file (build_portfolios.py)
        **{k: L.get(k, "") for k in EXTRA},
    })
rows.sort(key=lambda r: (-r["reports"], r["lot_id"]))
with open("jc_housing_buildings.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(f"buildings: {len(rows)} | with a landlord portfolio: {sum(1 for r in rows if r['landlord'])} | "
      f"units by source: {dict(collections.Counter(r['units_source'] or 'none' for r in rows))}")
