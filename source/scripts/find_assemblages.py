"""Land assemblages: one private owner (a landlord group, or one owner name where there is no group)
holding 3+ lots that touch, whether the run is complete or has gaps, as on Nevin St (block 15004, where 14 Nevin
sits between the neighboring owners' lots).
  touching  two lot outlines share at least MIN_EDGE metres of boundary (corner touches do not count).
  gap       a lot held by someone else that shares an edge with two of the owner's lots which do not touch each other,
            so it sits between them. Gaps join the owner's lots into one assemblage.
  kept      3+ of the owner's own lots in one connected run (gaps included), and at least one of them on the vacant-lot
            map (vacant land, parking, vacant or abandoned building, unbuilt, little building value), so a finished
            complex of built lots is not counted.
Public bodies, institutions and condo associations are not owners here (they can still be gaps).
Run by build_vacant_map.py (as part of run_all.sh); on its own: python3 find_assemblages.py <lots.geojson>  -> assemblages.csv (one row per lot: owned or gap)
       and assemblage_summary.csv (one row per assemblage)."""
import csv, json, sys, re, collections, math
from shapely.geometry import shape
from shapely.strtree import STRtree
G = globals().get("G_IN") or sys.argv[1]           # build_vacant_map.py runs this with runpy and passes G_IN / VMAP_IN
MIN_EDGE = 3.0                                     # metres of shared boundary
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
VMAP = globals().get("VMAP_IN") or {x["k"]: x["c"] for x in json.load(open("out/vacant_map_internal/lots.json"))}
LAT = 40.72; MX, MY = 111320 * math.cos(math.radians(LAT)), 110540     # degrees -> metres
geo = {}
for f in json.load(open(G))["features"]:
    p = f["properties"]; lid = f"{p['block']}-{p['lot']}"
    if f["geometry"] and lid in L:
        try:
            s = shape(f["geometry"])
            geo[lid] = s if s.is_valid else s.buffer(0)
        except Exception:
            pass
for _x in (globals().get("EXCL_IN") or ()):          # piers, water and parkland (build_vacant_map.py) are never part of a run
    geo.pop(_x, None)
ids = list(geo); tree = STRtree([geo[i] for i in ids])
E = 1.0 / MX                                       # about 1 m in degrees
def edge(a, b):
    """Shared boundary length in metres (the overlap of 1 m buffers, divided by 2 m)."""
    x = geo[a].buffer(E).intersection(geo[b].buffer(E))
    if x.is_empty: return 0.0
    return x.area * MX * MY / 2.0
nbr = collections.defaultdict(dict)
for i, a in enumerate(ids):
    for j in tree.query(geo[a].buffer(E)):
        b = ids[j]
        if b <= a: continue
        e = edge(a, b)
        if e >= MIN_EDGE: nbr[a][b] = nbr[b][a] = round(e, 1)
SKIPT = {"government/utility", "institution", "condo/association"}
def okey(r):
    if r["owner_type"] in SKIPT: return ""
    return r["portfolio_id"] or ("name:" + (r["owner"] or "").strip())
own = collections.defaultdict(set)
for lid, r in L.items():
    k = okey(r)
    if k and k != "name:" and lid in geo: own[k].add(lid)
rows, summ, n = [], [], 0
for k, S in own.items():
    if len(S) < 3: continue
    gaps = {}
    for a in S:
        for g in nbr[a]:
            if g in S or g in gaps: continue
            touch = [x for x in nbr[g] if x in S]
            # between two of the owner's lots that do not touch, and not much bigger than them (a large building
            # behind a row of lots touches several of them without sitting between them)
            if any(y not in nbr[x] for x in touch for y in touch if x < y) and geo[g].area <= 1.5 * max(geo[x].area for x in touch):
                gaps[g] = touch
    nodes = S | set(gaps)
    seen = set()
    for s0 in sorted(S):
        if s0 in seen: continue
        comp, st = set(), [s0]
        while st:
            x = st.pop()
            if x in comp: continue
            comp.add(x); st += [y for y in nbr[x] if y in nodes and y not in comp]
        seen |= comp
        mine = sorted(comp & S); gp = sorted(comp - S)
        gp = [g for g in gp if len([x for x in gaps[g] if x in comp]) >= 2]
        if len(mine) < 3 or not any(x in VMAP for x in mine): continue
        n += 1; aid = f"A{n:03d}"
        p_ = P.get(k, {}); name = p_.get("portfolio_name") or k.replace("name:", "")
        blocks = sorted({x.split("-")[0] for x in mine + gp})
        sq = sum(geo[x].area * MX * MY for x in mine + gp) * 10.7639
        for x in mine + gp:
            r = L[x]
            rows.append(dict(assemblage=aid, role="owned" if x in S else "gap", lot_id=x, address=r["address"], owner=r["owner"],
                             owner_type=r["owner_type"], group=r["portfolio_id"], units=r["units"], last_deed=r["last_deed_date"],
                             on_vacant_map=VMAP.get(x, ""), assembler=name, assembler_key=k))
        summ.append(dict(assemblage=aid, assembler=name, assembler_key=k, blocks=" ".join(blocks), owned_lots=len(mine), gap_lots=len(gp),
                         vacant_map_lots=sum(1 for x in mine if x in VMAP), acres=round(sq / 43560, 2),
                         homes_now=int(sum(float(L[x]["units"] or 0) for x in mine)),
                         last_deed=max((L[x]["last_deed_date"] for x in mine if L[x]["last_deed_date"]), default=""),
                         addresses="; ".join(L[x]["address"] for x in mine)[:300],
                         gaps="; ".join(f"{L[g]['address']} ({L[g]['owner']})" for g in gp)[:400]))
summ.sort(key=lambda s: (-s["owned_lots"] - s["gap_lots"], s["assemblage"]))
# number by size so A001 is the largest
ren = {s["assemblage"]: f"A{i + 1:03d}" for i, s in enumerate(summ)}
for s in summ: s["assemblage"] = ren[s["assemblage"]]
for r in rows: r["assemblage"] = ren[r["assemblage"]]
rows.sort(key=lambda r: (r["assemblage"], r["role"] != "owned", r["lot_id"]))
for fn, data in (("assemblages.csv", rows), ("assemblage_summary.csv", summ)):
    w = csv.DictWriter(open(fn, "w", newline="", encoding="utf-8"), fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
print("assemblages", len(summ), "| with gaps", sum(1 for s in summ if s["gap_lots"]), "| owned lots", sum(s["owned_lots"] for s in summ),
      "| gap lots", sum(s["gap_lots"] for s in summ))
