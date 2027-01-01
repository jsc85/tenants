"""
Summarize Jersey City code-enforcement records from the city's permit portal (EnerGov) per lot.

Reads every EnerGov records CSV in the given folders (the rent-control chat's lookups and our own pulls from
pull_city_code_cases.py): columns _block_lot, CaseNumber, CaseType, CaseStatus, ApplyDate, AddressDisplay, Description.

Usage:   python city_code_cases_summary.py [folder ...]   (default: energov_records/ and energov_pull/)
Output:  city_code_cases.csv          one row per enforcement case (INTERNAL: descriptions can name complainants)
         city_code_cases_by_lot.csv   per lot counts, no descriptions or names (read by build_portfolios.py)

A record found by address but whose city parcel is another lot AND whose street differs (Beacon Way vs Beacon Ave) is
dropped; a different parcel on the same street is kept (pre-2018 parcel numbers).

Kinds (by case-number prefix / type):
  housing complaint   HPIMP- (2009-2015) and HPCODE (2024-2026): housing / property-maintenance code
  health complaint    CPT- (2015-2023, Health Department): split by topic from the description - pests (roaches,
                      rodents, bed bugs), mold / leaks / sewage, heat / hot water, garbage / sanitation, other;
                      animal and noise calls are left out
  construction code   Construction Code Case (CCODE, VIO-GI-): unsafe structures, facades, work without permits
  zoning code         ZCODE / ZVIO-; vacant property program; lead-safe certification (LEAD-)
"""
import collections, csv, glob, os, re, sys

DIRS = sys.argv[1:] or ["energov_records", "energov_pull"]
TOPIC = [("pests", r"roach|rodent|\brat|\brats\b|mice|mouse|bed ?bug|vermin|infest|pest"),
         ("mold / leaks / sewage", r"mold|mould|leak|water damage|sewage|sewer|flood|ceiling"),
         ("heat / hot water", r"\bheat|hot water|no water|boiler|radiator|cold"),
         ("garbage / sanitation", r"garbage|trash|debris|rubbish|sanitat|dumpster|litter"),
         ("animal / noise", r"\bdog|\bcat\b|cats|animal|bark|noise|pigeon|bird|raccoon|bees")]


def kind(r):
    n, t = (r.get("CaseNumber") or "").upper(), r.get("CaseType") or ""
    if n.startswith("HPIMP"): return "housing complaint"
    if n.startswith("HPCODE"): return "housing complaint"
    if n.startswith("CPT"): return "health complaint"
    if n.startswith("AC-"): return None                       # animal control
    if t == "Construction Code Case": return "construction code"
    if t == "Zoning Code Case": return "zoning code"
    if "acant" in t: return "vacant property"
    if n.startswith("FPCODE") or "Foreclosed" in t: return "foreclosed property"
    if "Lead" in t and "Exemption" in t: return "lead-safe certificate"
    return None


TYPES = {"AVENUE": "AVE", "AVE": "AVE", "AV": "AVE", "STREET": "ST", "ST": "ST", "PLACE": "PL", "PL": "PL", "PLAC": "PL",
         "WAY": "WAY", "DRIVE": "DR", "DR": "DR", "BLVD": "BLVD", "BOULEVARD": "BLVD", "COURT": "CT", "CT": "CT",
         "ROAD": "RD", "RD": "RD", "TERRACE": "TER", "TER": "TER", "PKWY": "PKWY", "PARKWAY": "PKWY", "PKY": "PKWY",
         "LANE": "LN", "LN": "LN", "PLAZA": "PLZ", "PLZ": "PLZ", "SQUARE": "SQ", "SQ": "SQ", "LOOP": "LOOP"}


ORD = {"FIRST": "1ST", "SECOND": "2ND", "THIRD": "3RD", "FOURTH": "4TH", "FIFTH": "5TH", "SIXTH": "6TH", "SEVENTH": "7TH",
       "EIGHTH": "8TH", "NINTH": "9TH", "TENTH": "10TH", "ELEVENTH": "11TH", "TWELFTH": "12TH"}


