"""Rent-control output files (rebuilt Nov 26 as a script; first made by hand Nov 25).
  out/rent_control_verification_<date>.csv: the Nov 18 471-lot verification file with current status, plus every other lot
                                             with a status (group B = on the city list, A/C = not), and what changed since Nov 18.
  out/rent_control_by_lot_<date>.zip: partner-project file, one row per lot with a status or on the city list, + README.
Usage: python make_rc_files.py 2026-11-26"""
import csv, collections, re, sys, os, zipfile
sys.path.insert(0, ".")
from public_sources import public
from match_address import Matcher
D = sys.argv[1]
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
mt = Matcher("jc_address_lookup.csv")
def fold(b):
    blk, lot = b.split("-", 1); lot = lot.rstrip("0").rstrip(".") if "." in lot else lot; return f"{blk}-{lot}"
def lot_of(bl, addr):
    l = fold(bl)
    if l not in L:
        x = mt.match(addr); l = x["lot_id"] if x["method"] in ("exact", "near") else l
    return l
CL = collections.defaultdict(list)
for r in csv.DictReader(open("city_rent_control_list/city_rent_control_list_2026-08.csv", encoding="utf-8")):
    CL[lot_of(r["block_lot_corrected"] or r["block_lot"], r["address"])].append(r)
on = lambda c: (c["rent_control_city_list"] or "").startswith("on city list")
# verification file
V = list(csv.DictReader(open("rent_control_inputs/rent_control_verification.csv", encoding="utf-8")))
cols = list(V[0].keys()) + ["on_city_list_aug2026", "city_list_ids", "status_nov18", "changed_since_nov18"]
out, seen = [], set()
for v in V:
    l = lot_of(v["block_lot"], v["address"]); c = L.get(l); seen.add(l)
    row = dict(v); row["status_nov18"] = v["rent_controlled_now"]
    if c:
        row.update(group="B" if on(c) else "A", rent_controlled_now=c["rent_controlled_now"] or v["rent_controlled_now"],
                   reason=c["rent_control_reason"] or v["reason"], program_or_exemption=c["rent_control_exemption"],
                   exemption_end_year=c["rent_control_exemption_end"], confidence=c["rent_control_confidence"] or v["confidence"],
                   on_city_list_aug2026="yes" if on(c) else "no", city_list_ids="; ".join(x["id"] for x in CL.get(l, [])))
        if c["units"]: row["units"] = c["units"]
    row["changed_since_nov18"] = "yes" if row["rent_controlled_now"] != v["rent_controlled_now"] else ""
    out.append(row)
for l, c in L.items():
    if l in seen or not c["rent_controlled_now"]: continue
    out.append(dict({k: "" for k in cols}, group="B" if on(c) else "C", block_lot=l, address=c["address"], ward=c.get("ward", ""),
                    year_built=c["year_built"], units=c["units"], in_redevelopment_plan="yes" if c["plan_area"] else "no",
                    units_25_or_more="yes" if int(float(c["units"] or 0)) >= 25 else "no", rent_controlled_now=c["rent_controlled_now"],
                    reason=c["rent_control_reason"], program_or_exemption=c["rent_control_exemption"],
                    exemption_end_year=c["rent_control_exemption_end"], confidence=c["rent_control_confidence"],
                    on_city_list_aug2026="yes" if on(c) else "no", city_list_ids="; ".join(x["id"] for x in CL.get(l, [])),
                    changed_since_nov18="added"))
