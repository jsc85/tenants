"""One file per source in the source-data folder: city records, state inspection records, county records, lots, sales.
Combines what is already in the combined files with every newer pull in the working folders, and drops repeats.
The working folders (energov_pull/, dca_portal_results/, partner_inputs/) are not changed: the build reads those.
Usage: python consolidate_sources.py [folder with the old separate files, first run only]"""
import collections, csv, datetime, glob, hashlib, json, os, re, sys
csv.field_size_limit(10**9)
S = "out/source_data_2026-11-25"
OLD = sys.argv[1] if len(sys.argv) > 1 else None
MAN = f"{S}/files_combined.csv"
rd = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")))
DATES = {r["file"]: r["pulled"] for r in rd(MAN)} if os.path.exists(MAN) else {}
man = {r["file"]: r for r in rd(MAN)} if os.path.exists(MAN) else {}


def pulled(f):
    b = os.path.basename(f)
    if b not in DATES:
        m = re.findall(r"20\d\d-\d\d-\d\d", b)
        DATES[b] = m[-1] if m else datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat()
    return DATES[b]


def note(f, into, n):
    b = os.path.basename(f)
    man[b] = dict(file=b, combined_into=into, rows=n, pulled=pulled(f))


def write(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    print(f"{path[len(S)+1:]}: {len(rows):,} rows, {os.path.getsize(path)/1e6:.1f} MB")


def uniq(fs):                                   # same bytes twice = one file
    seen, out = set(), []
    for f in fs:
        h = hashlib.md5(open(f, "rb").read()).hexdigest()
        if h not in seen: seen.add(h); out.append(f)
    return out


join = lambda xs: "; ".join(dict.fromkeys(x for x in xs if x))

# ---- city portal: one row per case, newest pull wins
CITY = f"{S}/city_cases_energov/city_records.csv"
CC = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate", "FinalDate",
      "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
fs = glob.glob("energov_pull/**/*records*.csv", recursive=True) + glob.glob("energov_records/*.csv")
if OLD:
    b = f"{OLD}/rent_control_and_subsidy/"
    fs += [b + "energov_permits_and_pipeline/energov_pipeline.jsonl"] + glob.glob(b + "energov_certificates_of_occupancy/*.jsonl")
raw = []
if os.path.exists(CITY):
    for r in rd(CITY): raw.append((r["pulled"], r, r["lots_searched"].split("; "), r["addresses_searched"].split("; ")))
for f in uniq(fs):
    R = [json.loads(l) for l in open(f, encoding="utf-8")] if f.endswith(".jsonl") else rd(f)
    if not R or "CaseNumber" not in R[0]: print("   not case records:", f); continue
    note(f, "city_records.csv", len(R))
    for r in R:
        raw.append((pulled(f), {c: str(r[c]).strip() if r[c] is not None else "" for c in CC if c in r}, [str(r.get("_block_lot") or "")], [r.get("_address") or ""]))
nid = collections.defaultdict(set)
for _, r, _, _ in raw:
    if r.get("CaseId"): nid[r["CaseNumber"]].add(r["CaseId"].upper())
G = collections.defaultdict(list)
for x in raw:
    i = (x[1].get("CaseId") or "").upper() or (next(iter(nid[x[1]["CaseNumber"]])) if len(nid[x[1]["CaseNumber"]]) == 1 else "#" + x[1]["CaseNumber"])
    G[i].append(x)
out = []
for i, v in G.items():
    v.sort(key=lambda x: x[0], reverse=True)
    o = {}
    for _, r, _, _ in v:
        for c, val in r.items():
            if c in CC and c not in o: o[c] = val
    o["lots_searched"] = join(l for x in v for l in x[2]); o["addresses_searched"] = join(a for x in v for a in x[3]); o["pulled"] = v[0][0]
    out.append(o)
if os.path.exists("city_code_cases.csv"):       # our reading of the code cases, folded in instead of a second file
    K = collections.defaultdict(list)
    for r in rd("city_code_cases.csv"): K[r["case_number"]].append(r)
    for o in out:
        k = K.get(o["CaseNumber"])
        if k: o["our_kind"], o["our_topic"], o["our_lot"], o["our_note"] = (join(r[c] for r in k) for c in ("kind", "topic", "lot_id", "unlinked_reason"))
out.sort(key=lambda r: (r.get("CaseNumber", ""), r.get("CaseId", "")))
print("city rows read", len(raw)); write(CITY, CC + ["lots_searched", "addresses_searched", "pulled", "our_kind", "our_topic", "our_lot", "our_note"], out)
D = {}
DONE = f"{S}/city_cases_energov/city_lots_searched.csv"
for f in ([DONE] if os.path.exists(DONE) else []) + glob.glob("energov_pull/**/*_done.csv", recursive=True):
    R = rd(f)
    if f != DONE: note(f, "city_lots_searched.csv", len(R))
    for r in R:
        n = dict(lot_id=r["lot_id"], address=r["address"], records=r["records"], pulled=r.get("pulled") or pulled(f))
        if r["lot_id"] not in D or n["pulled"] > D[r["lot_id"]]["pulled"]: D[r["lot_id"]] = n
write(DONE, ["lot_id", "address", "records", "pulled"], sorted(D.values(), key=lambda r: r["lot_id"]))

# ---- state inspection pages: one file, one row per state record, newest pull wins
ST = f"{S}/state_inspection_pages/state_inspection_records.csv"
KIND = re.compile(r"_(bills|inspections|contacts|buildings|judgments)\.csv$")
best, cols, n = {}, ["record_type", "record_id", "bhi_registration", "pid"], 0
for r in (rd(ST) if os.path.exists(ST) else []): best[(r["record_type"], r["record_id"])] = r; cols += [c for c in r if c not in cols and c != "pulled"]
for f in uniq(sorted(glob.glob("dca_portal_results/**/dca_*.csv", recursive=True) + glob.glob(f"{S}/state_inspection_pages/dca_*.csv"))):
    k = KIND.search(f)
    if not k: continue
    R = rd(f); note(f, "state_inspection_records.csv", len(R)); n += len(R)
    for r in R:
        key = (k[1], r["record_id"]); r.update(record_type=k[1], pulled=pulled(f)); cols += [c for c in r if c not in cols and c != "pulled"]
        if key not in best or r["pulled"] > best[key]["pulled"]: best[key] = {**{c: v for c, v in best.get(key, {}).items() if c not in r}, **r}
print("state rows read", n); write(ST, cols + ["pulled"], sorted(best.values(), key=lambda r: (r["record_type"], r["bhi_registration"], r["record_id"])))

# ---- county register: one row per document and pair of names, whichever search found it
CO = f"{S}/county_register/county_records.csv"
HC = ["instrument", "record_date", "doc_type", "book_type", "book_page", "from_name", "to_name", "legal", "price_low", "price_high", "comments",
      "transaction_item_id", "names_searched", "other_searches"]
C = {}


def add(r, names=(), other=()):
    k = (r["instrument"], r["from_name"], r["to_name"], r["legal"])
    o = C.setdefault(k, {c: "" for c in HC} | {"_n": {}, "_o": {}})
    for c in HC[:12]:
        if r.get(c) and not o[c]: o[c] = r[c]
    o["_n"].update(dict.fromkeys(x for x in names if x)); o["_o"].update(dict.fromkeys(x for x in other if x))


def iso(d):
    m = re.match(r"(\d+)/(\d+)/(\d{4})", d or ""); return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}" if m else d


