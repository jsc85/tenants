"""
Build jc_housing_map.html (the published map) from the project files.

Usage: python build_map.py lots.geojson
Reads: jc_housing_reports_with_lots.csv, jc_housing_buildings.csv, jc_lot_portfolios.csv, jc_portfolios.csv,
       owner_overrides.csv, map_wards.json, map_template.html
Privacy: individual owners are shown as "Individual owner"; groups of individuals are not named; review notes
         keep only generic phrases (no bridging owner names).
"""
from jc_address import display_fix
import collections, csv, json, os, re, sys

LOTS = sys.argv[1]
geo = {f'{f["properties"]["block"]}-{f["properties"]["lot"]}': f for f in json.load(open(LOTS))["features"]}
# Per-building ownership evidence for management-type groups (make_ownership_evidence.py)
OWN_EV = {r["lot_id"]: r for r in csv.DictReader(open("ownership_evidence.csv", encoding="utf-8"))} if os.path.exists("ownership_evidence.csv") else {}
LP = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv"))}
P = {p["portfolio_id"]: p for p in csv.DictReader(open("jc_portfolios.csv"))}
R = [r for r in csv.DictReader(open("jc_housing_reports_with_lots.csv", encoding="utf-8")) if r["lot_id_best"]]   # Dec 13: reports from before a new building opened have no lot and are left off
OV = {o["lot_id"]: o for o in csv.DictReader(open("owner_overrides.csv", encoding="utf-8"))}
B = {b["lot_id"]: b for b in csv.DictReader(open("jc_housing_buildings.csv", encoding="utf-8"))}
T = {"tenant_landlord": "tl", "repair_maintenance": "hr", "rent_control": "rc", "illegal_apartment": "ia",
     "short_term_rental": "st", "rodent_infestation": "ro", "health_conditions": "hc",
     "construction": "co", "other": "ot", "water_quality": "wq", "flooding": "fl"}


def cen(f):
    g = f["geometry"]
    ring = g["coordinates"][0] if g["type"] == "Polygon" else max(g["coordinates"], key=lambda p: len(p[0]))[0]
    a = cx = cy = 0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][:2]; x2, y2 = ring[i + 1][:2]; k = x1 * y2 - x2 * y1
        a += k; cx += (x1 + x2) * k; cy += (y1 + y2) * k
    a /= 2
    return round(cy / (6 * a), 6), round(cx / (6 * a), 6)


def disp(lp):
    if lp["owner_type"] == "individual":
        return "Individual owner"
    if lp["owner_type"] == "unknown" or not lp["owner"]:
        return "Owner not listed"
    return lp["owner"] if lp.get("override_source") else lp["owner_raw"].split("%")[0].strip().rstrip(",")


COMP = re.compile(r"\b(LLC|INC|CORP|CO|LP|UR|REALTY|HOLDINGS?|ASSOC|TRUST|PROPERT|EQUIT|PARTNERS|GROUP|MGMT|"
                  r"MANAGEMENT|DEVELOPMENT|RESIDENTIAL|INVESTORS|KRE|EXCHANGE)\b|\d")
OKR = re.compile(r"^(\d+ owner names|joined through \d+ mailing addresses \(chain\)|"
                 r"groups joined through a single owner name|shared address belongs to a property manager)$")


_OTYPE = {}
for _r in LP.values():
    if _r.get("owner"):
        _OTYPE.setdefault((_r["portfolio_id"], _r["owner"]), _r["owner_type"])


_LABELS = set()
if os.path.exists("group_labels.csv"):
    _LABELS = {r["label"].strip() for r in csv.DictReader(open("group_labels.csv", encoding="utf-8"))}


def pf_entry(pid):
    p = P[pid]; nm = p["portfolio_name"]
    # Keep the group's own name when its top owner is a company (e.g. "NEWPORT CENTRE" has no LLC/Inc suffix);
    # fall back to a company name only when the top owner is a person, so individuals are never named.
    # Researched parents (owner_overrides.csv) and reviewed labels (group_labels.csv) are company names by construction.
    _named = p.get("group_kind", "ownership group") != "ownership group" or ("researched parent: " + nm) in p.get("evidence", "") \
        or nm in _LABELS
    if not _named and _OTYPE.get((pid, nm)) != "company" and not COMP.search(nm):
        comp = [t.strip() for t in p["top_owner_names"].split(";")
                if re.search(r"\b(LLC|INC|CORP|CO|LP|UR|REALTY|HOLDINGS?)\b|\d", t)]
        nm = comp[0] + " (and related owners)" if comp else f"Group of individual owners ({pid})"
    rev = re.sub(r"groups joined only through:.*$", "groups joined through a single owner name", p["review_reasons"])
    rev = re.sub(r"shared address is a care-of manager's:[^;]*", "shared address belongs to a property manager", rev)
    rev = "; ".join(x.strip() for x in rev.split(";") if OKR.match(x.strip()))
    d = dict(name=nm, lots=int(p["lots"]), units=int(p["units"]), conf=p["confidence"],
             names=int(p["owner_names"]), rev=rev)
    if p.get("group_kind", "ownership group") != "ownership group":
        d["kind"] = p["group_kind"]
    return d