def _street(addr):
    """(first street word, street type) from '24 BEACON WAY JERSEY CITY NJ' -> ('BEACON', 'WAY')."""
    t = re.sub(r"[^A-Z0-9 ]", " ", (addr or "").upper()).split()
    while t and re.match(r"^\d+[A-Z]?$", t[0]):
        t = t[1:]
    t = t[:t.index("JERSEY")] if "JERSEY" in t else t
    t = [ORD.get(x, x) for x in t]
    if len(t) > 1 and t[0] in ("ST", "SAINT"):                 # St. Pauls / Saint Pauls
        t = t[1:]
    typ = next((TYPES[x] for x in t[1:] if x in TYPES), "")
    return (t[0] if t else "", typ)


def same_place(r):
    """Address search matches number + first street word only, so '24 BEACON' also finds 24 Beacon Way for a 24 Beacon
    Ave target. Keep a record when its parcel is the target lot (any sub-lot / condo unit), or when the parcel differs
    but the street matches (pre-2018 parcel numbers such as 60-53 for 201 Marin Blvd); drop it when both differ."""
    m = re.match(r"0906_([\d.]+)_([\d.]+)", r.get("MainParcel") or "")
    lid = r.get("_block_lot") or ""
    if not m or "-" not in lid:
        return True
    if (m.group(1).split(".")[0], m.group(2).split(".")[0]) == tuple(x.split(".")[0] for x in lid.split("-", 1)):
        return True
    a, b = _street(r.get("AddressDisplay")), _street(r.get("_address"))
    if not b[0]:
        return True
    return a[0] == b[0] and (not a[1] or not b[1] or a[1] == b[1])


_matcher = None


def _place(addr):
    """Lot for an address (exact / near match only), for status-pull cases that carry no parcel number."""
    global _matcher
    if _matcher is None:
        from match_address import Matcher
        _matcher = Matcher("jc_address_lookup.csv")
    a = re.sub(r"\s+(JERSEY CITY|JERSEY|NJ)\b.*$", "", (addr or "").upper()).strip()
    x = _matcher.match(a)
    return x["lot_id"] if x.get("lot_id") and x.get("method") in ("exact", "near") else ""


def topic(desc):
    d = (desc or "").lower()
    for name, pat in TOPIC:
        if re.search(pat, d):
            return name
    return "other"


rows, seen, dropped = [], set(), collections.Counter()
for d in DIRS:
    # newest status search first (dated files, newest date first), so a case's latest status wins; cases that left
    # the status lists keep the status they had in the older search (a floor), unless a lot lookup shows them closed.
    # Address pulls come after.
    _fs = glob.glob(os.path.join(d, "*.csv"))
    _st = sorted([f for f in _fs if "city_summonses_records" in f], reverse=True)
    _inlist, _closed, _done = set(), {}, set()
    if _st:
        with open(_st[0], encoding="utf-8", errors="replace") as fh:
            _inlist = {r["CaseNumber"] for r in csv.DictReader(fh)}
    for f in _fs:
        if f in _st: continue
        with open(f, encoding="utf-8", errors="replace") as fh:
            rd = csv.DictReader(fh)
            if rd.fieldnames and "CaseNumber" in rd.fieldnames:
                for r in rd:
                    if (r.get("CaseStatus") or "").startswith("Closed"): _closed[r["CaseNumber"]] = r["CaseStatus"]
    for f in _st + sorted(f for f in _fs if f not in _st):
        with open(f, encoding="utf-8", errors="replace") as fh:
            rd = csv.DictReader(fh)
            if not rd.fieldnames or "CaseNumber" not in rd.fieldnames:
                continue
            for r in rd:
                if not r.get("_block_lot") and r.get("AddressDisplay"):    # status pull: case with no parcel number
                    r["_block_lot"] = _place(r["AddressDisplay"])
                k = kind(r)
                key = (r.get("_block_lot"), r.get("CaseNumber"))
                if f in _st:                                   # one status per case: the newest search's lot and status win
                    if (f != _st[0] and r["CaseNumber"] in _inlist) or (r["CaseNumber"] in _done and key not in seen): continue
                    _done.add(r["CaseNumber"])
                if r.get("CaseNumber") not in _inlist and r.get("CaseNumber") in _closed: r["CaseStatus"] = _closed[r["CaseNumber"]]
                if not k or key in seen:
                    continue
                if not same_place(r):
                    dropped[r.get("_block_lot")] += 1
                    continue
                seen.add(key)
                t = topic(r.get("Description")) if k == "health complaint" else ""
                if t == "animal / noise":
                    continue
                rows.append(dict(lot_id=r.get("_block_lot", ""), case_number=r.get("CaseNumber", ""), kind=k, topic=t,
                                 status=r.get("CaseStatus", ""), opened=(r.get("ApplyDate") or "")[:10],
                                 address=r.get("AddressDisplay", ""), description=(r.get("Description") or "")[:300]))