WHAT = [("consideration_100k", "price 100k+"), ("consideration_", "price search"), ("deed_prices", "price bands"), ("deeds_by_municipality", "deeds by the city"),
        ("deeds_20", "all deeds"), ("blocks_", "block search")]
if os.path.exists(CO):
    for r in rd(CO): add(r, r["names_searched"].split(" | "), r["other_searches"].split(" | "))
fs = [f for f in glob.glob("county_*.csv") if os.path.basename(f) not in man] + (glob.glob(f"{OLD}/county_register/*.csv") if OLD else [])
nr = 0
for f in uniq(fs):
    with open(f, encoding="utf-8-sig", errors="replace") as h: hd = next(csv.reader(h), [])
    if "transaction_item_id" in hd and "cross_party" in hd:
        R = rd(f); note(f, "county_records.csv", len(R)); nr += len(R)
        for r in R:
            a, b = (r["name"], r["cross_party"]) if r["party"] == "From" else (r["cross_party"], r["name"])
            add(dict(r, from_name=a, to_name=b, comments=""), [r["search_name"]])
    elif "InstrumentNumber" in hd:
        R = rd(f); note(f, "county_records.csv", len(R)); nr += len(R)
        w = next((x for p, x in WHAT if p in f), "other")
        for r in R:
            add(dict(instrument=r["InstrumentNumber"], record_date=iso(r["RecordDate"]), doc_type=r["DocTypeDescription"], book_type=r["BookType"], book_page=r["BookPage"],
                     from_name=r["DirectName"], to_name=r["IndirectName"], legal=r["DocLegalDescription"], comments=r["Comments"],
                     price_low=r.get("price_low", ""), price_high=r.get("price_high", "")), other=[w])
