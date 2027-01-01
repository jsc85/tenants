"""Which owners on a target list have a county deed recorded after June 30, 2026?
1) reads the county name searches already held; 2) lists the owner names still to search (Dec 22)."""
import csv, re, collections, glob, sys, pickle
csv.field_size_limit(10**9)
from pull_county_index import clean_names, search_names, search_core, search_variants
SINCE = "2026-07-01"
T = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
P = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
rows, seen = [], set(); last = collections.defaultdict(str); snames = set()
import county_records
held = ["all"]
for f in held:
    for r in county_records.index_rows():
        if "tower" not in f and "shram" not in f and "tay_" not in f: snames.add(r["search_name"].upper())
        if r["record_date"] >= SINCE:
            k = (r["instrument"], r["party"], r["name"], r["cross_party"], r["legal"])
            if k not in seen: seen.add(k); rows.append(r)
def lots(legal):
    m = re.search(r"Lot:\s*(.*?)\s*T?\s*Bl?k:\s*([^A-Za-z]*?)\s*(?:Muni|Address|$|[A-Z])", legal or "")
    if not m: return set()
    ls = re.findall(r"\d+(?:\.\d+)?", m.group(1)); bs = re.findall(r"\d+(?:\.\d+)?", m.group(2))
    return {f"{b}-{l}" for b in bs for l in ls}
norm = lambda s: re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"[.,']", " ", (s or "").upper())); sq = lambda s: re.sub(r"\s+", " ", norm(s)).strip()
if __name__ == "__main__":
    print("recent rows", len(rows), collections.Counter(r["doc_type"] for r in rows).most_common(14)); print("held names", len(snames))
    for r in rows[:4]: print(r["legal"], lots(r["legal"]))
    print("no lot parsed", sum(not lots(r["legal"]) for r in rows if "DEED" in r["doc_type"]), "of", sum("DEED" in r["doc_type"] for r in rows)); print([r["legal"] for r in rows if "DEED" in r["doc_type"] and not lots(r["legal"])][:8])
