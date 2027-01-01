"""Remap city records (code cases, vacant / abandoned lists) whose lot number is no longer on the tax list (retired after
a lot merge or split, or mistyped) to the current lot at the same address. Writes city_lot_remap.csv
(old_lot_id, address, new_lot_id, basis); city_code_cases_summary.py and the city_lists readers apply it."""
import csv, re, collections, sys
csv.field_size_limit(10**9)
L = {x["lot_id"]: x for x in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
M = {r["block_lot"]: r for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}
LOTS = set(L) | set(M)
TY = r"\b(AVENUE|AVE|AV|STREET|ST|PLACE|PL|DRIVE|DR|BOULEVARD|BLVD|COURT|CT|ROAD|RD|TERRACE|TER|WAY|PLAZA|LANE|LN)\b"
ORD = {"FIRST": "1ST", "SECOND": "2ND", "THIRD": "3RD", "FOURTH": "4TH", "FIFTH": "5TH", "SIXTH": "6TH", "SEVENTH": "7TH",
       "EIGHTH": "8TH", "NINTH": "9TH", "TENTH": "10TH", "ELEVENTH": "11TH", "TWELFTH": "12TH"}
def parse(a):
    a = re.sub(r"JERSEY CITY.*|,.*|\bUNIT\b.*|#.*|\bAPT\b.*", "", (a or "").upper()).replace(".", " ")
    a = re.sub(r"\bM\s*L\s*KING|MARTIN LUTHER KING( JR)?|MLK", "MLKING", a)
    a = re.sub(r"JOHN F\.? KENNEDY|J F KENNEDY|JFK", "KENNEDY", a)
    m = re.match(r"\s*(\d+)(?:\.5)?(?:\s*1/2)?[A-Z]?(?:\s*-\s*(\d+)[A-Z]?)?\s+(?:[NSEW]\s+)?(.+)", a)
    if not m: return None
    lo = int(m.group(1)); hi = int(m.group(2) or lo); hi = hi if hi >= lo else lo
    st = re.sub(TY, "", m.group(3)).split()
    if not st: return None
    s = ORD.get(st[0], st[0]); s = {"SAINT": "ST", "ST": "ST"}.get(s, s)
    if s == "ST" and len(st) > 1: s = "ST" + st[1][:4]
    return lo, hi, s[:6]
IDX = collections.defaultdict(list)
for lid, x in L.items():
    p = parse(x["address"])
    if p: IDX[p[2]].append((p, lid))
for lid, m in M.items():
    if lid in L: continue
    p = parse(m.get("address", ""))
    if p: IDX[p[2]].append((p, lid))
def find(old, addr):
    p = parse(addr)
    if not p: return "", "no street number"
    blk = old.split("-")[0]
    hits = [lid for (lo, hi, s), lid in IDX.get(p[2], []) if lo <= p[0] <= hi or lo <= p[1] <= hi or p[0] <= lo <= p[1]]
    same = [h for h in hits if h.split("-")[0] == blk]
    if len(same) == 1: return same[0], "same block, same address"
    if len(set(hits)) == 1: return hits[0], "same address (block number differs: retired or mistyped lot)"
    if len(same) > 1: return "", "several lots at this address on the block: " + "; ".join(sorted(set(same))[:4])
    if len(set(hits)) > 1: return "", "several lots at this address: " + "; ".join(sorted(set(hits))[:4])
    return "", "no current lot at this address"
MAN = {r["old_lot_id"]: (r["new_lot_id"], r["basis"]) for r in csv.DictReader(open("city_lot_remap_manual.csv", encoding="utf-8"))}
rows, seen = [], set()
src = [("city code cases", r["lot_id"], r["address"]) for r in csv.DictReader(open("city_code_cases.csv", encoding="utf-8"))]
for n in ("vacant_lot_list", "vacant_building_list", "apra_list"):
    src += [(n, r.get("lot_id_original") or r["lot_id"], f"{r['house_no']} {r['street']}") for r in csv.DictReader(open(f"city_lists/{n}.csv", encoding="utf-8"))]
for s, old, addr in src:
    if not old or (old in LOTS and old not in MAN) or (old, addr) in seen: continue
    seen.add((old, addr)); new, basis = MAN[old] if old in MAN else find(old, addr)
    rows.append(dict(source=s, old_lot_id=old, address=addr, new_lot_id=new, basis=basis))
import os
if os.path.exists("city_lot_remap.csv"):                 # keep earlier rows: once applied, those records no longer show the old lot number
    _new = {(r["old_lot_id"], r["address"]) for r in rows}
    rows += [r for r in csv.DictReader(open("city_lot_remap.csv", encoding="utf-8")) if (r["old_lot_id"], r["address"]) not in _new]
w = csv.DictWriter(open("city_lot_remap.csv", "w", newline="", encoding="utf-8"), fieldnames=["source", "old_lot_id", "address", "new_lot_id", "basis"])
w.writeheader(); w.writerows(rows)
print("records on retired lots:", len(rows), "remapped:", sum(1 for r in rows if r["new_lot_id"]),
      collections.Counter(r["basis"].split(":")[0] for r in rows))

# Apply to the city lists in place (the city's own lot number kept in lot_id_original)
R = {(r["old_lot_id"]): r["new_lot_id"] for r in rows if r["new_lot_id"]}
for n in ("vacant_lot_list", "vacant_building_list", "apra_list"):
    p = f"city_lists/{n}.csv"; X = list(csv.DictReader(open(p, encoding="utf-8")))
    for r in X:
        r.setdefault("lot_id_original", r["lot_id"]); r["lot_id_original"] = r.get("lot_id_original") or r["lot_id"]
        r["lot_id"] = R.get(r["lot_id_original"], r["lot_id_original"])
    w = csv.DictWriter(open(p, "w", newline="", encoding="utf-8"), fieldnames=list(X[0])); w.writeheader(); w.writerows(X)
    print(n, "remapped", sum(1 for r in X if r["lot_id"] != r["lot_id_original"]))
