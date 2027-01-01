"""Older buildings (built before 1987) and buildings with no build year on file, 5+ homes, that had no rent-control status
(make_new_building_status.py only covers 1987+). Writes rent_control_inputs/manual_status_2026-11-28.csv, which
build_portfolios.py reads. Rules (same order of checks as the how-to doc):
  NJHMFA-regulated or FHA-insured/HUD-held (rents set by the state or HUD) = no, medium;
  not on the city's list, no exemption claim on file, built before 1987 = likely eligible (yes, low: the list and the
  1987-2022 archive have known gaps);
  no build year anywhere = unclear.
Left out: condo associations / unit owners, public housing, housing-authority owners, buildings not built yet (proposed,
under construction, or a year after 2026), and townhome-style .NNN lots owned by individuals."""
import csv, os, re, collections
r = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
sub = {x["lot_id"]: x for x in csv.DictReader(open("subsidy_by_lot.csv", encoding="utf-8"))}
OUT = "rent_control_inputs/manual_status_2026-11-28.csv"
KEEP = {x["lot_id"] for x in csv.DictReader(open(OUT, encoding="utf-8"))} if os.path.exists(OUT) else set()
NOTBUILT = re.compile(r"^\s*(PRO?\.|PROP|PR\b|FOUNDATION|VACANT|PAVED|PARKING|MISC)", re.I)
CONDO = re.compile(r"CONDO|\bCOND\b|\bCOA\b|HORIZONTAL|\bCO-?OP\b|HOMEOWNERS?|UNIT OWNERS?")
SPECIAL = [(r"BOARD OF TRUSTEES|UNIVERSITY|COLLEGE", "student housing: check whether it is rented as ordinary apartments"),
           (r"CHURCH|EPISCOPAL|SENIOR|MANOR|HOUSING CORP", "possible senior or subsidized housing: check for a HUD or NJHMFA program"),
           (r"\bTIC\b", "owned as tenancy-in-common shares: check whether the apartments are rented")]
def n(x):
    try: return int(float(x))
    except Exception: return 0
out = []
for x in r:
    if x["rent_controlled_now"] and x["lot_id"] not in KEEP: continue
    u = n(x["units"]); y = x["year_built"]; yy = int(y[:4]) if y[:4].isdigit() else None; src = "tax record"
    if not yy:                                              # fall back to the state registry's build year (MM/YYYY)
        _b = re.search(r"(1[6-9]|20)\d\d", x["bhi_built"] or ""); yy = int(_b.group(0)) if _b else None; src = "state registry"
    if u < 5 or (yy and yy >= 1987): continue            # 1987+ is make_new_building_status.py
    o = x["owner"]
    if x["public_housing"] or "HOUSING AUTHORITY" in o or NOTBUILT.search(x["building"]) or "proposed /" in (x["units_source"] or ""): continue
    if x["owner_type"] in ("condo/association", "government/utility") or CONDO.search(o): continue
    if re.search(r"\.\d{3}$", x["lot_id"]) and x["owner_type"] == "individual": continue
    s = sub.get(x["lot_id"], {})
    where = f'{x["address"].title()} ({u} homes' + (f", built {yy}" if yy else ", no build year on file") + ")"
    note = next((t for p, t in SPECIAL if re.search(p, o.upper())), "")
    if s.get("njhmfa_regulated") == "yes" or s.get("federal_rent_preemption") in ("yes", "likely") or ((s.get("hud_assisted_units") or "0") not in ("", "0") and "HUD Section 8" in (s.get("subsidy_programs") or "")):
        out.append((x["lot_id"], "no", "medium", "NJHMFA-regulated or FHA-insured/HUD-held (rents set by the state or HUD)",
                    f"{where}: {s.get('subsidy_programs','')[:70]}. State or federal rules govern the rents, so local rent control does not apply.", "")); continue
    # Same convention as the 79 older buildings already in the file ("Presumed covered: ..."): build_portfolios.py keeps these
    # "yes" and does not turn them into "unclear" under the newer-building rule.
    tail = " Not on the city's list; no exemption claim on file. Never in the original check set; the city's list and the 1987-2022 archive have known gaps." + (f" Check: {note}." if note else "")
    if yy:
        out.append((x["lot_id"], "yes", "medium", "", f"Presumed covered: 5+ unit rental, pre-1987; no 260-1 A or 260-6 exemption found. {where}, year from the {src}." + tail, ""))
    else:                                                    # no year anywhere: the 1987 cutoff cannot be applied
        out.append((x["lot_id"], "unknown", "low", "", f"Unclear: {where}. Not on the city's list and no exemption claim on file, but the tax record and state registry have no build year, so we cannot tell whether it is older or newer. Never in the original check set." + (f" Check: {note}." if note else ""), ""))
w = csv.writer(open(OUT, "w", newline="", encoding="utf-8")); w.writerow(["lot_id", "status", "confidence", "exemption", "reason", "replace_earlier"]); w.writerows(out)
print(len(out), collections.Counter((a[1], a[2]) for a in out))
