"""
Read the partner project's shared outputs (a separate Jersey City property-tax project on the same lots) for this project.
Only data files are read; none of the partner project's code is run.

    from partner_join import load_register, load_sales, plan_area_of
    REG = load_register("partner_inputs/partner_buildings.csv")   # lot_id -> homes, tax status, plan area, ...
    SALES = load_sales("partner_inputs/partner_sales.json")         # lot_id -> latest deed since 2019
    PLAN = plan_area_of("partner_inputs/redev.geojson", lots_geojson_path)   # lot_id -> (plan, zone)

Homes per lot. The partner project's "homes" counts only regularly taxed homes (it is a tax model), so a PILOT, abated or
exempt building shows 0; the count in the building description is used when larger. The partner project's register has one row per lot plus 17 rows for rental towers held as condo units
inside a shared lot (keys like 11603-3.02a, 9501-4.01C0001). The lot row counts only the lot's regularly
taxed part. A regularly taxed tower row repeats homes already in the lot row; a PILOT / abated tower row
adds homes the lot row leaves out. So: homes = max(lot row, sum of regular tower rows) + sum of PILOT tower rows.
  VYV 11603-3.02:        0 + (421 + 432)          = 853
  Journal Squared:       0 + (540 + 704 + 598)    = 1,842
  50/70/90 Columbus:     max(939, 1,476)          = 1,476
  1 / 33 Park View:      max(452, 452) + 448      = 900
"""
import collections, csv, json, os, re

STD_KEY = re.compile(r"^\d+(\.\d+)?-\d+(\.\d+)?$")


def _num(s):
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return 0


def load_register(path):
    if not os.path.exists(path):
        return {}
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    lots = {r["block_lot"]: r for r in rows if STD_KEY.match(r["block_lot"])}
    towers = collections.defaultdict(list)
    for r in rows:
        if not STD_KEY.match(r["block_lot"]):
            base = re.match(r"^(\d+(?:\.\d+)?-\d+(?:\.\d+)?)", r["block_lot"]).group(1)
            towers[base].append(r)
    out = {}
    for k, r in lots.items():
        t = towers.get(k, [])
        regular = sum(_num(x["rent_homes"]) for x in t if x["status"] != "pilot")
        pilot = sum(_num(x["rent_homes"]) for x in t if x["status"] == "pilot")
        # The partner project's "homes" counts regularly taxed homes only (PILOT / abated / exempt buildings show 0), so also
        # read the count in the building description: 30 & 40 Newport Pkwy "2-21S-B-A-752U" is 752 affordable homes.
        m = re.search(r"(\d+)\s*U(?![A-Z])", r["description"] or "")
        desc_homes = int(m.group(1)) if m else 0
        homes = max(max(_num(r["homes"]), regular) + pilot, desc_homes)
        out[k] = dict(
            homes=homes, homes_source=("SR1A/MOD-IV building register" + (" (incl. condo-unit rental towers)" if t else ""))
                                      if homes == max(_num(r["homes"]), regular) + pilot else "building description",
            rental_towers="; ".join(f'{x["rent_address"]} ({_num(x["rent_homes"])})' for x in t),
            tax_status=r["status"], tax_status_reason=r["status_reason"],
            plan_area=r["plan_area"] or next((x["rent_plan"] for x in t if x["rent_plan"]), ""),
            plan_area_source="SR1A/MOD-IV register" if r["plan_area"] else
                             ("SR1A/MOD-IV rent list (tower rows)" if any(x["rent_plan"] for x in t) else ""),
            pilot_end=r["pilot_end"], year_built=r["year_built"] if _num(r["year_built"]) > 1700 else "",
            ord_26_089_list={"Y": "yes", "X": "excluded"}.get(r["rent_list"], ""),
            ord_26_089_note=r["rent_excluded_why"], tax_class=r["class"], bill_2026=r["bill_2026"])
    return out


def _key_part(base, suf):
    base = (base or "").strip().lstrip("0") or "0"
    suf = (suf or "").strip().lstrip("0")
    return base + ("." + suf if suf else "")


def load_sales(path):
    """Latest deed per lot from the State's SR-1A sales files (deeds recorded 2019 on). No buyer or seller names."""
    if not os.path.exists(path):
        return {}
    best, count = {}, collections.Counter()
    for s in json.load(open(path)):
        if not (s.get("deed") or "").isdigit():
            continue
        yy, mm, dd = s["deed"][:2], s["deed"][2:4], s["deed"][4:6]
        year = 2000 + int(yy)
        if not 2000 <= year <= 2030:
            continue
        lots = [(s["block"], s.get("bsuf"), s["lot"], s.get("lsuf"))]
        for a in s.get("addl") or []:                   # extra lots on a multi-lot deed
            if isinstance(a, dict) and a.get("block") and a.get("lot"):
                lots.append((a["block"], a.get("bsuf"), a["lot"], a.get("lsuf")))
            elif isinstance(a, (list, tuple)) and len(a) >= 2:   # [block(+suffix), lot(+suffix), qualifier, value]
                b_, l_ = str(a[0]), str(a[1])
                lots.append((b_[:5], b_[5:], l_[:5], l_[5:]))
        lots = list(dict.fromkeys((b, bs or "", l, ls or "") for b, bs, l, ls in lots))
        date = f"{year}-{mm}-{dd}"
        for b, bs, l, ls in lots:
            k = f"{_key_part(b, bs)}-{_key_part(l, ls)}"
            count[k] += 1
            rec = dict(last_deed_date=date, last_deed_price=s.get("rep") or "",
                       last_deed_usable="yes" if s.get("un") == "U" else "no",
                       last_deed_nonusable_code=s.get("nu") if s.get("un") != "U" else "",
                       last_deed_condo_unit="yes" if (s.get("qual") or "").strip() else "")
            if k not in best or date > best[k]["last_deed_date"]:
                best[k] = rec
    for k in best:
        best[k]["deeds_since_2019"] = count[k]
    return best


