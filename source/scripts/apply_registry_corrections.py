"""Apply reviewed registry placements (bhi_lot_corrections.csv) to bhi_registry_jc.csv and bhi_owners_jc.csv.

Usage:   python apply_registry_corrections.py      (run before dca_portal_summary.py; safe to run again)
A correction row moves a registration to `moved_to`. With `building_block_lot` set (e.g. "18702-16"), only that
building's rows move: the registration then sits on two lots, and each lot's registry row carries only its own
buildings' homes (from the state owner list, one row per building).
"""
import collections, csv

FIX = [r for r in csv.DictReader(open("bhi_lot_corrections.csv", encoding="utf-8")) if r.get("moved_to")]
whole = {r["bhi_registration"]: r["moved_to"] for r in FIX if not r.get("building_block_lot")}
split = collections.defaultdict(dict)          # registration -> {building block-lot: lot}
for r in FIX:
    if r.get("building_block_lot"):
        split[r["bhi_registration"]][r["building_block_lot"]] = r["moved_to"]


def bl(r):
    b, l = (r.get("block") or "").lstrip("0"), (r.get("lot") or "").lstrip("0")
    return f"{b}-{l}"


O = list(csv.DictReader(open("bhi_owners_jc.csv", encoding="utf-8")))
n = 0
for r in O:
    g = r["bhi_registration"]
    if g in whole and r["lot_id"] != whole[g]:
        r["lot_id"] = whole[g]; n += 1
    elif g in split and bl(r) in split[g] and r["lot_id"] != split[g][bl(r)]:
        r["lot_id"] = split[g][bl(r)]; n += 1
units = collections.defaultdict(lambda: collections.defaultdict(int))
for r in O:
    if r["bhi_registration"] in split:
        units[r["bhi_registration"]][r["lot_id"]] += int(float(r["units"] or 0))
with open("bhi_owners_jc.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(O[0])); w.writeheader(); w.writerows(O)

R = list(csv.DictReader(open("bhi_registry_jc.csv", encoding="utf-8")))
out = []
done_split = set()
for r in R:
    g = r["bhi_registration"]
    if g in whole:
        if r["lot_id"] != whole[g]:
            n += 1
        r["lot_id"] = whole[g]
        out.append(r)
    elif g in split:
        if g in done_split:                          # already expanded on an earlier run: expand once only
            continue
        done_split.add(g)
        for lot, u in sorted(units[g].items()):
            x = dict(r); x["lot_id"], x["units"], x["match"] = lot, u, "reviewed: registration spans two lots"
            out.append(x)
        n += 1
    else:
        out.append(r)
with open("bhi_registry_jc.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(R[0])); w.writeheader(); w.writerows(out)
print(f"registry corrections: {len(whole)} moves, {len(split)} split registrations; {n} rows changed")
