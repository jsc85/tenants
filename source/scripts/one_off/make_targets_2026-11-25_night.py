"""Next pull lists after the full rent-control list, the vacant-property and Weingarten searches (Nov 25, night).
  dca_portal_targets_tier21.csv  registered rentals of 5+ homes never pulled (after tier 20), plus vacant-property-list buildings
  city_targets_13.csv            EnerGov: 5+ home buildings never searched, vacant-property-list lots, distress tier 1-2 buildings
  city_targets_14.csv            EnerGov: vacant / unbuilt lots of the non-developer vacant holders (Jackson Hill first)
  county_targets_8.csv           county index: P1 distress tier 1-2 groups, P2 the 50 largest groups, P3 vacant holders in Jackson Hill / Bergen Hill, P4 other vacant holders"""
import csv, glob, collections, re, sys
sys.path.insert(0, ".")
from pull_county_index import clean_names
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
u = lambda l: int(float(L[l]["units"] or 0))
regs = set()
for f in glob.glob("dca_portal_results/*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        if r.get("bhi_registration"): regs.add(r["bhi_registration"])
regs |= {r["bhi_registration"] for r in csv.DictReader(open("dca_portal_targets_tier20.csv"))}
REG = collections.defaultdict(list)
for r in csv.DictReader(open("bhi_registry_jc.csv", encoding="utf-8")):
    if r["lot_id"] and r["status"].lower().startswith("active"): REG[r["lot_id"]].append(r)
eg = set()
for f in glob.glob("energov_pull/city_targets_*_done.csv") + glob.glob("energov_pull/city_targets_*_records.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        l = r.get("lot_id") or r.get("_block_lot")   # records files label lots _block_lot (city_targets_2 has no done file)
        if l: eg.add(l)
eg |= {r["lot_id"] for r in csv.DictReader(open("city_code_cases_by_lot.csv", encoding="utf-8"))}
vb = {r["lot_id"] for r in csv.DictReader(open("city_lists/vacant_building_list.csv")) if r["lot_id"]}
D = {r["group_id"]: r for r in csv.DictReader(open("distress_list_2026-11-25.csv"))}
dg = {g for g, r in D.items() if r["tier"][:1] in "12"}
VH = list(csv.DictReader(open("vacant_holders_lots_2026-11-25.csv")))
# DCA tier 21
rows = []
for l, rs in REG.items():
    if l not in L or any(x["bhi_registration"] in regs for x in rs): continue
    why = "rental of 5+ homes, never pulled" if u(l) >= 5 else ("on the city vacant property list" if l in vb else "")
    if not why: continue
    for x in rs:
        pid = x["url"].split("pid=")[-1] if "pid=" in x["url"] else ""
        if pid: rows.append(dict(bhi_registration=x["bhi_registration"], lot_id=l, address=x["address"], pid=pid, why=why,
                                 portfolio_id=L[l]["portfolio_id"], units=x["units"] or u(l), status=x["status"], in_registry="yes", already_pulled=""))
rows.sort(key=lambda r: -int(float(r["units"] or 0)))
with open("dca_portal_targets_tier21.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("tier21", len(rows), "registrations", len({r["lot_id"] for r in rows}), "lots", sum(int(float(r["units"] or 0)) for r in rows), "homes")
def kw(a):
    t = a.replace(".", "").split()
    if len(t) < 2 or not re.match(r"\d", t[0]): return "parcel"
    n = re.match(r"\d+", t[0]).group(0); s = t[1]
    if s in ("WEST", "EAST", "NORTH", "SOUTH", "JOHN", "DR", "MARTIN", "ST", "MC", "VAN", "DE") and len(t) > 2: s = t[1] + " " + t[2]
    return f"{n} {s}"
def write_city(name, items):
    with open(name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["lot_id", "address", "keyword", "why"])
        for l, why in items: w.writerow([l, L[l]["address"], kw(L[l]["address"]), why])
    print(name, len(items), "lots", sum(u(l) for l, _ in items), "homes")
c13 = {}
for l in L:
    if l in eg: continue
    if l in vb: c13[l] = "on the city vacant property list, never searched"
    elif u(l) >= 5: c13[l] = f"{u(l)} homes, never searched"
    elif L[l]["portfolio_id"] in dg and u(l) >= 1: c13[l] = "distress tier 1-2 group building, never searched"
write_city("city_targets_13.csv", sorted(c13.items(), key=lambda kv: -u(kv[0])))
order = {"Jackson Hill North": 0, "Jackson Hill South": 0, "Bergen Hill": 1}
c14 = [(x["lot_id"], "vacant / unbuilt lot of a multi-lot holder (" + x["neighborhood"] + "), never searched") for x in VH
       if x["lot_id"] not in eg and x["lot_id"] not in c13 and x["group"] and int(P.get(x["group"], {}).get("lots", 1) or 1) >= 3]
c14.sort(key=lambda kv: (order.get(L[kv[0]]["neighborhood"], 2), L[kv[0]]["portfolio_id"]))
write_city("city_targets_14.csv", c14)
# county 8
S = set()
for f in glob.glob("county_targets_[1-9].csv"):   # all earlier lists (a list never skips itself)
    for r in csv.DictReader(open(f, encoding="utf-8")): S.update(clean_names(r["search_names"]))
for r in csv.DictReader(open(sorted(glob.glob("county_index_results_2026-11-25*.csv"))[-1], encoding="utf-8")): S.add(r["search_name"])
BANK = re.compile(r"BANK|MORTGAGE|SAVINGS|FEDERAL NATIONAL|SECRETARY OF HOUSING|TRUST NATIONAL", re.I)
top = {x["portfolio_id"] for x in sorted(P.values(), key=lambda x: -int(x["units"] or 0))[:50]}
vhg = {x["group"] for x in VH if x["group"]}
vhj = {x["group"] for x in VH if x["group"] and x["neighborhood"] in ("Jackson Hill North", "Jackson Hill South", "Bergen Hill")}
G = collections.defaultdict(list)
for l, r in L.items():
    if r["owner_type"] == "company" and r["portfolio_id"]: G[r["portfolio_id"]].append(r)
out = []
for g, rs in G.items():
    pr = 1 if g in dg else 2 if g in top else 3 if g in vhj else 4 if g in vhg else None
    if not pr: continue
    names = []
    for r in rs:
        for c in clean_names(r["owner"]):
            if c not in S and len(c.split()) >= 2 and not BANK.search(c) and "COND" not in c and c not in names: names.append(c)
    if not names: continue
    why = {1: "distress list tier 1-2 group: its other companies", 2: "one of the 50 largest groups: its other companies",
           3: "vacant land holder in Jackson Hill / Bergen Hill (Monticello pattern test)", 4: "vacant land holder elsewhere (Monticello pattern test)"}[pr]
    out.append(dict(priority=pr, purpose=why + "; liens, foreclosures, lenders, links", search_names="; ".join(names),
                    address=rs[0]["address"] if len(rs) == 1 else "", group=g + " " + P.get(g, {}).get("portfolio_name", rs[0]["owner"]), lots=len(rs),
                    homes=sum(int(float(r["units"] or 0)) for r in rs), what_to_pull="index only first"))
out.sort(key=lambda r: (r["priority"], -r["homes"]))
with open("county_targets_8.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
for p in (1, 2, 3, 4):
    rr = [r for r in out if r["priority"] == p]
    print("county P", p, len(rr), "groups", sum(len(r["search_names"].split("; ")) for r in rr), "names")
