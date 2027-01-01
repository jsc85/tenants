"""
Summarize the DCA property-page pull (pull_dca_property_pages.py outputs) per BHI registration.

Usage:   python dca_portal_summary.py [folder with dca_*.csv]   (default dca_portal_results/; tier files
         dca_tier2_inspections.csv etc. are read too)
Output:  dca_building_summary.csv   one row per registration (lot_id from bhi_owners_jc.csv / bhi_registry_jc.csv)
         dca_officers.csv           officer / general partner, owner and manager contacts per registration (INTERNAL:
                                    people's names)
Read by build_portfolios.py (lot file dca_* columns) and build_reports.py (buildings file).

Money: "open balance" counts bills whose status is Active, Judgment or Pending Payment through Collections. Bills
marked Negotiated (replaced by a negotiated penalty), Cancelled, Marked for NFA or Uncollectable are closed;
Uncollectable is reported separately as written off. Bills that went to judgment stay in the open balance, so
open_balance and open_judgment_amount overlap - do not add them. Open judgments: status Active or Levy (being
collected); Expired, Satisfied and Bankruptcy are closed.
"""
import collections, csv, glob, os, re, sys

D = sys.argv[1] if len(sys.argv) > 1 else "dca_portal_results"
OPEN = {"Active", "Judgment", "Pending Payment through Collections"}


def rows(kind):
    out, seen = [], set()
    fs = glob.glob(os.path.join(D, f"dca_*{kind}.csv"))   # refresh pulls first (newest first), so their copy of a record wins (Dec 12)
    for f in sorted([x for x in fs if "refresh" in x], reverse=True) + sorted([x for x in fs if "refresh" not in x]):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r.get("record_id") in seen:
                continue
            seen.add(r.get("record_id"))
            out.append(r)
    return out


def money(s):
    s = (s or "").strip()
    v = float(re.sub(r"[^0-9.]", "", s) or 0)
    return -v if s.startswith(("(", "-")) else v


def iso(d):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d or "")
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else ""


lot_of = {}
for f in ("bhi_registry_jc.csv", "bhi_owners_jc.csv"):
    if os.path.exists(f):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r.get("lot_id"):
                lot_of.setdefault(r["bhi_registration"], r["lot_id"])

S = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows("inspections"):
    S[r["bhi_registration"]]["insp"].append(r)
for r in rows("bills"):
    S[r["bhi_registration"]]["bill"].append(r)
for r in rows("judgments"):
    S[r["bhi_registration"]]["dj"].append(r)
for r in rows("buildings"):
    S[r["bhi_registration"]]["bldg"].append(r)
for r in rows("contacts"):
    S[r["bhi_registration"]]["ct"].append(r)

def _mkey(n):
    """Manager-name key ignoring case, punctuation and company suffixes ('CITIVIEW MGMT LLC' = 'Citiview Management')."""
    n = re.sub(r"[^A-Z0-9 ]", " ", (n or "").replace("\u200b", "").upper().replace("&", " AND "))
    n = re.sub(r"\b(LLC|L L C|INC|CORP|CORPORATION|CO|COMPANY|THE|GROUP|SERVICES|SERVICE|MGMT|MANAGEMENT|MGT|"
               r"PROPERTIES|PROPERTY|REALTY|RE|ASSOCIATES|ASSOC|INCORPORATED|LTD|NJ|OF)\b", " ", n)
    return " ".join(n.split())


_mc = collections.defaultdict(collections.Counter)                 # key -> spelling counts
for _s in S.values():
    for c in _s["ct"]:
        if c["ultra_contacttype"] == "Manager" and c["ultra_propertycontact"].strip():
            _mc[_mkey(c["ultra_propertycontact"])][c["ultra_propertycontact"].strip().replace("\u200b", "")] += 1
MGR_NAME = {k: v.most_common(1)[0][0] for k, v in _mc.items()}   # one spelling per manager (the most used)