full = {(k[0], k[1], k[2]) for k in C if k[3]}   # the same entry with the lot left blank adds nothing
pr = {}
for o in C.values():
    if o["price_low"]: pr[o["instrument"]] = (o["price_low"], o["price_high"])
rows = []
blank = collections.defaultdict(lambda: ({}, {}))
for k, o in C.items():
    if not k[3] and k[:3] in full: blank[k[:3]][0].update(o["_n"]); blank[k[:3]][1].update(o["_o"])
for k, o in C.items():
    if not k[3] and k[:3] in full: continue
    if k[:3] in blank: o["_n"].update(blank[k[:3]][0]); o["_o"].update(blank[k[:3]][1])
    if o["instrument"] in pr: o["price_low"], o["price_high"] = pr[o["instrument"]]
    o["names_searched"], o["other_searches"] = " | ".join(sorted(o["_n"])), " | ".join(sorted(o["_o"])); rows.append(o)
rows.sort(key=lambda r: (r["record_date"], r["instrument"], r["from_name"], r["to_name"]))
print("county rows read", nr); write(CO, HC, rows)

# ---- lots: one table; sales: one table
P = "partner_inputs/"; T = f"{S}/partner_lot_tables/"
L = rd(P + "partner_lots.csv"); cols = list(L[0]); M = {r["block_lot"]: r for r in L}
B = rd(P + "partner_buildings.csv"); bc = [c for c in B[0] if c not in cols and c != "description"]
for r in B:
    if r["block_lot"] not in M: M[r["block_lot"]] = {c: r.get(c, "") for c in cols} | {"building_desc": r["description"]}; M[r["block_lot"]]["only_in"] = "building register"
    M[r["block_lot"]].update({c: r[c] for c in bc}); M[r["block_lot"]]["register_homes"] = r["homes"]
for r in rd(P + "jc_lot_neighborhoods.csv"): M[r["block_lot"]].update(neighborhood_source=r["neighborhood_source"], ward_source=r["ward_source"])
uc = {"zone": "unbuildable_zone", "group": "unbuildable_group", "reason": "unbuildable_reason", "source": "unbuildable_source", "rezoning_upside": "rezoning_upside", "public_owner": "public_owner"}
for r in rd(P + "jc_unbuildable_lots.csv"):
    if r["block_lot"] not in M: M[r["block_lot"]] = {c: r.get(c, "") for c in cols}; M[r["block_lot"]]["only_in"] = "unbuildable list"
    M[r["block_lot"]].update({n: r[c] for c, n in uc.items()})
write(T + "lots.csv", cols + ["register_homes"] + bc + ["neighborhood_source", "ward_source"] + list(uc.values()) + ["only_in"], list(M.values()))
X, seen = [], set()
for s in json.load(open(P + "partner_sales.json")):
    k = json.dumps({a: b for a, b in s.items() if a != "file"}, sort_keys=True)
    if k not in seen: seen.add(k); X.append({a: json.dumps(b) if isinstance(b, list) else b for a, b in s.items()})
write(T + "sales.csv", list(X[0]), X)
A = {}
for f in sorted(glob.glob(P + "planning_cases_*.csv")):
    for r in rd(f): A[r["lot_id"]] = r
write(T + "planning_cases.csv", list(dict.fromkeys(c for r in A.values() for c in r)), list(A.values()))
last = max(s["rec_date"] for s in X); pd = [r["record_date"] for r in rows if r["price_low"]]
print("state sales recorded to", last, "| county priced deeds from", min(pd), "| sales in both:", sum(d.replace("-", "")[2:] <= last for d in pd))
for f in glob.glob(P + "*"):
    b = os.path.basename(f)
    if os.path.isfile(f) and not re.match(r"partner_(lots|buildings|sales)|jc_lot_neigh|jc_unbuildable_lots\.csv|planning_cases_", b) and not (os.path.exists(T + b) and open(T + b, "rb").read() == open(f, "rb").read()):
        open(T + b, "wb").write(open(f, "rb").read())
write(MAN, ["file", "combined_into", "rows", "pulled"], sorted(man.values(), key=lambda r: (r["combined_into"], r["file"])))

# ---- repeated files anywhere in the folder: keep one copy
H = {}; gone = 0
for d, _, ff in os.walk(S):
    for f in sorted(ff):
        p = os.path.join(d, f); h = hashlib.md5(open(p, "rb").read()).hexdigest()
        if h in H and os.path.getsize(p) > 0: os.remove(p); gone += 1; print("   repeat removed:", p[len(S)+1:], "=", H[h])
        else: H[h] = p[len(S)+1:]
print("repeated files removed:", gone)
