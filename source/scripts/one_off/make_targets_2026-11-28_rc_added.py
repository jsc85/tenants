"""Pull lists for the buildings given a rent-control status on 2026-11-28 (22 newer buildings skipped by the "Assoc" bug, 66 older / no-year
buildings, 2 Chosen Condominium lots), limited to what is not already held. Writes city_targets_18.csv,
energov_parcel_targets_rc_added_2026-11-28.csv, dca_portal_targets_tier25.csv, county_targets_12.csv. Does not run any pull."""
import csv, glob, re
def rows(p):
    try: return list(csv.DictReader(open(p, encoding="utf-8", errors="replace", newline="")))
    except Exception: return []
LP = {r["lot_id"]: r for r in rows("jc_lot_portfolios.csv")}
before = {r["lot_id"] for r in rows("/tmp/ms26_before.csv")}
lots = ({r["lot_id"] for r in rows("rent_control_inputs/manual_status_2026-11-26.csv")} - before) | \
       {r["lot_id"] for f in ("rent_control_inputs/manual_status_2026-11-28.csv", "rent_control_inputs/manual_status_2026-11-28b.csv") for r in rows(f)}
lots = sorted(l for l in lots if l in LP)
WHY = "given a rent-control status on 2026-11-28 (was missing from the Rent control tab)"
st = {l: (LP[l]["rent_controlled_now"], LP[l]["rent_control_confidence"]) for l in lots}
def u(l):
    try: return int(float(LP[l]["units"] or 0))
    except Exception: return 0
TYPES = {"AVE","AVENUE","ST","STREET","BLVD","DR","DRIVE","PL","PLACE","RD","ROAD","CT","LN","PKWY","AV","PLAZA","TER","WAY"}
def kw(addr):
    a = re.sub(r"[.,]", "", addr.upper()).split()
    if not a or not a[0][0].isdigit(): return "parcel"
    num = re.split(r"-", a[0])[0]; name = a[1:]
    if len(name) > 1 and name[-1] in TYPES: name = name[:-1]
    if name[:2] == ["M", "L"]: return num + " KING"
    prefix = name[:1] and name[0] in {"DE","LA","MC","VAN","WEST","OLD","ST","MT","NEW"} and len(name) > 1
    return " ".join([num] + name[:2 if prefix else 1])
# ---- city case system
done = set()
for p in glob.glob("energov_pull/*_done.csv"): done |= {r["lot_id"] for r in rows(p) if r.get("lot_id")}
for p in ("city_targets_1.csv", "city_targets_2.csv"): done |= {r["lot_id"] for r in rows(p)}
have = {r.get("lot_id", "") for r in rows("city_code_cases_by_lot.csv")}
for p in ["opening_dates_energov_existing_2026-11-25.csv", "opening_dates_permit_check_2026-11-25.csv", "new_buildings_exemption_check_2026-11-24.csv"]:
    have |= {r.get("lot_id", "") for r in rows(p)}
