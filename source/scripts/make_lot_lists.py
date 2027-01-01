"""Keeps the two handover lot lists in step with the current build: owner, owner type and group of every lot whose group
changed or that was sold (deed_owner_updates.csv). Other cells stay as first exported. Usage: python make_lot_lists.py DATE"""
import csv, json, sys
csv.field_size_limit(10**9); D = sys.argv[1]; A = "out/handover/analyses/"
R = lambda f: list(csv.DictReader(open(f, encoding="utf-8")))
P = {r["lot_id"]: r for r in R("jc_lot_portfolios.csv")}; Q = {r["portfolio_id"]: r for r in R("jc_portfolios.csv")}
S = {r["lot_id"] for r in R("deed_owner_updates.csv")}
name = lambda l: Q[P[l]["portfolio_id"]]["portfolio_name"] if P[l]["portfolio_id"] in Q and int(Q[P[l]["portfolio_id"]]["lots"]) > 1 else ""
def wr(f, rows):
    w = csv.DictWriter(open(f, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
f = f"jc_lots_with_groups_and_locations_{D}.csv"; X = R(A + f); n = 0
for r in X:
    l = r["lot_id"]; p = P[l]; b = dict(r)
    if r["group_id"] != p["portfolio_id"]: r["group_id"], r["group_name"] = p["portfolio_id"], name(l)
    elif r["group_name"]: r["group_name"] = name(l) or r["group_name"]
    if l in S: r["owner"], r["owner_type"] = p["owner"], p["owner_type"]
    r["homes"] = p["units"]; n += b != r
wr(A + f, X); wr("out/" + f, X)
f = f"jc_vacant_lots_{D}.csv"; V = R(A + f); L = {x["k"]: x for x in json.load(open("out/vacant_map_internal/lots.json"))}; G = {g["id"]: g["n"] for g in json.load(open("out/vacant_map_internal/groups.json"))}
m = 0
for r in V:
    l = L.get(r["lot_id"])
    if not l: continue
    b = dict(r)
    if r["owner"] != l["o"]: r["owner"] = l["o"]; r["owner_group"] = G.get(l["g"], l["o"]); r["owner_kind"] = {"co": "Company", "ind": "Individual"}.get(l["t"], r["owner_kind"])
    elif r["owner_group"] and l["g"] in G: r["owner_group"] = G[l["g"]]
    if r["lot_id"] in S: r["mailing"] = l.get("ma", "")
    r["last_deed"] = l.get("d") or r["last_deed"]; m += b != r
gone = [r["lot_id"] for r in V if r["lot_id"] not in L]; V = [r for r in V if r["lot_id"] in L]
lab = {}                                                       # map code -> label, learned from the rows already here
for r in V:
    for col, k in (("type", "c"), ("owner_kind", "t"), ("planning", "ab")): lab.setdefault((col, L[r["lot_id"]].get(k)), r[col])
for l in sorted(set(L) - {r["lot_id"] for r in V}):
    x = L[l]; e = dict.fromkeys(V[0], "")
    e.update(lot_id=l, address=x["a"], type=lab.get(("type", x["c"]), x["c"]), why_listed=x["why"], planning=lab.get(("planning", x.get("ab")), ""), approvals=x.get("ap", ""),
             homes_planned=x.get("pp") or "", owner=x["o"], owner_kind=lab.get(("owner_kind", x["t"]), ""), owner_group=G.get(x["g"], x["o"]), mailing=x.get("ma", ""), ward=x["w"],
             neighborhood=x["h"], acres=round(x["sq"] / 43560, 3) if x.get("sq") else "", zone=x.get("z", ""), redevelopment_plan=x.get("pl", ""), last_deed=x.get("d", ""))
    V.append(e)
print("off the vacant map:", gone)
wr(A + f, V); wr("out/" + f, V); print("lot list rows changed", n, "| vacant list rows changed", m, "| new vacant lots", set(L) - {r["lot_id"] for r in V})