lots, pfs = {}, {}
for r in R:
    lid = r["lot_id_best"]
    if lid in lots:
        continue
    lp = LP[lid]; la, lo = cen(geo[lid])
    pid = lp["portfolio_id"] if lp["portfolio_lots"] and int(lp["portfolio_lots"]) > 1 else ""
    if pid:
        pfs[pid] = pf_entry(pid)
    lots[lid] = dict(a=lp["address"], w=B.get(lid, {}).get("ward") or lp["ward"], h=lp["neighborhood"].replace("Palus Hook", "Paulus Hook"),
                     n=OV.get(lid, {}).get("building_name", ""), o=disp(lp) + (f" ({lp['parent']})" if lp.get("parent") and not pid else ""), ot=lp["owner_type"],
                     u=int(B.get(lid, {}).get("units") or 0), p=pid, src=OV.get(lid, {}).get("source", ""), lat=la, lng=lo)
    b = B.get(lid, {})
    if b.get("manager") and (COMP.search(b["manager"].upper()) or
                             re.search(r"MANAG|MGMT|PROPERT|REALTY|CARE\b|LIVING|SERVICE", b["manager"].upper())):  # companies only
        lots[lid].update(mg=b["manager"].title().replace("Llc", "LLC"), mgs=b.get("manager_source", ""))
    if b.get("bhi_registrations"):
        lots[lid].update(bhi=b["bhi_registrations"].split(";")[0].strip(), bs=b.get("bhi_status", ""),
                         bi=b.get("bhi_last_inspection", ""), bl=b.get("bhi_lead_local_inspection", ""),
                         bu=b.get("bhi_url", "") if b.get("bhi_url", "").startswith("https://njdcaportal.") else "")
    if b.get("dca_last_inspection"):
        lots[lid].update(dv=b.get("dca_last_inspection_violations", ""), dh=b.get("dca_inspection_history", ""),
                         dob=int(float(b.get("dca_open_balance") or 0)), dj=int(float(b.get("dca_open_judgments") or 0)),
                         djd=int(float(b.get("dca_open_judgment_amount") or 0)), di=b.get("dca_last_inspection", ""))
    if b.get("city_housing_complaints") or b.get("city_construction_code_cases") or b.get("city_violation_notices") or b.get("city_summonses") or b.get("city_vacant_notices"):
        lots[lid].update(ch=int(b.get("city_housing_complaints") or 0), ch21=int(b.get("city_housing_complaints_since_2021") or 0),
                         cp=int(b.get("city_pest_complaints") or 0), cm=int(b.get("city_mold_leak_complaints") or 0),
                         chh=int(b.get("city_heat_complaints") or 0), co=int(b.get("city_open_housing_cases") or 0), cv=int(b.get("city_violation_notices") or 0), cs=int(b.get("city_summonses") or 0), cvn=int(b.get("city_vacant_notices") or 0),
                         cc=int(b.get("city_construction_code_cases") or 0), cl=b.get("city_last_housing_complaint", ""))
    if b.get("subsidy_programs"):
        lots[lid].update(sp=re.sub(r"(HUD [^:;]+|LIHTC|NJHMFA): ", "", b["subsidy_programs"])[:120],
                         sy=b.get("affordability_end_year", ""), fp=1 if b.get("federal_rent_preemption") else 0)
    if b.get("rent_controlled_now"):
        lots[lid].update(rc=b["rent_controlled_now"], rcr=b.get("rent_control_reason", "")[:200],
                         rcc=b.get("rent_control_confidence", ""))
    if b.get("affordable_development"):
        lots[lid].update(af=b["affordable_development"], ap=b.get("affordable_program", ""), au=b.get("affordable_units", ""))
    if lid in OWN_EV:
        lots[lid].update(oe=OWN_EV[lid]["level"], oed=OWN_EV[lid]["evidence"])
pts = [[r["id"], T[r["request_type_short"]], r["status"], r["created_at"][:10], r["lot_id_best"],
        1 if r["needs_location_check"] else 0, re.sub(r"\s+", " ", r["description"] or "")[:220],
        re.sub(r",?\s*(Jersey City|JC)\b.*$", "", r["address"], flags=re.I).strip()]
       for r in R if r["request_type_short"] in T]
# ------------------------------------------------------------------ extra tabs (Nov 14)
ALL = LP
def lotcen(lid):
    f = geo.get(lid)
    if not f:
        mom = lid.split("-")[0] + "-" + lid.split("-")[-1].split(".")[0]
        f = geo.get(mom)
    return cen(f) if f else (None, None)


def pubname(lp):
    return disp(lp)


def num(v):
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


# Top landlords dashboard: groups of 5+ lots, or rated against the state baseline
RK = {r["portfolio_id"]: r for r in csv.DictReader(open("portfolio_rankings.csv", encoding="utf-8"))} \
    if __import__("os").path.exists("portfolio_rankings.csv") else {}