with open(f"out/rent_control_verification_{D}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(out)
print("verification", len(out), dict(collections.Counter(r["changed_since_nov18"] for r in out)))
# partner file
rows = []
for l, r in L.items():
    s = r["rent_controlled_now"]
    if not s and l not in CL: continue
    cl = CL.get(l, []); reason = public(r["rent_control_reason"] or "")
    rows.append(dict(block_lot=l, address=r["address"], homes=r["units"], year_built=r["year_built"], plan_area=r["plan_area"],
        tax_status=r["tax_status"], owner_type=r["owner_type"], rent_controlled=s or "not checked", confidence=r["rent_control_confidence"],
        basis=("city list" if on(r) else "our research") if s else "", conflict="yes" if reason.startswith("Conflict:") else "",
        on_city_list="yes" if on(r) else ("no" if s else ""), city_list_detail=r["rent_control_city_list"],
        city_list_ids="; ".join(c["id"] for c in cl), city_list_address="; ".join(c["address"] for c in cl),
        city_list_units=sum(int(float(c["units"] or 0)) for c in cl) or "",
        city_list_lot_corrected="yes" if any(c["lot_corrected"] == "yes" for c in cl) else "",
        exemption=public(r["rent_control_exemption"] or ""), exemption_end_year=r["rent_control_exemption_end"],
        exemption_filing=public(r["rent_control_filing"] or ""), filing_rule=r["rent_control_filing_rule"],
        njhmfa_regulated=r["njhmfa_regulated"], subsidy_programs=r["subsidy_programs"], reason=reason))
rows.sort(key=lambda x: [int(p) if p.isdigit() else p for p in re.split(r"[-.]", x["block_lot"])])
c = collections.Counter((x["rent_controlled"], x["basis"]) for x in rows)
d = f"out/rent_control_by_lot_{D}"; os.makedirs(d, exist_ok=True)
with open(f"{d}/rent_control_by_lot_{D}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
readme = f"""# Jersey City rent control by lot ({D})

`rent_control_by_lot_{D}.csv` has one row per tax lot (`block_lot`, 2026 tax-list numbering) for {len(rows):,} lots: every lot on
the city's rent-control list, plus every lot our research has checked.

| rent_controlled | basis | lots |
|---|---|---|
""" + "".join(f"| {k[0]} | {k[1]} | {v:,} |\n" for k, v in sorted(c.items(), key=lambda kv: -kv[1])) + """
Lots not in the file have not been checked. Status is a research finding, not a legal determination.

## How status is decided
1. **The city's list is definitive.** Source: the data file behind rentcontrol.jcnj.org, generated Aug 3, 2026 from the city's
   list (1,732 entries, 20,651 units). A listed lot is "yes", whatever an exemption filing or our research says.
   - 26 city entries carry the wrong block-lot and are matched to the true lot (`city_list_lot_corrected` = yes).
   - 4 entries use pre-2018 block numbers and are matched by address.
   - Where our research had found the lot exempt, the row is "yes", low confidence, `conflict` = yes; the reason keeps what we found.
2. **Only the city's list makes a newer building "yes"** (rule of Nov 26). A building built 1996 or later that is not on the list
   and has no exemption claim on file is "no" (likely not covered), low confidence: the city's exemption records are incomplete
   (the 1987-2022 filings archive has gaps; claims filed January to October 2023 are in no record), so a claim cannot be ruled
   out. Newer buildings with building-specific problems (a converted building, a pending or voided exemption request) and
   buildings built 1987-1995 stay "unknown" (unclear).
- Dec 1 2026: condominiums and co-ops not on the city's list are "unknown" (unclear): whether a rented unit is
  covered depends on the unit and its owner (reason starts "Unclear (condominium or co-op)"). Buildings whose rents
  are set by HUD (project-based Section 8, including scattered-site complexes) or NJHMFA are "no". "Presumed
  covered" requires a build year before 1987. Public housing of 5+ homes is "no", even on the city's list.
3. **Exempt ("no")**: 25+ homes in a redevelopment area built after the plan was adopted (260-1A(3), permanent); conversions with
   a building-specific certificate; NJHMFA-regulated rents; a 30-year new-construction exemption filed at least 30 days before the
   certificate of occupancy (lasts at most 30 years, `exemption_end_year`).
4. **Older buildings** (before 1987 or of unknown age, 5+ homes) not on the list and with no exemption are "yes" from our research
   ("presumed covered"), since they could not have claimed the new-construction exemption.

## Columns
| Column | What it holds |
|---|---|
| `homes`, `year_built`, `plan_area`, `tax_status`, `owner_type` | From our lot table (MOD-IV based, with our corrections) |
| `confidence` | high / medium / low |
| `on_city_list`, `city_list_detail` | Whether the lot is on the city's list |
| `city_list_ids`, `city_list_address`, `city_list_units` | The city's own entry or entries for the lot (ids like JC-RC-0001) |
| `exemption`, `exemption_end_year`, `exemption_filing`, `filing_rule` | Exemption type, end year, and the city's 1987-2022 filings |
| `njhmfa_regulated`, `subsidy_programs` | Regulated-rent and subsidy flags |
| `reason` | Short explanation, with sources |

No individuals are named. `owner_type` says only individual, company and so on.
"""
open(f"{d}/README.md", "w").write(readme)
with zipfile.ZipFile(f"{d}.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(f"{d}/README.md", "README.md"); z.write(f"{d}/rent_control_by_lot_{D}.csv", f"rent_control_by_lot_{D}.csv")
print("partner file", len(rows), dict(c))