def plan_area_of(redev_path, lots_geojson):
    """Redevelopment plan and zone holding most of each lot (point grid), from the city's plan layer."""
    if not os.path.exists(redev_path):
        return {}
    R = [f for f in json.load(open(redev_path))["features"] if f.get("geometry")]

    def rings(g):
        return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]

    def pin(r, x, y):
        c = False
        for i in range(len(r) - 1):
            x1, y1 = r[i][:2]; x2, y2 = r[i + 1][:2]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    plans = []
    for f in R:
        polys = rings(f["geometry"])
        xs = [p[0] for poly in polys for p in poly[0]]; ys = [p[1] for poly in polys for p in poly[0]]
        plans.append((f["properties"].get("RDP_NAME", ""), f["properties"].get("ZONES", ""), polys,
                      (min(xs), min(ys), max(xs), max(ys))))
    out = {}
    for f in json.load(open(lots_geojson))["features"]:
        p = f["properties"]; k = f'{p["block"]}-{p["lot"]}'
        ring = rings(f["geometry"])[0][0]
        xs = [q[0] for q in ring]; ys = [q[1] for q in ring]
        pts = [(min(xs) + (max(xs) - min(xs)) * (i + .5) / 5, min(ys) + (max(ys) - min(ys)) * (j + .5) / 5)
               for i in range(5) for j in range(5)]
        pts = [q for q in pts if pin(ring, *q)] or [(sum(xs) / len(xs), sum(ys) / len(ys))]
        votes = collections.Counter()
        for name, zone, polys, bb in plans:
            if bb[0] > max(xs) or bb[2] < min(xs) or bb[1] > max(ys) or bb[3] < min(ys):
                continue
            n = sum(1 for x, y in pts if any(pin(poly[0], x, y) for poly in polys))
            if n:
                votes[(name, zone)] += n
        if votes:
            (name, zone), n = votes.most_common(1)[0]
            if n * 2 >= len(pts):
                out[k] = (name, zone)
    return out


def load_neighborhoods(path="partner_inputs/jc_lot_neighborhoods.csv"):
    """the partner project's 49 settled neighborhood names per lot (jc_neighborhoods_handoff, Nov 3 2026)."""
    if not os.path.exists(path):
        return {}
    out = {r["block_lot"]: r["neighborhood"] for r in csv.DictReader(open(path, encoding="utf-8"))}
    lots = os.path.join(os.path.dirname(path), "partner_lots.csv")   # its lot table names a few lots the list lacks
    if os.path.exists(lots):
        for r in csv.DictReader(open(lots, encoding="utf-8")):
            if r["neighborhood"] and not out.get(r["block_lot"]):
                out[r["block_lot"]] = r["neighborhood"]
    return out


HOOD_RENAME = {"Palus Hook": "Paulus Hook", "Van Leer": "Lackawanna", "Hoboken Yards": "Lackawanna", "St Joes": "Hilltop",
               "St.Joes": "Hilltop", "St. Aedens": "County Plaza", "Resorvior": "Reservoir", "St Pauls": "Greenville",
               "Our Lady of Mercy": "Country Village", "St. Pete": "West Bergen", "Gregory Park": "Grove Street",
               "Harbor Place": "Liberty Harbor", "Metroplaza": "Hudson Exchange", "Powerhouse": "Powerhouse Arts District",
               "Village": "The Village", "Hackensack": "Hackensack Riverfront", "Washington Village": "Riverview",
               "Meadowlands": "Croxton"}


def hood_name(name):
    """A tax-map neighborhood name renamed the way the partner project's handoff does (for lots missing from its list)."""
    return HOOD_RENAME.get((name or "").strip(), (name or "").strip())


def load_lot_homes(path="partner_inputs/partner_lots.csv"):
    """the partner project's recounted homes per lot (population handoff, Nov 4 2026): existing and pipeline homes, with a
    building copied onto several lots already split across them. lot_id -> (existing, pipeline, multi_lot_id)."""
    if not os.path.exists(path):
        return {}
    f = lambda x: float(x or 0)
    return {r["block_lot"]: (f(r["homes_existing"]), f(r["homes_pipeline"]), r["multi_lot_building"])
            for r in csv.DictReader(open(path, encoding="utf-8"))}


def load_multi_lot_deeds(path):
    """Deeds that convey two or more lots: [(date, [lot_id, ...])]. One deed, one buyer."""
    if not os.path.exists(path):
        return []
    out = []
    for s in json.load(open(path)):
        if not (s.get("deed") or "").isdigit():
            continue
        lots = {f'{_key_part(s["block"], s.get("bsuf"))}-{_key_part(s["lot"], s.get("lsuf"))}'}
        for a in s.get("addl") or []:
            if isinstance(a, dict) and a.get("block") and a.get("lot"):
                lots.add(f'{_key_part(a["block"], a.get("bsuf"))}-{_key_part(a["lot"], a.get("lsuf"))}')
            elif isinstance(a, (list, tuple)) and len(a) >= 2:
                b_, l_ = str(a[0]), str(a[1])
                lots.add(f"{_key_part(b_[:5], b_[5:])}-{_key_part(l_[:5], l_[5:])}")
        if len(lots) > 1:
            d = s["deed"]
            out.append((f"20{d[:2]}-{d[2:4]}-{d[4:6]}", sorted(lots)))
    return out