SEARCHED = set()
import glob as _glob
for _f in _glob.glob("energov_pull/*_done.csv"):
    SEARCHED |= {r["lot_id"] for r in csv.DictReader(open(_f, encoding="utf-8"))}
for _f in ("city_targets_1.csv", "city_targets_2.csv"):           # lists 1 and 2 were fully searched before _done files
    if __import__("os").path.exists(_f):
        SEARCHED |= {r["lot_id"] for r in csv.DictReader(open(_f, encoding="utf-8"))}
byp = {}
for lid, lp in ALL.items():
    pid = lp["portfolio_id"]
    if pid and lp["portfolio_lots"] and int(lp["portfolio_lots"]) > 1:
        byp.setdefault(pid, []).append(lp)
# Public-safe owner details for the landlord table: companies only, never individuals' names or home addresses.
CO_WORDS = re.compile(r"\b(LLC|INC|CORP|CO|LP|LLP|UR|URA|REALTY|REALITY|HOLDINGS?|ASSOC\w*|TRUST|PROP\w*|EQUIT\w*|PARTNERS|"
                      r"GR(OU)?P|M(A?N)?G?M?N?G?T|MGMNT|MNGMT|MNG|MANAGEMENT|DEVELOPMENT|DEV\w*|REDEV\w*|RESID\w*|RSD|"
                      r"INVESTORS|FUND|BANK|ADVISORY|ORGANIZATION|ADMIN|HEALTH|FINAN\w*|ENT|EDUC|SYS|LEASE|"
                      r"LEFRAK|INTERVEST|ROSELAND|VERIS|IRONSTATE|TITANIUM|CAMBER|ALARIS|WILLOWBEND|KRE|EXCHANGE)\b|\d")
IND_MAIL = {(l.get("mailing_raw") or "").strip() for l in ALL.values() if l.get("owner_type") == "individual"}
def pub_owner_names(pid, s):
    out, hid = [], 0
    for t in [x.strip() for x in (s or "").split(";") if x.strip()]:
        if _OTYPE.get((pid, t), "company" if CO_WORDS.search(t) else "individual") == "individual":
            hid += 1
        else:
            out.append(t)
    return "; ".join(out) + (f" (+{hid} individual{'s' if hid > 1 else ''} not shown)" if hid else "")
def pub_mail(s):
    out, hid = [], 0
    for t in [x.strip() for x in (s or "").split(";") if x.strip()]:
        if t in IND_MAIL: hid += 1
        else: out.append(t)
    return "; ".join(out) + (f" (+{hid} also used by individual owners, not shown)" if hid else "")
def pub_care(s):
    out, hid = [], 0
    for t in [x.strip() for x in (s or "").split(";") if x.strip()]:
        if CO_WORDS.search(t): out.append(t)
        else: hid += 1
    return "; ".join(out) + (f" (+{hid} person{'s' if hid > 1 else ''} not shown)" if hid else "")

def ex_u(l):                                        # homes in an existing building (not proposed / under construction)
    return 0 if "proposed /" in (l.get("units_source") or "") else num(l["units"])
# Distress tier (build_distress_list.py, from county index records of the owner names searched): tier 1-4 by group
_DT = {"1": "Court action since 2023", "2": "Court action 2019-2022", "3": "3+ tax liens since 2022", "4": "1-2 tax liens since 2022"}
DIST = {}
if os.path.exists("distress_list.csv"):
    for _r in csv.DictReader(open("distress_list.csv", encoding="utf-8")):
        _t = _r["tier"][:1]
        _ls, _tl = num(_r["foreclosure_suits_lender"]), num(_r["foreclosure_suits_tax_lien"])
        _d = [f"{_ls} lender foreclosure suit{'s' if _ls != 1 else ''}" if _ls else "", f"{_tl} tax-lien foreclosure suit{'s' if _tl != 1 else ''}" if _tl else "",
              f"{num(_r['tax_liens_since_2022'])} tax lien{'s' if num(_r['tax_liens_since_2022']) != 1 else ''} since 2022" if num(_r["tax_liens_since_2022"]) else ""]
        DIST[_r["group_id"]] = (int(_t), _DT[_t], "; ".join(x for x in _d if x))
