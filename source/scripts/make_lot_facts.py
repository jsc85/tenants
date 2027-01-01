"""
Shareable lot facts for other chats (no owner, manager, officer or contact names; no mailing addresses).

Usage:   python make_lot_facts.py [date]        (default today)
Reads:   jc_lot_portfolios.csv, dca_building_summary.csv, bhi_lot_corrections.csv, energov_pull/*_done.csv,
         city_targets_1.csv, city_targets_2.csv, analyses/chronic_buildings.csv, jc_housing_reports_with_lots.csv
Output:  lot_facts_<date>.csv  - one row per lot with 3+ homes or any registry / state / city / report / facility /
         affordable / permit fact. Rent-control and subsidy columns come from the rent-control chat and are left out.
"""
import collections, csv, datetime, glob, os, sys

DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
L = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))

KEEP = ["lot_id", "address", "ward", "neighborhood", "units", "units_source", "building", "year_built", "year_source", "tax_status",
        "public_housing", "tenure", "owner_type", "owner_occupied", "last_deed_date", "deeds_since_2019",
        "bhi_registrations", "bhi_units", "bhi_duplicate_registrations", "bhi_units_vs_ours", "bhi_status", "bhi_built",
        "bhi_stories", "bhi_last_inspection", "bhi_lead_local_inspection",
        "dca_last_inspection", "dca_last_inspection_violations", "dca_inspection_history", "dca_max_violations",
        "dca_violations_since_2019", "dca_penalties_billed", "dca_continuing_violation_penalties", "dca_open_balance",
        "dca_written_off", "dca_open_judgments", "dca_open_judgment_amount", "dca_next_inspection_due",
        "city_housing_complaints", "city_housing_complaints_since_2021", "city_pest_complaints",
        "city_mold_leak_complaints", "city_heat_complaints", "city_open_housing_cases", "city_violation_notices",
        "city_summonses", "city_vacant_notices", "city_escalated_cases", "city_construction_code_cases",
        "city_zoning_code_cases", "city_vacant_property", "city_lead_safe_certificate", "city_last_housing_complaint",
        "reports", "licensed_facility", "affordable_development", "affordable_program", "affordable_units",
        "permits", "last_permit_date", "new_construction_permits", "demolition_permits", "units_net_certified"]

# state pages: buildings / units per lot, and whether we pulled the lot at all
dca = collections.defaultdict(lambda: [0, 0])
for r in csv.DictReader(open("dca_building_summary.csv", encoding="utf-8")):
    if r["lot_id"]:
        dca[r["lot_id"]][0] += int(r["buildings"] or 0); dca[r["lot_id"]][1] += int(r["units"] or 0)
# registry corrections touching the lot
cor = collections.defaultdict(list)
for r in csv.DictReader(open("bhi_lot_corrections.csv", encoding="utf-8")):
    cor[r["moved_to"]].append(f"{r['bhi_registration']} moved here from {r['filed_lot']}")
    if r.get("filed_lot"):
        cor[r["filed_lot"]].append(f"{r['bhi_registration']} moved to {r['moved_to']}")
# searched in the city's permit system (so a blank city count means none found, not not-checked)
searched = set()
for f in glob.glob("energov_pull/*_done.csv") + ["city_targets_1.csv", "city_targets_2.csv"]:
    if os.path.exists(f):
        searched |= {r["lot_id"] for r in csv.DictReader(open(f, encoding="utf-8"))}
chronic = {r["lot_id"] for r in csv.DictReader(open("analyses/chronic_buildings.csv", encoding="utf-8"))} \
    if os.path.exists("analyses/chronic_buildings.csv") else set()
# tenant reports by what they are about (report_overrides.csv labels)
scope = collections.defaultdict(collections.Counter)
for r in csv.DictReader(open("jc_housing_reports_with_lots.csv", encoding="utf-8")):
    if r["lot_id_best"]:
        scope[r["lot_id_best"]][r.get("report_scope") or "not labeled"] += 1
SC = [("tenant: building condition or service", "reports_condition"), ("exterior or neighbor problem from the building", "reports_exterior"),
      ("tenant: question (rent control / rights)", "reports_question"), ("occupancy or use of the building", "reports_occupancy"),
      ("other: public property, noise or non-housing", "reports_other")]

out = []
for r in L:
    lid = r["lot_id"]
    row = {k: r.get(k, "") for k in KEEP}
    row["dca_buildings"], row["dca_units"] = (dca[lid] if lid in dca else ("", ""))
    row["state_pages_pulled"] = "yes" if lid in dca else ""
    row["registry_correction"] = "; ".join(cor.get(lid, []))
    row["city_records_searched"] = "yes" if lid in searched else ""
    row["chronic_state_violations"] = "yes" if lid in chronic else ""
    for name, col in SC:
        row[col] = scope[lid][name] or ""
    interesting = (int(r["units"] or 0) >= 3 or any(row[k] not in ("", "0") for k in ("bhi_registrations", "state_pages_pulled", "city_housing_complaints",
                   "city_construction_code_cases", "reports", "licensed_facility", "affordable_development", "permits")))
    if interesting:
        out.append(row)
cols = list(out[0])
with open(f"lot_facts_{DATE}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(out)
print(f"lot_facts_{DATE}.csv: {len(out)} lots, {len(cols)} columns | state pages {sum(1 for o in out if o['state_pages_pulled'])} | "
      f"city searched {sum(1 for o in out if o['city_records_searched'])} | registry corrections {sum(1 for o in out if o['registry_correction'])} | "
      f"chronic {sum(1 for o in out if o['chronic_state_violations'])}")
