"""Pull lists for lots that the 2026-11-27 SeeClickFix file added to the map (lots with no report in the
v156 map), limited to what is not already held. Writes city_targets_17.csv, dca_portal_targets_tier24.csv,
county_targets_11.csv. Does not run any pull."""
import csv, glob, json, re, collections

def rows(p):
    try: return list(csv.DictReader(open(p, encoding="utf-8", errors="replace", newline="")))
    except Exception: return []

def old_map_lots(path):
    s = open(path, encoding="utf-8").read()
    for m in re.finditer(r'"pts":', s):
        arr, _ = json.JSONDecoder().raw_decode(s[m.end():])
        if arr and isinstance(arr[0], list) and len(arr[0]) == 8:
            return {p[4] for p in arr}

OLD = "/mnt/user-data/outputs/jc_map_backups/jc_housing_map_v156_2026-11-26.html"
oldlots = old_map_lots(OLD)
R = rows("jc_housing_reports_with_lots.csv"); B = {b["lot_id"]: b for b in rows("jc_housing_buildings.csv")}
brand = sorted({r["lot_id_best"] for r in R if r["lot_id_best"]} - oldlots)
WHY = "reported in the 2026-11-27 SeeClickFix file; lot had no report on the earlier map"

# ---- city (EnerGov) searches
done = set()
for p in glob.glob("energov_pull/*_done.csv"): done |= {r["lot_id"] for r in rows(p) if r.get("lot_id")}
have = {r.get("lot_id", "") for r in rows("city_code_cases_by_lot.csv")}
for p in ["opening_dates_energov_existing_2026-11-25.csv", "opening_dates_permit_check_2026-11-25.csv", "new_buildings_exemption_check_2026-11-24.csv"]:
    have |= {r.get("lot_id", "") for r in rows(p)}
TYPES = {"AVE", "AVENUE", "ST", "STREET", "BLVD", "DR", "DRIVE", "PL", "PLACE", "RD", "ROAD", "CT", "LN", "PKWY", "AV", "PLAZA", "TER", "WAY"}
def kw(addr):
    a = re.sub(r"[.,]", "", addr.upper()).split()
    if not a or not a[0][0].isdigit(): return "parcel"
    num = re.split(r"-", a[0])[0]
    name = a[1:]
    if len(name) > 1 and name[-1] in TYPES: name = name[:-1]      # drop the street type
    if name[:2] == ["M", "L"]: return num + " KING"
    prefix = name[:1] and name[0] in {"DE", "LA", "MC", "VAN", "WEST", "OLD", "ST", "MT", "NEW"} and len(name) > 1
    return " ".join([num] + name[:2 if prefix else 1])
def _u(l):
    try: return int(float(B[l]["units"] or 0))
    except Exception: return 0
brand3 = [l for l in brand if _u(l) >= 3]   # lots with 3+ homes only (smaller buildings are not researched)
city = [l for l in brand3 if l not in done and l not in have]
with open("city_targets_17.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["lot_id", "address", "keyword", "why"])
    for l in city:
        a = B[l]["address"]; w.writerow([l, a, kw(a), WHY + ", never searched in the city case system"])

# ---- DCA registrations not pulled and not already on a target tier
seen = set()
for p in glob.glob("dca_portal_results/*.csv") + glob.glob("source_data_2026-11-25/dca_portal_results_duplicates/*.csv"):
    seen |= {r["bhi_registration"].strip() for r in rows(p) if r.get("bhi_registration")}
tiered = set()
for p in glob.glob("dca_portal_targets*.csv"):
    if "tier24" not in p: tiered |= {r["bhi_registration"] for r in rows(p)}   # tier24 is this script's own output
dca = [r for r in rows("bhi_registry_jc.csv") if r["lot_id"] in set(brand3) and r["bhi_registration"] not in seen and "pid=" in r["url"]]   # includes ones already on an earlier tier list (noted in "why")
with open("dca_portal_targets_tier24.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["bhi_registration", "lot_id", "address", "pid", "why", "portfolio_id", "units", "status", "in_registry", "already_pulled"])
    for r in dca:
        w.writerow([r["bhi_registration"], r["lot_id"], r["address"], r["url"].split("pid=")[-1], WHY + ", state inspection page not pulled" + (" (also on an earlier tier list)" if r["bhi_registration"] in tiered else ""), B[r["lot_id"]].get("portfolio_id", ""), r["units"], r["status"], "yes", ""])

# ---- county index: owners of those lots not already in a county search (3+ homes, no condo associations)
def norm(s): return " ".join(re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split())
idx = set()
for p in glob.glob("county_index_results_*.csv"):
    for r in rows(p):
        for k in ("searched_name", "search_name", "name", "party", "party1", "party_name"):
            if r.get(k): idx.add(norm(r[k]))
for p in glob.glob("county_targets_*.csv"):
    if p.endswith("county_targets_11.csv"): continue   # this script's own output
    for r in rows(p):
        for n in r.get("search_names", "").split(";"):
            if n.strip(): idx.add(norm(n))
covered = lambda o: (not norm(o)) or any(norm(o) == n or norm(o) in n or n in norm(o) for n in idx if len(n) > 5)
cond = re.compile(r"CONDO|ASSOC|CO-?OP|TWS|OWNERS|APTS? CORP", re.I)
def clean(o):
    o = o.split("%")[0].strip(); o = re.sub(r"^C/O\s+", "", o, flags=re.I)
    if "," in o and not re.search(r"\b(LLC|L\.L\.C|INC|CO|CORP)\b", o, re.I):   # LAST, FIRST & CO-OWNER -> LAST FIRST
        o = o.split("&")[0]
    o = norm(o.replace(",", " ").replace(".", " ")).replace(" L L C", " LLC")
    return o.split(" LLC")[0] + " LLC" if " LLC" in o else o
county = []
for l in brand:
    b = B[l]; own = b.get("owner_as_listed") or b.get("owner") or ""; u = int(float(b["units"] or 0))
    if u >= 3 and not cond.search(own) and not covered(own): county.append((u, l, own, b))
county.sort(key=lambda x: -x[0])
with open("county_targets_11.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["priority", "purpose", "search_names", "address", "group", "lots", "homes", "what_to_pull"])
    for u, l, own, b in county:
        w.writerow([1 if u >= 100 else 2 if u >= 20 else 3, "owner of a building with a tenant report (2026-11-27 SeeClickFix file): mortgages, liens, foreclosures, links to other companies", clean(own), b["address"], b.get("portfolio_id", ""), 1, u, "index only first"])
print(len(brand), "new lots | city", len(city), "| dca", len(dca), "| county", len(county))