dash = []
for pid, ls in byp.items():
    rk = RK.get(pid, {})
    rated = rk.get("verdict") in ("above baseline", "below baseline", "within range")
    if len(ls) < 5 and not rated:
        continue
    homes = sum(ex_u(l) for l in ls)                 # existing homes only; proposed shown separately
    s_ls = [l for l in ls if l["lot_id"] in SEARCHED or num(l.get("city_housing_complaints"))]
    s_homes = sum(ex_u(l) for l in s_ls)
    mg = {}
    for l in ls:
        m = (l.get("manager") or "").strip()
        if m and COMP.search(m.upper()):
            mg[m] = mg.get(m, 0) + 1
    e = pf_entry(pid)
    # Rent control by building: city list first, then our research finding; unchecked 5+ home buildings counted
    _rc = {"city": [], "yes": [], "no": [], "unknown": []}
    _unchk = [0, 0]
    for l in sorted(ls, key=lambda l: -ex_u(l)):
        hh = ex_u(l)
        if (l.get("rent_control_city_list") or "").startswith("on city list"):
            _rc["city"].append(l)
        elif l.get("rent_controlled_now") in _rc:
            _rc[l["rent_controlled_now"]].append(l)
        elif hh >= 5:
            _unchk[0] += 1; _unchk[1] += hh
    def _rcs(lab, xs):
        if not xs:
            return ""
        names = ", ".join(display_fix(x["address"]).title() for x in xs[:3]) + (f" and {len(xs) - 3} more" if len(xs) > 3 else "")
        return f"{lab}: {len(xs)} ({sum(ex_u(x) for x in xs):,} homes) {names}"
    rct = "; ".join(t for t in (_rcs("On the city's list", _rc["city"]), _rcs("Likely eligible", _rc["yes"]),
                                _rcs("Likely not covered", _rc["no"]), _rcs("Unclear", _rc["unknown"]),
                                (f"Not checked: {_unchk[0]} buildings of 5+ homes ({_unchk[1]:,} homes)" if _unchk[0] else "")) if t)
    dash.append(dict(id=pid, n=e["name"], c=e["conf"], dts=(5 - DIST[pid][0]) if pid in DIST else 0, dt=DIST[pid][1] if pid in DIST else "", dtd=DIST[pid][2] if pid in DIST else "", l=len(ls), u=homes, rct=rct, pu=sum(num(l["units"]) - ex_u(l) for l in ls),
                     r=sum(num(l.get("reports")) for l in ls),
                     ch=sum(num(l.get("city_housing_complaints")) for l in s_ls), chu=s_homes,
                     cov=round(100 * s_homes / homes) if homes else 0,
                     cn=sum(num(l.get("city_violation_notices")) + num(l.get("city_summonses")) for l in ls),
                     v=rk.get("verdict", "") if rated else ("" if not rk else "not rated"),
                     vr=rk.get("rate_per_10", "") if rated else "", vlo=rk.get("range_low", ""), vhi=rk.get("range_high", ""),
                     vb=num(rk.get("small_inspected")) if rk else 0,
                     ob=sum(num(l.get("dca_open_balance")) for l in ls), oj=sum(num(l.get("dca_open_judgments")) for l in ls),
                     mg="; ".join(k for k, _ in sorted(mg.items(), key=lambda x: -x[1])[:2]),
                     on=num(P[pid].get("owner_names")), ot=P[pid].get("owner_types", ""),
                     tn=pub_owner_names(pid, P[pid].get("top_owner_names")), ma=pub_mail(P[pid].get("top_mailing_addresses")),
                     co=pub_care(P[pid].get("care_of")), ev=P[pid].get("evidence", ""), nt=__import__("public_text").group_note(P[pid].get("portfolio_name"), P[pid].get("notes")),
                     sa=P[pid].get("sample_addresses", "")))
dash.sort(key=lambda x: -x["u"])
# Redevelopment-area buildings: lots in a redevelopment plan area (the partner project lot table's redevelopment_plan, or the lot
# file's plan_area). The "Leave out redevelopment-area buildings" toggle subtracts them from each group (hx = their totals).
# (Replaced the high-rise toggle on Nov 18; high_rise_reviewed.csv is kept for reference.)
# Only buildings built after their plan was adopted count: older buildings that a plan area later took in
# (e.g. Portside, 1992, in the 1999 Tidewater plan) stay in. Year built: the lot table's filled year, else the tax list.
# No adoption date (plan_adoption_overrides.csv fills some): built 2000 or later counts. No year built: doesn't count.
_PLAN = {r["block_lot"]: (r.get("redevelopment_plan", "").strip(), (r.get("plan_adopted") or "")[:4],
                          (r.get("year_built_filled") or r.get("year_built") or "")[:4])
         for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}
_PAO = {r["redevelopment_plan"].strip().upper(): r["plan_adopted"][:4]
        for r in csv.DictReader(open("plan_adoption_overrides.csv", encoding="utf-8"))} if os.path.exists("plan_adoption_overrides.csv") else {}
_FREAD = set()
if os.path.exists("rent_control_inputs/rent_control_exemption_filings_1987_2022.csv"):
    for _r in csv.DictReader(open("rent_control_inputs/rent_control_exemption_filings_1987_2022.csv", encoding="utf-8")):
        if _r["block_lot"] and (_r.get("filing_read") or "").startswith("yes"):
            _FREAD.add(_r["block_lot"])
def _conf_ex(l):
    """Confirmed exemption: not covered, not on the city's list, and an exemption filing that has been read (1987-2022
    records) or a completed city exemption case (EnerGov RCE). A rejected filing leaves the building covered, so it
    never lands here."""
    if l.get("rent_controlled_now") != "no" or (l.get("rent_control_city_list") or "").startswith("on city list"):
        return False
    return l["lot_id"] in _FREAD or (l.get("rent_control_exemption") or "").startswith("RCE-")