out, officers = [], []
for reg, s in sorted(S.items()):
    ins = s["insp"]
    done = [i for i in ins if i["statuscode"] == "Completed" and iso(i["ultra_startdate"])]
    cyc = sorted((iso(i["ultra_startdate"]), int(i["ultra_noofviolations"] or 0)) for i in done
                 if i["ultra_bhiinspectiontype"] in ("Cyclical", "Conv BHI Periodic Inspection"))
    nxt = sorted(iso(i["ultra_duedate"]) for i in ins if i["statuscode"] == "Not Started" and iso(i["ultra_duedate"]))
    pen = [b for b in s["bill"] if "Penalty" in b["ultra_legacyassessmenttype"] and b["statuscode"] != "Cancelled"]
    cont = [b for b in pen if "Continuing" in b["ultra_legacyassessmenttype"]]
    open_bal = sum(money(b["ultra_balancedue"]) for b in s["bill"] if b["statuscode"] in OPEN)
    written_off = sum(money(b["ultra_balancedue"]) for b in s["bill"] if b["statuscode"] == "Uncollectable")
    dj_open = [j for j in s["dj"] if j["statuscode"] in ("Active", "Levy")]   # Levy: being collected
    since19 = [c for c in cyc if c[0] >= "2019"]
    mgr = sorted({MGR_NAME.get(_mkey(c["ultra_propertycontact"]), c["ultra_propertycontact"].strip())
                  for c in s["ct"] if c["ultra_contacttype"] == "Manager"})
    # a contacts-only pull has no inspection, bill, judgment or building rows. That means "not checked", not zero:
    # leave it out of the building summary, and keep its names below.
    if s["insp"] or s["bill"] or s["dj"] or s["bldg"]: out.append(dict(
        bhi_registration=reg, lot_id=lot_of.get(reg, ""),
        address="; ".join(sorted({b["ultra_addressline1"].strip() for b in s["bldg"]})),
        buildings=len(s["bldg"]), units=sum(int(b["ultra_unitcount"] or 0) for b in s["bldg"]),
        last_inspection=cyc[-1][0] if cyc else "", last_inspection_violations=cyc[-1][1] if cyc else "",
        inspection_history="; ".join(f"{d}: {v}" for d, v in cyc[-6:]),
        max_violations=max((v for _, v in cyc), default=""),
        violations_since_2019=sum(v for _, v in since19) if cyc else "",
        inspections_since_2019=len(since19),
        reinspections=sum(1 for i in done if i["ultra_bhiinspectiontype"] == "Re-inspection"),
        obstructions=sum(1 for i in ins if "Obstruction" in (i["ultra_bhiinspectiontype"] + i["statuscode"])),
        next_inspection_due=nxt[0] if nxt else "",
        penalties_billed=round(sum(money(b["ultra_billtotal"]) for b in pen)),
        continuing_violation_penalties=len(cont),
        open_balance=round(open_bal), written_off=round(written_off),
        judgments=len(s["dj"]), open_judgments=len(dj_open),
        open_judgment_amount=round(sum(money(j["ultra_djfilingamount"]) for j in dj_open)),
        oldest_open_judgment=min((iso(j["ultra_filingdate"]) for j in dj_open), default=""),
        manager="; ".join(mgr)[:200],
        mortgagee="; ".join(sorted({c["ultra_propertycontact"].strip() for c in s["ct"] if c["ultra_contacttype"] == "Mortgagee"})),
    ))
    for c in s["ct"]:
        if c["ultra_contacttype"] in ("Officer or General Partner", "Owner", "Manager", "Registered Agent"):
            officers.append(dict(bhi_registration=reg, lot_id=lot_of.get(reg, ""), role=c["ultra_contacttype"],
                                 name=c["ultra_propertycontact"].strip(),
                                 address=re.sub(r"\s*\n\s*", ", ", c["address1_composite"] or "").strip()))

with open("dca_building_summary.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
with open("dca_officers.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(officers[0])); w.writeheader(); w.writerows(officers)
print(f"{len(out)} registrations | open balance ${sum(r['open_balance'] for r in out):,} | written off "
      f"${sum(r['written_off'] for r in out):,} | open judgments {sum(r['open_judgments'] for r in out)} "
      f"(${sum(r['open_judgment_amount'] for r in out):,}) | contacts {len(officers)}")
