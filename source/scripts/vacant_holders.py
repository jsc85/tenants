"""Groups of linked owners holding many vacant or unbuilt lots (the Monticello pattern, citywide). INTERNAL.
Vacant/unbuilt lot: tax class 1 (vacant land), or on the city's vacant lot / vacant building / abandoned property list,
or a parking-lot / vacant-land building description. Public, religious and utility owners left out.
Writes vacant_holders_2026-11-25.csv (one row per group with 3+ such lots) and vacant_holders_lots_2026-11-25.csv."""
import csv, collections, json, re, sys
sys.path.insert(0, ".")
from partner_join import _key_part
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
M = {}
for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8")):
    M[r["block_lot"]] = r
def ml(lid):
    return M.get(lid) or M.get(lid.replace("-", "-")) or {}
lists = collections.defaultdict(set)
for name, tag in (("vacant_lot_list", "vacant lot list"), ("vacant_building_list", "vacant building list"), ("apra_list", "abandoned property list")):
    for r in csv.DictReader(open(f"city_lists/{name}.csv", encoding="utf-8")):
        if r["lot_id"]: lists[r["lot_id"]].add(tag)
PUBLIC = re.compile(r"JERSEY CITY|CITY OF|HOUSING AUTH|REDEVELOPMENT|STATE OF|COUNTY|BOARD OF ED|UNITED STATES|TRANSIT|PORT AUTH|"
                    r"PSE&G|PUBLIC SERVICE|CONRAIL|RAILROAD|RAILWAY|TURNPIKE|CHURCH|PARISH|DIOCESE|TEMPLE|MOSQUE|MASJID|"
                    r"CONGREGATION|CEMETERY|UNIVERSITY|COLLEGE|HOSPITAL|SCHOOL|SECRETARY OF HOUSING|VERIZON|UNITED WATER|SUEZ", re.I)
rows = []
for lid, r in L.items():
    m = ml(lid); cls = m.get("class", ""); desc = (r.get("building") or m.get("building_desc") or "").upper()
    why = []
    if cls == "1": why.append("vacant land (class 1)")
    if lists.get(lid): why += sorted(lists[lid])
    if re.search(r"PARKING|VACANT LAND|^VL\b", desc): why.append("parking / vacant land")
    if not why or PUBLIC.search(r["owner"] or ""): continue
    rows.append(dict(lot_id=lid, address=r["address"], neighborhood=r["neighborhood"], ward=r["ward"], owner=r["owner"],
                     owner_type=r["owner_type"], group=r["portfolio_id"], why="; ".join(dict.fromkeys(why)),
                     homes=r["units"], lot_sqft=m.get("lot_area_sqft", ""), approvals=(m.get("approvals") or "")[:80],
                     pipeline=m.get("homes_pipeline", ""), last_deed=r.get("last_deed_date", ""), plan=m.get("redevelopment_plan", "")))
G = collections.defaultdict(list)
for x in rows: G[x["group"] or "single:" + x["lot_id"]].append(x)
out = []
for g, xs in G.items():
    if len(xs) < 3: continue
    allg = [r for r in L.values() if r["portfolio_id"] == g]
    hoods = collections.Counter(x["neighborhood"] for x in xs)
    streets = collections.Counter(re.sub(r"^[\d\-\s½A-Z]*?(?=[A-Z]{3})", "", x["address"]).strip() for x in xs)
    owners = {x["owner"] for x in xs}
    appr = sum(1 for x in xs if x["approvals"] or float(x["pipeline"] or 0) > 0)
    sq = sum(float(x["lot_sqft"] or 0) for x in xs)
    deeds = sorted(x["last_deed"] for x in xs if x["last_deed"])
    out.append(dict(group=g, name=P.get(g, {}).get("portfolio_name", xs[0]["owner"]), confidence=P.get(g, {}).get("confidence", ""),
                    vacant_lots=len(xs), group_lots=len(allg), share_vacant=round(len(xs) / max(1, len(allg)), 2),
                    owner_names=len(owners), lot_sqft=int(sq), with_approvals_or_plans=appr,
                    on_city_lists=sum(1 for x in xs if "list" in x["why"]),
                    top_neighborhood=f"{hoods.most_common(1)[0][0]} ({hoods.most_common(1)[0][1]})",
                    top_street=f"{streets.most_common(1)[0][0]} ({streets.most_common(1)[0][1]})",
                    in_plan_areas=sum(1 for x in xs if x["plan"]), last_deeds=f"{deeds[0] if deeds else ''} .. {deeds[-1] if deeds else ''}"))
out.sort(key=lambda r: -r["vacant_lots"])
with open("vacant_holders_2026-11-25.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
with open("vacant_holders_lots_2026-11-25.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(sorted(rows, key=lambda x: (x["group"], x["lot_id"])))
print(len(rows), "vacant/unbuilt private lots;", len(out), "groups with 3+")