def _rdp_ex(l):
    if (l.get("rent_control_city_list") or "").startswith("on city list"):
        return False
    if "redevelopment area, 25+" in (l.get("rent_control_exemption") or "").lower():
        return True
    return ex_u(l) >= 25 and _rdp(l)
def _likely_no(l):
    return (l.get("rent_controlled_now") == "no" and not (l.get("rent_control_city_list") or "").startswith("on city list")
            and ex_u(l) >= 25)
# Subsidized or income-restricted
_SUBX = re.compile(r"\bHUD\b|\bSection 8\b|\bSec 8\b|\bLIHTC\b|\btax[- ]credit\b|\bpublic housing\b|\bincome[- ]restricted\b|"
                   r"NJHMFA-regulated|State or federal rules govern|\bSection 2(21|36|02)\b|assisted homes", re.I)
_SUBO = {r["lot_id"]: r["program"] for r in csv.DictReader(open("subsidized_overrides.csv", encoding="utf-8"))} if os.path.exists("subsidized_overrides.csv") else {}
def _subsidized(l):
    if l["lot_id"] in _SUBO:                       # subsidized_overrides.csv: programs found by research, not in the lot data
        return True
    t = (l.get("rent_control_reason") or "").replace("possible senior or subsidized housing: check for a HUD or NJHMFA program", "")
    return bool(_SUBX.search(t + " | " + (l.get("affordable_program") or "")))
def _rcov(l):
    return (l.get("rent_controlled_now") == "yes") or (l.get("rent_control_city_list") or "").startswith("on city list")
def _rdp(l):
    pn, pa, yb = _PLAN.get(l["lot_id"], ("", "", ""))
    pn = pn or (l.get("plan_area") or "").strip()
    if not pn:
        return False
    pa = pa or _PAO.get(pn.upper(), "")
    yb = yb if yb.isdigit() else (str(l.get("year_built") or "")[:4])
    if not yb.isdigit():
        return False
    return int(yb) >= int(pa) if pa.isdigit() else int(yb) >= 2000
for x in dash:
    # Toggle: leave out buildings not covered by rent control, i.e. our research finds them
    # likely not covered and they aren't on the city's list. Unchecked and unclear buildings stay.
    # Updated 18:15: leave out only buildings with a confirmed exemption (filed and confirmed, no sign the city rejected it).
    # 18:17: also leave out buildings covered by the redevelopment exemption (260-1 A(3)): 25+ homes, in a redevelopment
    # plan area, built after the plan was adopted (or already marked so by the rent-control research).
    # leave out the big market-rate buildings outside rent control: also those our research marks likely not
    # covered (not on the city's list) with 25+ homes; never leave out subsidized or income-restricted buildings.
    ls = byp[x["id"]]; hs = [l for l in ls if (_conf_ex(l) or _rdp_ex(l) or _likely_no(l)) and not _subsidized(l)]
    x["hr"] = round(100 * sum(ex_u(l) for l in hs) / x["u"]) if x["u"] else 0
    _s = lambda l: l["lot_id"] in SEARCHED or num(l.get("city_housing_complaints"))
    x["hx"] = [len(hs), sum(ex_u(l) for l in hs), sum(num(l.get("reports")) for l in hs),
               sum(num(l.get("city_housing_complaints")) for l in hs if _s(l)), sum(ex_u(l) for l in hs if _s(l)),
               sum(num(l.get("city_violation_notices")) + num(l.get("city_summonses")) for l in hs),
               sum(num(l.get("dca_open_balance")) for l in hs), sum(num(l.get("dca_open_judgments")) for l in hs),
               sum(num(l["units"]) - ex_u(l) for l in hs)]
    x["hl"] = [l["lot_id"] for l in hs]
# Lot points for the landlord map: [lat, lng, homes, lot, address] per lot of each landlord-table group
DL = {}
for x in dash:
    pts_ = []
    for l in byp[x["id"]]:
        la, lo = lotcen(l["lot_id"])
        if la is not None:
            pts_.append([round(la, 5), round(lo, 5), ex_u(l), l["lot_id"], l["address"], num(l["units"]) - ex_u(l)])
    DL[x["id"]] = pts_

# Rent control map: verified status (rent-control chat) + buildings where tenants asked (SeeClickFix)
ASK = {}
for r in R:
    if r["request_type_short"] == "rent_control" or r.get("report_scope", "").startswith("tenant: question"):
        a = ASK.setdefault(r["lot_id_best"], [])
        a.append([r["created_at"][:10], (r["description"] or r["summary"] or "")[:220], r["id"]])
