"""Follow-up lookups for lots that changed hands: what the city and state searches should cover next.
Reads the county price-search exports through deed_owner_updates.csv / deed_owner_review.csv. Writes
  city_targets_23.csv                    sold lots never searched in EnerGov: 5+ homes, planned sites, several lots bought by one company; then 3-4 homes
  dca_portal_targets_refresh2.csv        sold registered buildings (sold through Oct 31): new owner, officer and agent
  dca_portal_targets_refresh3_later.csv  same, sold Nov 1 or later: too soon for the state to show the buyer"""
import csv, glob, re, collections
csv.field_size_limit(10**9)
R = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig", errors="ignore")))
P = {r["lot_id"]: r for r in R("jc_lot_portfolios.csv")}
S = {}
for r in R("deed_owner_updates.csv") + [r for r in R("deed_owner_review.csv") if r["reason"] in ("already the owner shown", "owner already researched by hand")]:
    if r["lot_id"] in P: S[r["lot_id"]] = r
done = {(r.get("lot_id") or "") for f in glob.glob("energov_pull/*_done.csv") for r in R(f)}
CO = re.compile(r"\b(LLC|INC|CORP|LP|LTD)\b"); nm = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper())
n_by = collections.Counter(nm(r["buyer"]) for r in S.values() if CO.search(r["buyer"].upper()))
homes = lambda l: float(P[l]["units"] or 0); plan = lambda l: "proposed" in P[l]["units_source"]
def key(a):
    a = re.sub(r"\bM\.?L\.? KING\b", "ML", re.sub(r"\bMC ADOO\b", "MCADOO", re.sub(r"\bW\.(?=[A-Z])", "WEST ", a.upper())))   # as the city list writes them
    w = re.sub(r"[.,]", "", a.upper()).split(); n = re.match(r"\d+", w[0]).group(0) if w and re.match(r"\d+", w[0]) else ""
    st = [t for t in w[1:] if t not in ("&",) and not re.fullmatch(r"\d+(-\d+)?", t)]
    return " ".join([n] + st[:2 if st and len(st) > 1 and st[0] in ("WEST", "EAST", "OLD", "VAN", "ST", "W", "E") else 1]) if n and st else ""
city = []
for l, r in S.items():
    if l in done or not key(P[l]["address"]): continue
    multi = CO.search(r["buyer"].upper()) and n_by[nm(r["buyer"])] >= 2
    t = ("A: sold, 5+ homes", 1) if homes(l) >= 5 and not plan(l) else ("B: sold, homes planned", 1) if homes(l) and plan(l) else \
        ("C: one company bought several lots", 1) if multi else ("D: sold, 3-4 homes", 2) if homes(l) >= 3 else None
    if t: city.append(dict(lot_id=l, address=P[l]["address"], keyword=key(P[l]["address"]), why=f"sold {r['recorded']} to {r['buyer']}, never searched", tier=t[0], priority=t[1]))
city.sort(key=lambda r: (r["priority"], r["tier"], r["lot_id"]))
now, later = [], []
for l, r in S.items():
    if homes(l) < 3 or plan(l) or r["recorded"] < "2026-07-01": continue
    for g in [x.strip() for x in P[l]["bhi_registrations"].split(";") if x.strip()]:
        shown = P[l]["bhi_owner"]
        row = dict(bhi_registration=g, lot_id=l, address=P[l]["address"], pid=(re.search(r"pid=([0-9a-f-]+)", P[l].get("bhi_url") or "") or [0, ""])[1] if ";" not in P[l]["bhi_registrations"] else "",
                   why=f"sold {r['recorded']} to {r['buyer']}; state showed {shown or 'no owner'} in Nov", portfolio_id=P[l]["portfolio_id"], units=P[l]["units"], status=P[l].get("bhi_status", ""), in_registry="yes", already_pulled="")
        (later if r["recorded"] >= "2026-11-01" else now).append(row)
for f, rows in (("city_targets_23.csv", city), ("dca_portal_targets_refresh2.csv", now), ("dca_portal_targets_refresh3_later.csv", later)):
    rows.sort(key=lambda r: 0 if "priority" in r else -float(r["units"] or 0))
    w = csv.DictWriter(open(f, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f, len(rows), dict(collections.Counter(r.get("tier", "") for r in rows)))
