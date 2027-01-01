"""New buildings (built 1987-2026, 5+ homes) that our lot data knows about but that had no rent-control status, so were
missing from the Rent control tab (find_missing_new_buildings.py lists them). Writes
rent_control_inputs/manual_status_2026-11-26.csv, which build_portfolios.py already reads.
Rules: only the city's list makes a newer building "yes"; no exemption on file = unclear; the exception
is a redevelopment-area building with 25+ homes built after the plan (260-1A(3)), permanently exempt = no.
NJHMFA-regulated rents or an FHA-insured/HUD-held mortgage = no (state / federal preemption). Condo associations are
left out (unit owners, not a rental building)."""
import csv, re, subprocess, sys
subprocess.run([sys.executable, "find_missing_new_buildings.py"], capture_output=True)
rows = list(csv.DictReader(open("missing_new_buildings.csv", encoding="utf-8")))
sub = {r["lot_id"]: r for r in csv.DictReader(open("subsidy_by_lot.csv", encoding="utf-8"))}
SPECIAL = [(r"BOARD OF TRUSTEES|UNIVERSITY|COLLEGE", "student housing: check whether it is rented as ordinary apartments"),
           (r"CHURCH|EPISCOPAL|SENIOR|MANOR|WITTENBERG|FORREST", "possible senior or subsidized housing: check for a HUD or NJHMFA program"),
           (r"\bTIC\b", "owned as tenancy-in-common shares: check whether the apartments are rented")]
# Certificates of occupancy from the EnerGov pulls (city_targets_15 and later parcel pulls): earliest issued date per lot
import glob, collections
CO = collections.defaultdict(list)
for f in glob.glob("energov_pull/*_records.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        if (r.get("CaseType") or "").startswith("Certificate") and re.search(r"CO Issued|TCO Issued|Complete", r.get("CaseStatus") or ""):
            d = (r.get("FinalDate") or r.get("IssueDate") or "")[:10]
            if d: CO[r["_block_lot"]].append(d)
out, skip = [], []
for x in rows:
    if x["condo_assoc"] == "1": continue
    y = int(x["year_built"]); h = int(x["homes"])
    if y > 2026: skip.append((x["lot_id"], x["address"], "not built yet (year %d)" % y)); continue
    pn, pa = x["plan"].strip(), x["plan_adopted"].strip()
    s = sub.get(x["lot_id"], {})
    where = f'{x["address"].title()} ({h} homes, built {y})'
    if s.get("njhmfa_regulated") == "yes" or s.get("federal_rent_preemption") in ("yes", "likely") or ((s.get("hud_assisted_units") or "0") not in ("", "0") and "HUD Section 8" in (s.get("subsidy_programs") or "")):
        out.append((x["lot_id"], "no", "medium", "NJHMFA-regulated or FHA-insured/HUD-held (rents set by the state or HUD)",
                    f"{where}: {s.get('subsidy_programs','')[:70]}. State or federal rules govern the rents, so local rent control does not apply.", "")); continue
    co = min(CO[x["lot_id"]]) if CO.get(x["lot_id"]) else ""
    cotxt = f" City EnerGov: certificate of occupancy issued {co}." if co else ""
    if pn and pa.isdigit() and h >= 25 and y >= int(pa):
        out.append((x["lot_id"], "no", "medium" if co and int(co[:4]) >= int(pa) else "low", f"redevelopment area, 25+ homes, built after the plan (260-1A(3), permanent): {pn} plan ({pa}); {h} homes",
                    f"{where}: {pn} redevelopment plan (adopted {pa}), 25+ homes built after the plan, so permanently exempt (260-1A(3))."
                    + cotxt + ("" if co else " Build date not yet confirmed (no certificate found).") + " Not on the city's list; no filing found.", "")); continue
    note = next((t for p, t in SPECIAL if re.search(p, x["owner"].upper())), "")
    if y <= 1995: why = f"Built {y}, so any 30-year new-construction exemption has ended; covered unless a permanent exemption applies."
    elif pn and not pa.isdigit() and h >= 25: why = f"In the {pn} redevelopment plan area but its adoption year is not on file, so the permanent-exemption test cannot be run."
    elif pn and h >= 25: why = f"In the {pn} plan area (adopted {pa}) but built before the plan, so no permanent exemption; a 30-year claim could still apply."
    else: why = "No exemption claim found (1987-2022 archive; city EnerGov from Oct 2023); claims filed Jan-Oct 2023 are in no record."
    out.append((x["lot_id"], "unknown", "low", "", f"{where}: not on the city's list, no exemption on file, so unclear." + cotxt + f" {why}" + (f" Note: {note}." if note else ""), ""))
w = csv.writer(open("rent_control_inputs/manual_status_2026-11-26.csv", "w", newline="", encoding="utf-8"))
w.writerow(["lot_id", "status", "confidence", "exemption", "reason", "replace_earlier"]); w.writerows(out)
import collections
print(len(out), collections.Counter(o[1] for o in out), "skipped:", skip)