# City's 1987-2022 rent-control exemption filings (2022 public-records request, matched to lots by the rent-control chat)
FILED = {}
if os.path.exists("rent_control_inputs/rent_control_exemption_filings_1987_2022.csv"):
    for _r in csv.DictReader(open("rent_control_inputs/rent_control_exemption_filings_1987_2022.csv", encoding="utf-8")):
        if _r["block_lot"]:
            FILED.setdefault(_r["block_lot"], set()).add(_r["filing_address"])
rcm = []
for lid in set(ASK) | {l for l, lp in ALL.items() if lp.get("rent_controlled_now")}:
    lp = ALL.get(lid)
    if not lp:
        continue
    la, lo = lotcen(lid)
    if la is None:
        continue
    pid = lp["portfolio_id"] if lp["portfolio_lots"] and int(lp["portfolio_lots"]) > 1 else ""
    rcm.append(dict(k=lid, a=lp["address"], w=lp["ward"], h=lp.get("neighborhood") or "", lat=la, lng=lo, u=num(lp["units"]),
                    s=lp.get("rent_controlled_now") or "", why=(lp.get("rent_control_reason") or "")[:240],
                    cf=lp.get("rent_control_confidence") or "", ex=(lp.get("rent_control_exemption") or "")[:120],
                    exe=lp.get("rent_control_exemption_end") or "", cl=lp.get("rent_control_city_list") or "", o=pubname(lp), pf=pf_entry(pid)["name"] if pid else (lp.get("parent") or ""),
                    q=sorted(ASK.get(lid, []), reverse=True)[:3], qn=len(ASK.get(lid, [])), p=lp.get("portfolio_id") or "", fc=1 if _conf_ex(dict(lp, lot_id=lid)) else 0,
                    fl="; ".join(sorted(FILED.get(lid, ()))),
                    fx=1 if FILED.get(lid) and lp.get("rent_controlled_now") == "no" else 0,   # not used for listed buildings
                    fr=("city" if (lp.get("rent_control_city_list") or "").startswith("on city list") else "perm" if "permanent" in (lp.get("rent_control_exemption") or "").lower() or
                        ("A(5)" in (lp.get("rent_control_exemption") or "")) else
                        "max" if lp.get("rent_controlled_now") == "no" and "30-year" in (lp.get("rent_control_exemption") or "") else
                        "no" if lp.get("rent_controlled_now") == "no" else
                        "unread" if "unread filing" in (lp.get("rent_control_filing_rule") or "") else "passed") if FILED.get(lid) else ""))
    if lid in OWN_EV:
        rcm[-1].update(oe=OWN_EV[lid]["level"], oed=OWN_EV[lid]["evidence"])

# Sales under $1,000 on lots with 3+ homes (SR-1A via the partner project; jc_cheap_sales_3plus_units.xlsx)
sales = {}
try:
    import openpyxl
    _ws = openpyxl.load_workbook("jc_cheap_sales_3plus_units.xlsx", read_only=True)["Sales under $1,000"]
    _rows = list(_ws.iter_rows(values_only=True)); _h = _rows[0]
    for _r in _rows[1:]:
        x = dict(zip(_h, _r)); lid = x["lot_id"]; lp = ALL.get(lid)
        if not lp:
            continue
        if lid not in sales:
            la, lo = lotcen(lid)
            if la is None:
                continue
            pid = lp["portfolio_id"] if lp["portfolio_lots"] and int(lp["portfolio_lots"]) > 1 else ""
            sales[lid] = dict(k=lid, a=lp["address"], w=lp["ward"], h=lp.get("neighborhood") or "", lat=la, lng=lo, u=num(lp["units"]), o=pubname(lp),
                              pf=pf_entry(pid)["name"] if pid else (lp.get("parent") or ""), s=[])
        b = str(x.get("buyer") or "")
        b = b if (b.startswith("unknown") or COMP.search(b.upper())) else ("Individual buyer" if b else "")
        sales[lid]["s"].append([str(x["deed_date"])[:10], x["sale_price"] or 0, x["code_meaning"] or "", x["sale_type"] or "", b,
                                  str(x.get("condo_unit") or "") if x["sale_type"] == "condo unit" else ""])
except Exception as _e:
    print("sales tab skipped:", _e)
for v in sales.values():
    v["s"].sort(reverse=True)

# Neighborhood view (toggle on the reports tab): the partner project neighborhood polygons + per-neighborhood measures
# Redevelopment plan outlines (overlay toggle, Nov 25): one entry per plan, rings rounded to 5 decimals; only name,
# adoption year and home counts are carried (the file's outline-source note is not)
PLANS = []
if os.path.exists("redevelopment_plans_2026-11-25.geojson"):
    for _f in json.load(open("redevelopment_plans_2026-11-25.geojson", encoding="utf-8"))["features"]:
        _pr, _geo = _f["properties"], _f["geometry"]
        _polys = _geo["coordinates"] if _geo["type"] == "MultiPolygon" else [_geo["coordinates"]]
        _rr = []
        for _poly in _polys:
            for _ring in _poly:
                _pp = []
                for _x, _y in _ring:
                    q = [round(_x, 5), round(_y, 5)]
                    if not _pp or q != _pp[-1]:
                        _pp.append(q)
                if len(_pp) >= 4:
                    _rr.append(_pp)
        PLANS.append(dict(n=_pr.get("name", ""), ad=(_pr.get("adopted") or "")[:4], he=int(float(_pr.get("homes_existing") or 0)),
                          hp=int(float(_pr.get("homes_pipeline") or 0)), rings=_rr))
