"""
Per-lot subsidy summary from the rent-control chat's combined file (HUD Section 8, LIHTC, NJHMFA, HUD public housing).

Usage:   python subsidy_by_lot.py   (reads rent_control_inputs/subsidized_buildings_jersey_city_combined.csv,
                                     jc_address_lookup.csv)
Output:  subsidy_by_lot.csv   lot_id, subsidy_programs, hud_assisted_units, lihtc_low_income_units,
                              affordability_end_year, fha_insured_now, federal_rent_preemption, njhmfa_regulated,
                              subsidy_owner, subsidy_match (lot from the file / exact address / near address)
Rows with no lot and no exact or near address match are listed in subsidy_unmatched.csv.
"""
import collections, csv, re
from match_address import Matcher

m = Matcher("jc_address_lookup.csv")
HAND = [(r"Blaine Apartments", "11606-1"),                 # 72 Montgomery St (11606-1.01 has no outline; 11606-1 stands in)
        (r"SUMMIT PLAZA", "6502-13.01"), (r"WITTENBERG", "2102-5"), (r"LENA FRANC", "25804-17.01"),
        (r"CATHERINE COURT", "30304-5"), (r"GLENNVIEW TOWNHOMES", "15601-6.02"), (r"BARBARA PLACE TERRACE", "15601-10"),
        (r"VILLA BORINQUEN II", "11602-2"), (r"BRUNSWICK ESTATES", "12606-1"), (r"LEXINGTON MANOR", "18401-15.01"),
        (r"MONTGOMERY GARDENS", "13602-1.06")]
# Never matched by address alone: the address points to the wrong lot (reviewed).
#   NEWPORT I / II (NJHMFA #1068, #1071), "20 River Dr S": the address lookup's permit-system alias "20 River Dr" belongs to
#   20 River Ct (7302-34, the Southampton), which has no NJHMFA tie (FHA 220 mortgage paid off 2002; market building).
#   The rent-control chat's best guess is 7302.02-5, unconfirmed, so these stay unmatched. (Nov 18, 2026)
NO_ADDRESS_MATCH = [r"^NEWPORT I{1,2}$"]
rows = list(csv.DictReader(open("rent_control_inputs/subsidized_buildings_jersey_city_combined.csv", encoding="utf-8")))
by, unmatched = collections.defaultdict(list), []
for r in rows:
    lots = [x.strip() for x in re.split(r"[;, ]+", r["block_lot"] or "") if re.match(r"^\d", x.strip())]
    how = "lot from the file"
    for pat, lot in HAND:
        if not lots and re.search(pat, (r["name"] or "") + " " + (r["address"] or ""), re.I):
            lots, how = lot.split(), "hand match (state registry / earlier research)"
    if not lots and not any(re.search(p_, (r["name"] or "").strip(), re.I) for p_ in NO_ADDRESS_MATCH):
        x = m.match((r["address"] or "").strip())
        if x["lot_id"] and x["method"] in ("exact", "near"):
            lots, how = [x["lot_id"]], f"{x['method']} address match"
    if not lots:
        unmatched.append(r); continue
    for lid in lots:
        by[lid].append((r, how))


def num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


out = []
for lid, items in sorted(by.items()):
    rs = [r for r, _ in items]
    progs = sorted({f"{r['source']}: {r['program'].strip()}" if r["program"].strip() else r["source"] for r in rs})
    out.append(dict(
        lot_id=lid, subsidy_programs="; ".join(progs)[:200],
        hud_assisted_units=max((num(r["restricted_or_assisted_units"]) for r in rs if r["source"].startswith("HUD")), default=""),
        lihtc_low_income_units=max((num(r["restricted_or_assisted_units"]) for r in rs if r["source"] == "LIHTC"), default=""),
        affordability_end_year=max((r["affordability_end_year"] for r in rs if r["affordability_end_year"]), default=""),
        fha_insured_now="yes" if any(r["fha_insured_now"] == "Y" for r in rs) else "",
        federal_rent_preemption="likely" if any(r["preempts_local_rent_control_24cfr246"].startswith("likely") for r in rs) else "",
        njhmfa_regulated="yes" if any((r.get("njhmfa_regulated") or "").lower().startswith("y") for r in rs) else "",
        subsidy_owner="; ".join(sorted({r["owner"].strip() for r in rs if r["owner"].strip()}))[:150],
        subsidy_match="; ".join(sorted({h for _, h in items}))))
with open("subsidy_by_lot.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
with open("subsidy_unmatched.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(unmatched)
print(f"{len(rows)} subsidy rows -> {len(out)} lots; unmatched {len(unmatched)}",
      dict(collections.Counter(r["source"] for r in unmatched)))