city = [l for l in lots if l not in done and l not in have and not l.startswith("COUNT")]
with open("city_targets_18.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["lot_id", "address", "keyword", "why"])
    for l in city: w.writerow([l, LP[l]["address"], kw(LP[l]["address"]), WHY + ", never searched in the city case system"])
# ---- EnerGov parcel search (permits, certificates of occupancy, rent-control exemption cases): unclear or built 1987+ buildings not yet pulled
pulled = set()
for p in glob.glob("energov_pull/*_records.csv"): pulled |= {r.get("_block_lot", "") for r in rows(p)}
for p in glob.glob("energov_parcel_targets*.csv"):
    if "rc_added" not in p: pulled |= {r["lot_id"] for r in rows(p)}
ep = []
for l in lots:
    y = (LP[l]["year_built"] or "")[:4]; yy = int(y) if y.isdigit() else None
    if l in pulled: continue
    if st[l][0] == "unknown" or (yy and yy >= 1987) or (not yy and st[l][0] != "yes"):
        ep.append(l)
with open("energov_parcel_targets_rc_added_2026-11-28.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["priority", "lot_id", "address", "homes", "year_built", "status", "already_searched_in_energov", "why"])
    for l in sorted(ep, key=lambda l: (st[l][0] != "unknown", -u(l))):
        w.writerow([1 if st[l][0] == "unknown" else 2, l, LP[l]["address"], u(l), LP[l]["year_built"], st[l][0], "",
                    "unclear: look for a rent-control exemption case (RCE, Oct 2023 on), certificate of occupancy date and opening year" if st[l][0] == "unknown" else
                    "newer building (1987+): confirm certificate of occupancy date and look for a rent-control exemption case"])
# ---- DCA state inspection pages
seen = set()
for p in glob.glob("dca_portal_results/*.csv") + glob.glob("source_data_2026-11-25/dca_portal_results_duplicates/*.csv"):
    seen |= {r["bhi_registration"].strip() for r in rows(p) if r.get("bhi_registration")}
tiered = set()
for p in glob.glob("dca_portal_targets*.csv"):
    if "tier25" not in p: tiered |= {r["bhi_registration"] for r in rows(p)}
dca = [r for r in rows("bhi_registry_jc.csv") if r["lot_id"] in set(lots) and r["bhi_registration"] not in seen and "pid=" in r["url"]]
with open("dca_portal_targets_tier25.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["bhi_registration", "lot_id", "address", "pid", "why", "portfolio_id", "units", "status", "in_registry", "already_pulled"])
    for r in dca:
        L = LP[r["lot_id"]]
        w.writerow([r["bhi_registration"], r["lot_id"], r["address"], r["url"].split("pid=")[-1], WHY + ", state inspection page not pulled" + (" (also on an earlier tier list)" if r["bhi_registration"] in tiered else ""),
                    L["portfolio_id"], u(r["lot_id"]), st[r["lot_id"]][0], "yes", "no"])
# ---- county index: owner names not already searched (no condo associations)
def norm(s): return " ".join(re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split())
idx = set()
for p in glob.glob("county_index_results_*.csv"):
    for r in rows(p):
        for k in ("searched_name", "search_name", "name", "party", "party1", "party_name"):
            if r.get(k): idx.add(norm(r[k]))
for p in glob.glob("county_targets_*.csv"):
    if p.endswith("county_targets_12.csv"): continue
    for r in rows(p):
        for n in r.get("search_names", "").split(";"):
            if n.strip(): idx.add(norm(n))
covered = lambda o: (not norm(o)) or any(norm(o) == n or norm(o) in n or n in norm(o) for n in idx if len(n) > 5)
cond = re.compile(r"CONDO|\bCOND\b|\bCOA\b|HORIZONTAL|\bCO-?OP\b|HOMEOWNERS?|UNIT OWNERS?|\bTWS\b|APTS? CORP", re.I)
def clean(o):
    o = o.split("%")[0].strip(); o = re.sub(r"^C/O\s+", "", o, flags=re.I)
    if "," in o and not re.search(r"\b(LLC|L\.L\.C|INC|CO|CORP)\b", o, re.I): o = o.split("&")[0]
    o = norm(o.replace(",", " ").replace(".", " ")).replace(" L L C", " LLC")
    return o.split(" LLC")[0] + " LLC" if " LLC" in o else o
county = {}
for l in lots:
    own = LP[l]["owner_raw"] or LP[l]["owner"]
    if cond.search(own) or covered(own): continue
    n = clean(own); d = county.setdefault(n, [0, []]); d[0] += u(l); d[1].append(LP[l]["address"])
with open("county_targets_12.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["priority", "purpose", "search_names", "address", "group", "lots", "homes", "what_to_pull"])
    for n, (h, a) in sorted(county.items(), key=lambda x: -x[1][0]):
        w.writerow([1 if h >= 100 else 2 if h >= 20 else 3, "owner of a building given a rent-control status on 2026-11-28: mortgages, liens, foreclosures, links to other companies", n, "; ".join(a[:3]), "", len(a), h,
                    "mortgages, liens, foreclosures, deeds, links to other companies"])
print(len(lots), "lots | city", len(city), "| energov parcel", len(ep), "| dca", len(dca), "| county names", len(county))