# Street lines (Nov 25): OpenStreetMap via OpenFreeMap tiles, built by roads_osm/build_streets.py; major vs. local streets.
STREETS = {}
if os.path.exists("roads_osm/jc_streets_2026-11-25.json"):
    STREETS = json.load(open("roads_osm/jc_streets_2026-11-25.json", encoding="utf-8"))
NBH = []
try:
    _ng = json.load(open("partner_inputs/jc_neighborhoods.geojson"))
    _D = list(csv.DictReader(open("dca_building_summary.csv", encoding="utf-8")))
    _T4 = {r["bhi_registration"] for r in csv.DictReader(open("dca_portal_targets_tier4.csv", encoding="utf-8"))}
    _regs = {}
    for _f in ("bhi_registry_jc.csv", "bhi_owners_jc.csv"):
        for r in csv.DictReader(open(_f, encoding="utf-8")):
            if r.get("lot_id") and (r.get("status", "Active") or "Active") == "Active":
                _regs.setdefault(r["bhi_registration"], (r["lot_id"], num(r.get("units"))))
    agg = {}
    def _a(n):
        return agg.setdefault(n, dict(lots=0, u=0, u3=0, su=0, ch=0, cn=0, sv=0, svu=0, sb=0, rv=0, rvu=0, rb=0,
                                     sm=0, ob=0, oj=0, sl=0))
    for lid, lp in ALL.items():
        n = lp.get("neighborhood")
        if not n:
            continue
        a = _a(n); u = num(lp["units"]); a["lots"] += 1; a["u"] += u
        if u >= 3:
            a["u3"] += u
            if lid in SEARCHED or num(lp.get("city_housing_complaints")):
                a["su"] += u; a["sl"] += 1; a["ch"] += num(lp.get("city_housing_complaints"))
        a["cn"] += num(lp.get("city_violation_notices")) + num(lp.get("city_summonses"))
        a["ob"] += num(lp.get("dca_open_balance")); a["oj"] += num(lp.get("dca_open_judgments"))
    for g, (lid, u) in _regs.items():                 # small active registrations, for state coverage
        n = (ALL.get(lid) or {}).get("neighborhood")
        if n and 3 <= u <= 19:
            _a(n)["sm"] += 1
    for r in _D:
        n = (ALL.get(r["lot_id"]) or {}).get("neighborhood"); u = num(r["units"])
        if not n or not r.get("last_inspection") or not 3 <= u <= 19:
            continue
        a = _a(n); a["sb"] += 1; a["svu"] += u; a["sv"] += num(r["last_inspection_violations"])
        if r["bhi_registration"] in _T4:
            a["rb"] += 1; a["rvu"] += u; a["rv"] += num(r["last_inspection_violations"])
    for f in _ng["features"]:
        n = f["properties"]["name"]; g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings = [[[round(x, 5), round(y, 5)] for x, y, *_ in p[0]] for p in polys]
        NBH.append(dict(n=n, rings=rings, **agg.get(n, _a(n))))
except Exception as _e:
    print("neighborhood view skipped:", _e)