# Records on retired or mistyped lot numbers -> the current lot at the same address (remap_city_lots.py)
if os.path.exists("city_lot_remap.csv"):
    _RM = {}
    for _r in csv.DictReader(open("city_lot_remap.csv", encoding="utf-8")):
        if _r["new_lot_id"]: _RM[(_r["old_lot_id"], _r["address"])] = _r["new_lot_id"]; _RM.setdefault((_r["old_lot_id"], None), _r["new_lot_id"])
    for _r in rows:
        _n = _RM.get((_r["lot_id"], _r["address"])) or _RM.get((_r["lot_id"], None))
        if _n: _r["lot_id"] = _n
# Cases from before a new building opened: about the site, the construction or the old building; kept here with no lot (opening_dates.csv)
_OPEN = {r["lot_id"]: r["opened"] for r in csv.DictReader(open("opening_dates.csv", encoding="utf-8"))} \
    if os.path.exists("opening_dates.csv") else {}
_nu = 0
for _r in rows:
    _r["unlinked_reason"] = ""
    _o = _OPEN.get(_r["lot_id"])
    if _o and _r["opened"] and _r["opened"] < _o:
        _r["unlinked_reason"] = f'before the building opened ({_o}); was lot {_r["lot_id"]}'
        _r["lot_id"] = ""; _nu += 1
print(_nu, "city cases from before a new building opened are left unlinked")
with open("city_code_cases.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

by = collections.defaultdict(list)
for r in rows:
    if r["lot_id"]: by[r["lot_id"]].append(r)
out = []
for lid, rs in sorted(by.items()):
    hc = [r for r in rs if r["kind"] in ("housing complaint", "health complaint") and r["status"] != "NOV - VACANT"]
    out.append(dict(
        lot_id=lid,
        city_housing_complaints=len(hc),
        city_housing_complaints_since_2021=sum(1 for r in hc if r["opened"] >= "2021"),
        city_pest_complaints=sum(1 for r in hc if r["topic"] == "pests"),
        city_mold_leak_complaints=sum(1 for r in hc if r["topic"] == "mold / leaks / sewage"),
        city_heat_complaints=sum(1 for r in hc if r["topic"] == "heat / hot water"),
        # "In Progress" on 2009-2022 cases means never closed in the system, not a live case: count 2024+ only
        city_open_housing_cases=sum(1 for r in hc if r["status"] and not r["status"].lower().startswith("closed")
                                    and r["opened"] >= "2024"),
        # by CURRENT status (a case later closed no longer shows its notice): a floor, not every notice ever issued
        city_violation_notices=sum(1 for r in rs if r["status"] in ("NOV Sent", "NOV - LEAD", "NOV - Lead Re-Inspection")),
        city_summonses=sum(1 for r in rs if "Summons" in r["status"]),
        city_vacant_notices=sum(1 for r in rs if r["status"] == "NOV - VACANT"),
        city_escalated_cases=sum(1 for r in rs if r["status"] == "Escalated"),
        city_construction_code_cases=sum(1 for r in rs if r["kind"] == "construction code"),
        city_zoning_code_cases=sum(1 for r in rs if r["kind"] == "zoning code"),
        city_vacant_property=sum(1 for r in rs if r["kind"] == "vacant property"),
        city_lead_safe_certificate="yes" if any(r["kind"] == "lead-safe certificate" for r in rs) else "",
        city_last_housing_complaint=max((r["opened"] for r in hc), default="")))
with open("city_code_cases_by_lot.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(f"{len(rows)} enforcement cases on {len(out)} lots |",
      dict(collections.Counter(r["kind"] for r in rows)), "| health topics",
      dict(collections.Counter(r["topic"] for r in rows if r["topic"])))
print(f"dropped {sum(dropped.values())} cases on {len(dropped)} lots: same number, different street (e.g. Beacon Way vs Beacon Ave)",
      dropped.most_common(8))