# Funnel tab: tenant report -> city case -> enforcement; city complaints by year; what happened to state penalties
import datetime as _dt
FUN = {}
try:
    _d = lambda x: _dt.date.fromisoformat(x[:10])
    _C = collections.defaultdict(list); _yr = collections.Counter()
    for r in csv.DictReader(open("city_code_cases.csv", encoding="utf-8")):
        if r["opened"] and r["kind"] in ("housing complaint", "health complaint") and r["status"] != "NOV - VACANT":
            _yr[(r["opened"][:4], r["kind"])] += 1
        if r["opened"] and r["kind"] in ("housing complaint", "health complaint", "construction code"):
            _C[r["lot_id"]].append(r)
    _R = sorted((r for r in R if r["lot_id_best"]), key=lambda r: (r["lot_id_best"], r["request_type_short"], r["created_at"]))
    conds = []
    for r in _R:
        c = conds[-1] if conds else None
        if c and c["lot"] == r["lot_id_best"] and c["type"] == r["request_type_short"] and (_d(r["created_at"]) - c["last"]).days <= 30:
            c["last"] = _d(r["created_at"]); c["scopes"].add(r.get("report_scope", ""))
        else:
            conds.append(dict(lot=r["lot_id_best"], type=r["request_type_short"], first=_d(r["created_at"]),
                              last=_d(r["created_at"]), scopes={r.get("report_scope", "")}))
    bld = [c for c in conds if any(x.startswith(("tenant: building", "exterior", "occupancy")) for x in c["scopes"])]
    srch = [c for c in bld if c["lot"] in SEARCHED]
    def _hits(c, days, kinds=None):
        return [x for x in _C.get(c["lot"], []) if c["first"] - _dt.timedelta(days=3) <= _d(x["opened"]) <= c["last"] + _dt.timedelta(days=days)
                and (kinds is None or x["kind"] in kinds)]
    f30 = [c for c in srch if _hits(c, 30)]
    f180 = [c for c in srch if _hits(c, 180)]
    fh = [c for c in srch if _hits(c, 180, ("housing complaint", "health complaint"))]
    fe = [c for c in srch if any(any(k in x["status"] for k in ("NOV", "Summons")) for x in _hits(c, 180))]
    FUN["rep"] = [["SeeClickFix reports, 2021–2026", len(R)], ["Distinct problems (same building and kind, within 30 days)", len(conds)],
                  ["About a building's condition, exterior or use", len(bld)], ["On buildings searched in the city's case system", len(srch)],
                  ["Followed by any city case within 30 days", len(f30)], ["… within 180 days", len(f180)],
                  ["… and the case is a housing or health complaint", len(fh)], ["Reached a notice of violation or summons", len(fe)]]
    yrs = sorted({y for y, _ in _yr if "2009" <= y <= "2026"})
    FUN["yr"] = [[y, _yr[(y, "housing complaint")], _yr[(y, "health complaint")]] for y in yrs]
    FUN["searched"] = len(SEARCHED)
    _st = collections.Counter()
    _sf = sorted(_glob.glob("energov_pull/city_summonses_records*.csv"))[-1]      # newest dated status search
    FUN["st_date"] = _sf[-14:-4] if _sf[-14:-4][:2] == "20" else ""
    for r in csv.DictReader(open(_sf, encoding="utf-8")):
        _st[r["CaseStatus"]] += 1
    FUN["st"] = [["Escalated", _st["Escalated"]], ["Notice of violation sent (incl. lead)", _st["NOV Sent"] + _st["NOV - LEAD"] + _st["NOV - Lead Re-Inspection"]],
                 ["Summons issued (incl. DOAH)", _st["Summonses Issued"] + _st["DOAH - Summonses Issued"]], ["Vacant-building notice", _st["NOV - VACANT"]]]
    _bills = {}
    _fs = _glob.glob("dca_portal_results/dca*_bills.csv")   # refresh pulls last, so their copy of a record wins (Dec 12)
    for _f in sorted([x for x in _fs if "refresh" not in x]) + sorted([x for x in _fs if "refresh" in x]):
        for r in csv.DictReader(open(_f, encoding="utf-8")):
            _bills[r["record_id"]] = r
    _m = lambda x: float((x or "0").replace("$", "").replace(",", "") or 0)
    pen = collections.Counter(); neg_paid = 0.0; regs = set()
    for r in _bills.values():
        t, st = r["ultra_legacyassessmenttype"], r["statuscode"]
        if t == "BHI Negotiated Penalty":
            neg_paid += _m(r["ultra_amountpaid"]); continue
        if "Violation" not in t and "Obstruction" not in t:
            continue
        regs.add(r["bhi_registration"]); amt = _m(r["ultra_billtotal"]); pen["_paid_all"] += _m(r["ultra_amountpaid"])
        k = ("paid" if st == "Paid" else "neg" if st == "Negotiated" else
             "open" if st in ("Active", "Judgment", "Collections", "Levy") else
             "woff" if st == "Uncollectable" else "nfa" if st == "Marked for NFA" else "other")
        pen[k] += amt
    paid_all = pen.pop("_paid_all") + neg_paid
    FUN["pen"] = dict(total=round(sum(pen.values())), regs=len(regs), neg_paid=round(neg_paid), paid_all=round(paid_all),
                      **{k: round(v) for k, v in pen.items()})
except Exception as _e:
    print("funnel tab skipped:", _e)

rcm.sort(key=lambda r: r["k"])                       # same order on every rebuild
d = dict(wards=json.load(open("map_wards.json")), lots=lots, pfs=pfs, pts=pts, dash=dash, dl=DL, rcm=rcm,
         sales=list(sales.values()), nbh=NBH, fun=FUN, plans=PLANS, streets=STREETS)
assert all(p[4] in lots for p in pts) and all((not l["p"]) or l["p"] in pfs for l in lots.values())
assert not [l for l in lots.values() if l["ot"] == "individual" and l["o"] != "Individual owner"]
html = open("map_template.html").read().replace(
    "__DATA__", __import__("public_sources").public(json.dumps(__import__("public_text").walk(d), separators=(",", ":"), ensure_ascii=False)).replace("</", "<\\/"))
open("jc_housing_map.html", "w").write(html)
print(f"buildings: {len(lots)} | portfolios: {len(pfs)} | reports: {len(pts)} | flagged: {sum(p[5] for p in pts)} | "
      f"dashboard groups: {len(dash)} | rent-control lots: {len(rcm)} | sale lots: {len(sales)} | neighborhoods: {len(NBH)}")
