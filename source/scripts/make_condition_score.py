"""Building condition score (v4 Dec 12: problem points built on persisting violations, raw points, reporter cap, registrations summed; see the problem-points comment below). First version .

Observed vs expected, by tier, for rental buildings of 3+ homes (companies and individuals; condos, public and
institutional owners left out). Not on the maps yet.

Tiers and weights (renormalised over the tiers a building has data for):
  inspector (60%): state violations at the last inspection (counted at half weight when older than 5 years) and
                   city enforcement on housing and health cases (violation notices x2, summonses and "In Violation" x3), time-weighted
  tenant    (30%): city housing / health complaints (severity-weighted, time-weighted) and SeeClickFix episodes
                   (same lot + same request type within 30 days = one episode), time-weighted
  not fixed (10%): state continuing-violation penalties, open state balance or judgment, city escalated cases,
                   open city housing cases (2024+), unresolved SeeClickFix reports
Time weight: half for every 2 years back from Dec 2026; window Jan 2021 on.
Severity: heat / hot water, lead, gas, electrical, elevator, smoke or CO detectors, no water, fire = 2;
          mold, leaks, sewage, pests, rodents, bed bugs = 1.5; else 1. "Closed - Unfounded" and "Void" dropped.
Expected: Poisson regression of each component on log homes, age band and ward, fitted on buildings with data
for that component. Ratio = (observed + K) / (expected + K), which pulls small numbers toward 1.
Score (v2, Dec 12): each part on an absolute scale, 50 = as expected, +25 per doubling, -25 per halving (0-100);
cushion K = 3; tiers = mean of their parts; composite = weighted average of the tiers present. (v1 used percentiles,
which turned one or two complaints at big quiet buildings into the 99th percentile.) Coverage: state / city / SeeClickFix flags; city counts only for lots
searched in city records (or with any city record).
Usage: python3 make_condition_score.py <date>
"""
import csv, glob, os, re, sys, collections, math
import numpy as np, pandas as pd, statsmodels.api as sm, statsmodels.formula.api as smf, warnings
warnings.filterwarnings("ignore")
D = sys.argv[1] if len(sys.argv) > 1 else "2026-12-12"
NOW = pd.Timestamp("2026-12-01")
def tw(date):
    try: t = pd.Timestamp(str(date)[:10])
    except Exception: return 0.0
    if t < pd.Timestamp("2021-01-01"): return 0.0
    return 0.5 ** (max(0.0, (NOW - t).days / 365.25) / 2)
SEV2 = re.compile(r"\bheat|hot water|no water|\blead\b|\bgas\b|electric|elevator|smoke det|carbon monoxide|\bco det|\bfire\b|sparks|outlet", re.I)
SEV15 = re.compile(r"mold|mould|leak|sewage|sewer|roach|rodent|\brat|mice|mouse|bed ?bug|pest|vermin|ceiling", re.I)
def sev(text):
    return 2.0 if SEV2.search(text or "") else 1.5 if SEV15.search(text or "") else 1.0

L = pd.read_csv("jc_lot_portfolios.csv", low_memory=False)
P = pd.read_csv("jc_portfolios.csv")[["portfolio_id", "portfolio_name", "units"]].rename(columns={"units": "group_homes"})
B = L[(L.units >= 3) & L.owner_type.isin(["company", "individual"])].copy()
# not built yet: lots the tax list
# codes as proposed / under construction are left out, unless an active state registration lists the same number of
# homes (built and registered: 166 Hancock, a 13-home convent conversion). Old buildings on sites planned for more homes
# (434 Central, 975 Garfield) are left out too: their planned home count would be wrong for the old building's record.
_planned = B.units_source.astype(str).str.contains("proposed / under construction")
_built = (B.bhi_status.astype(str) == "Active") & (pd.to_numeric(B.bhi_units, errors="coerce") == B.units)
#: the tax list still codes the lot as vacant land
# or a foundation (242 Hudson, 307 Pine, 136 Delaware) and the home count came from elsewhere; left out unless an active
# state registration shows the building is up (46 Cottage, 121 Oakland, 101 Storms stay)
_bcode = B["building"].astype(str).str.upper() if "building" in B.columns else pd.Series("", index=B.index)
_vac = _bcode.str.contains("VACANT LAND|FOUNDATION", regex=True)
_planned = _planned | (_vac & (B.bhi_status.astype(str) != "Active"))
_built = _built & ~_vac | (_vac & (B.bhi_status.astype(str) == "Active"))
print(int((_planned & ~_built).sum()), "planned / under-construction lots left out;", int((_planned & _built).sum()), "kept (registered with the state at the planned size)")
B = B[~(_planned & ~_built)].copy()
#: lot 13601-14 ("32 Beacon
# Place", BR Beacon Commerce U.R. / BLT, 144U-PARKING) is the sponsor's block of units inside the Rialto-Capitol condo at
# 4 Beacon Way, inspected under the condo association's registration (0906030452); not a building of its own, not scored
B = B[~B.lot_id.isin(["13601-14"])].copy()
# one building on several tax lots: the state
# registration sits on one lot and lists more homes than that lot has; same-owner lots on the same block without their
# own registration whose tax-list homes bring the total within 15% of the state's count are scored with it
# (Metropolis Towers: 270 + 280 Gregory Park Plaza, 400 + 390 = 790 vs 783 registered). Written to out/ for review.
import itertools
L["_block"] = L.lot_id.astype(str).str.split("-").str[0]
L["_hasreg"] = L.bhi_registrations.notna() & (L.bhi_registrations.astype(str).str.strip() != "")
_bu0 = pd.to_numeric(L.bhi_units, errors="coerce"); LOTMAP = {}; _mrows = []
for i in L.index[L.lot_id.isin(B.lot_id) & L._hasreg & (_bu0 > L.units * 1.15)]:
    r = L.loc[i]; bu = _bu0[i]
    cand = L[(L._block == r._block) & (L.lot_id != r.lot_id) & ~L._hasreg & (L.owner_raw == r.owner_raw) & (L.units >= 1) & ~L.lot_id.isin(LOTMAP)]
    best = None
    for n in range(1, min(4, len(cand)) + 1):
        for combo in itertools.combinations(cand.index, n):
            d = abs(r.units + cand.loc[list(combo), "units"].sum() - bu)
            if d <= 0.15 * bu and (best is None or d < best[0]): best = (d, combo)
    if best:
        for j in best[1]:
            LOTMAP[L.loc[j, "lot_id"]] = r.lot_id
            _mrows.append(dict(anchor_lot=r.lot_id, anchor_address=r.address, registered_homes=int(bu), merged_lot=L.loc[j, "lot_id"], merged_address=L.loc[j, "address"], merged_homes=int(L.loc[j, "units"])))
pd.DataFrame(_mrows).to_csv(f"out/condition_score_lot_merges_{D}.csv", index=False)
_add = L[L.lot_id.isin(LOTMAP)].assign(a=lambda x: x.lot_id.map(LOTMAP)).groupby("a").units.sum()
# hand merges, from state address lookups: the registration covers both lots, and the anchor's home
# count already is the whole complex, so no homes are added. College Towers: one registration, 8 buildings, 320 homes on
# 22802 lot 49 (37 and 30 College Dr). Brunswick Estates: one registration, 131 homes, lists 451-489 Montgomery among its
# buildings; the tax list puts 131 homes on both lots.
for _m, _a in {"22802-55": "22801-1", "13603-3": "12606-1"}.items():
    if _m not in LOTMAP and _a in set(B.lot_id):
        LOTMAP[_m] = _a
        _mrows.append(dict(anchor_lot=_a, merged_lot=_m, note="hand merge: one state registration covers both lots; homes not added"))
pd.DataFrame(_mrows).to_csv(f"out/condition_score_lot_merges_{D}.csv", index=False)
B = B[~B.lot_id.isin(LOTMAP)].copy()
B["merged_lots"] = B.lot_id.map(lambda x: "; ".join(k for k, v in LOTMAP.items() if v == x))
B["units"] = B.units + B.lot_id.map(_add).fillna(0)
print(len(LOTMAP), "lots merged into", len(_add), "buildings")
B = B.merge(P, on="portfolio_id", how="left")
# better building facts (Dec 12): the state's home count when clearly larger (151 Bay: 91 on the tax list, 171 per the state);
# the state's original build year when the tax year is a much later conversion (150 Bay: 2005 vs 1907)
_bu = pd.to_numeric(B.bhi_units, errors="coerce")
B["homes_used"] = np.where(_bu > B.units * 1.2, _bu, B.units)
_by = pd.to_numeric(B.bhi_built.astype(str).str[-4:], errors="coerce")
# "01/1901" in the state registry is a placeholder (97 registrations, against
# 7 for 1902), not a build year; it is ignored. A round 1900 is not used to override a tax year either, and a tax year of
# 2019 or later (a new building) is never overridden (143 Zabriskie 2024 vs 1925)
_by = _by.where(_by != 1901)
# a conversion is scored by the year its homes were made, so a later tax-list year is no longer
# replaced by an older state year (150 Bay 2005, 450 Ocean 2010, 654 Bergen 2012 now use the tax year)
_ov = pd.Series(False, index=B.index)
B["year_used"] = np.where(_ov, _by, B.year_built)
B["year_used"] = np.where(B.year_used.isna() & (_by >= 1800), _by, B.year_used)
# conversions into housing, scored by the year the homes were made: Modera Lofts, 350 Warren St, a 1905 building converted to 366 rentals in 2015 (CityRealty)
CONVERTED = {"11611-1.01": 2015,
             "15303-12": 2015,      # The Beacon, Criterion (100 Clifton Pl): 271 rentals opened Nov 2015 (MAREJournal)
             "15303-11": 2016,      # The Beacon, Hague (88 Clifton Pl): the sixth and last Beacon building, state registration 2016
             "13402-17.01": 2019}   # 880 Bergen Ave: 10-story office building bought 2015 for 55 homes (Jersey Digs, Mar 2016), state registration 2019
B["year_used"] = B.apply(lambda r: CONVERTED.get(r.lot_id, r.year_used), axis=1)   # no tax-list year: the state registry's build year (Dec 12)
B["age_band"] = pd.cut(B.year_used, [0, 1919, 1959, 1999, 2100], labels=["pre1920", "1920_59", "1960_99", "2000plus"]).astype(object).fillna("unknown").astype(str)
B["log_units"] = np.log(B.homes_used); B["ward"] = B.ward.fillna("unk")
lots = set(B.lot_id)
# opening date for buildings built since 2019: the state's
# initial-registration bill when we have it (190 of 206), otherwise Jan 1 of the year built. City cases and SeeClickFix
# reports from before then are about the old building or the empty site and are not counted. Not applied to older
# buildings: there an "initial registration" can be a new owner re-registering.
_bills = []
for f in sorted(glob.glob("dca_portal_results/*bills*.csv")):
    for x in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        if "Initial Registration" in (x.get("ultra_legacyassessmenttype") or ""):
            _bills.append((x["bhi_registration"], pd.to_datetime(x.get("ultra_billdate"), errors="coerce")))
_reg0 = {}
for reg, d in _bills:
    if pd.notna(d) and (reg not in _reg0 or d < _reg0[reg]): _reg0[reg] = d
OPEN = {}
for _, r in B[B.year_used >= 2019].iterrows():
    ds = [_reg0[x] for x in str(r.bhi_registrations).replace(";", " ").split() if x in _reg0]
    OPEN[r.lot_id] = min(ds) if ds else pd.Timestamp(int(r.year_used), 1, 1)
# the shared opening dates (make_opening_dates.py) win: the first certificate of occupancy comes before the state
# registration (189 Phillip / SciTech Scity: registered May 2026, first TCO Aug 6 2026, "occupying without a CO" case Aug 5)
if os.path.exists("opening_dates.csv"):
    for _r in csv.DictReader(open("opening_dates.csv", encoding="utf-8")):
        if _r["lot_id"] in set(B.lot_id): OPEN[_r["lot_id"]] = pd.Timestamp(_r["opened"])
# too new to score: buildings
# open less than a year before the run date have too little history; left out, listed in out/ for review
_cut = pd.Timestamp(D) - pd.DateOffset(years=1)
_new = [l for l, o in OPEN.items() if o > _cut]
pd.DataFrame([dict(lot_id=l, opened=OPEN[l].date()) for l in _new]).merge(B[["lot_id", "address", "homes_used"]], on="lot_id") \
    .sort_values("opened").to_csv(f"out/condition_score_too_new_{D}.csv", index=False)
print(len(_new), "buildings opened within the last year left out (out/condition_score_too_new_*.csv)")
B = B[~B.lot_id.isin(_new)].copy()
def before_open(lid, date):
    if lid not in OPEN or not date: return False
    t = pd.to_datetime(str(date)[:10], errors="coerce")
    return pd.notna(t) and t < OPEN[lid]
print(len(OPEN), "buildings built since 2019 get an opening date;", sum(1 for _, r in B[B.year_used >= 2019].iterrows() if any(x in _reg0 for x in str(r.bhi_registrations).replace(";", " ").split())), "from the state registration")

# --- city records
searched = set()
for f in sorted(glob.glob("energov_pull/*_done.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")): searched.add(LOTMAP.get(r.get("lot_id", ""), r.get("lot_id", "")))
cc = collections.defaultdict(lambda: dict(complaints=0.0, enforce=0.0, escalated=0, open_cases=0, construct=0.0, fail_order=0.0))
# construction-code cases that are about the safety of an occupied building:
# points per case, time-weighted from 2021; permit paperwork, fees and unclear cases are not counted
CONSTR = [("fee", r"FAILED TO PAY|INSPECTION FEE|INVOICE|FEES? DUE", 0),
          ("illegal occupancy", r"OCCUP\w* (W/O|WITH ?OUT)|CERTIFICATE OF OCCUPANCY|\bC/?O\b FOR UNIT|BEFORE THE US\w* ?OF THE UNIT|ILLEGAL CHANGE|CHANGE OF USE|ILLEGAL (UNIT|APART|DWELL|BASEMENT)|ILLEGALLY CONVERTED|CONVERTED .{0,40}\bUNITS? BUILDING", 3),
          # construction activity, not living conditions, even when the order calls it an imminent hazard (Dec 12:
          # 819 West Side Ave's stop-work and raze orders during its rebuilding)
          ("construction activity", r"STOP WORK|WITHOUT (THE )?BENEFIT OF (PERMIT|UCC)|WITHOUT (A |REQUIRED |UCC )?PERMITS?|W/O PERMIT|\bRAZE|DEMOLI", 0),
          ("unsafe", r"UNSAFE|IMMINENT|COLLAPS|STRUCTURALLY", 10),
          ("facade", r"FACADE|5:23-2\.32", 3),
          ("fire", r"FIRE PROTECTION|SPRINKLER|FIRE ALARM|STANDPIPE|FIRE ESCAPE|SMOKE DET", 3),
          ("elevator", r"ELEVATOR|\bCARS?\b|\bDEVICE|\b[AB]\d{1,2}[\s\.-]|SHEAVE|HOISTWAY|ESCALATOR", 3),
          ("fail order", r"FAIL\w* TO COMPLY|2\.31\(E\)", 0),
          ("permit", r"WITHOUT (A |REQUIRED )?PERMIT|W/O PERMIT|NO PERMIT|FAIL\w* TO (CALL|OBTAIN)|2\.14|2\.18|INSPECTION NOT CALLED|NO FINAL", 0),
          ("trade", r"ELECTRICAL SUBCODE|PLUMBING SUBCODE|MECHANICAL CODE|ELECTRIC|PLUMB|GAS\b|BOILER|HEAT", 1.5)]
ELEV_TEST = re.compile(r"TEST|PERIODIC|OVER ?DUE|CERTIFICATE", re.I)
def constr_class(text):
    t = re.sub(r"\s+", " ", (text or "").upper())
    for n, p_, pts_ in CONSTR:
        if re.search(p_, t): return n, (1.5 if n == "elevator" and ELEV_TEST.search(t) else pts_)
    return "unclear", 0
_cinc = {}
for r in sorted(csv.DictReader(open("city_code_cases.csv", encoding="utf-8")), key=lambda r: r["opened"]):
    lid = LOTMAP.get(r["lot_id"], r["lot_id"])
    if lid not in lots: continue
    searched.add(lid)
    if before_open(lid, r["opened"]): continue
    st = r["status"]
    if st in ("Closed - Unfounded", "Void", "Withdrawn", "NOV - VACANT"): continue
    w = tw(r["opened"])
    if r["kind"] in ("housing complaint", "health complaint") and r["topic"] not in ("garbage / sanitation",):
        cc[lid]["complaints"] += w * sev(r["description"] + " " + r["topic"])
        if not st.lower().startswith("closed") and r["opened"] >= "2024": cc[lid]["open_cases"] += 1
    housing = r["kind"] in ("housing complaint", "health complaint")   # vacant-property and construction cases are not living conditions
    if housing and st in ("NOV Sent", "NOV - LEAD", "NOV - Lead Re-Inspection"): cc[lid]["enforce"] += 2 * max(w, 0.25)
    elif housing and ("Summons" in st or st == "In Violation"): cc[lid]["enforce"] += 3 * max(w, 0.25)
    if st == "Escalated": cc[lid]["escalated"] += 1
    if r["kind"] == "construction code":
        n, pts_ = constr_class(r["description"])
        # one incident = same type at the same building within 90 days (a fire produced four "unsafe" cases at 103 Claremont)
        t0 = pd.Timestamp(r["opened"][:10]) if r["opened"] else None; key = (lid, n)
        if t0 is not None and key in _cinc and abs((t0 - _cinc[key]).days) <= 90: continue
        if t0 is not None: _cinc[key] = t0
        if n == "fail order": cc[lid]["fail_order"] += tw(r["opened"])
        else: cc[lid]["construct"] += pts_ * tw(r["opened"])

# --- SeeClickFix episodes
ep = collections.defaultdict(float); unres = collections.Counter()
rep = sorted(csv.DictReader(open("jc_housing_reports_with_lots.csv", encoding="utf-8")), key=lambda r: r["created_at"])
for r in rep: r["lot_id_best"] = LOTMAP.get(r.get("lot_id_best", ""), r.get("lot_id_best", ""))
# reporter cap: episodes are built from all reports as before (same lot + request type
# within 30 days = one episode); each episode is credited to the reporter who started it, and a reporter is credited
# at most one episode per building per calendar quarter, whatever the request type (Portside: 1,336 reports from one
# account, spread over three request types)
_seen = set(); last = {}
rep = [r for r in rep if not before_open(r.get("lot_id_best", ""), r["created_at"])]
for r in rep:
    lid = r.get("lot_id_best", "")
    if lid not in lots: continue
    t = pd.Timestamp(r["created_at"][:10]); k = (lid, r["request_type"])
    if k in last and (t - last[k]).days <= 30:
        last[k] = t; continue
    last[k] = t
    who = (r.get("reporter_name") or "").strip().lower() or ("id:" + r["id"])
    q = (lid, who, t.year, (t.month - 1) // 3)
    if q in _seen: continue
    _seen.add(q)
    ep[lid] += tw(r["created_at"]) * sev(r.get("summary", "") + " " + r.get("description", ""))
_open_by = collections.defaultdict(set)   # unresolved reports: count reporters, not reports
for r in rep:
    if r.get("lot_id_best") in lots and r["status"] not in ("Closed", "Archived"):
        _open_by[r["lot_id_best"]].add((r.get("reporter_name") or "").strip().lower() or ("id:" + r["id"]))
for k, v in _open_by.items(): unres[k] = len(v)

# --- state re-inspections: how the last cyclical inspection's violations were followed up (Dec 12)
RX = re.compile(r"-(CY|RI(\d+)-CY)-?\s*(\d+/\d+/\d{4})")
ins = collections.defaultdict(list)
_fs = glob.glob("dca_portal_results/*inspection*.csv"); _seen = set()   # refresh pulls first (newest first): their copy of a record wins
for f in sorted([x for x in _fs if "refresh" in x], reverse=True) + sorted([x for x in _fs if "refresh" not in x]):
    for x in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        if x.get("record_id") in _seen: continue
        _seen.add(x.get("record_id"))
        if "-OB-" in (x.get("ultra_name") or ""): continue   # Dec 22: an obstruction visit is not an inspection
        m = RX.search(x.get("ultra_name", "") or "")
        if m: ins[x["bhi_registration"]].append((m.group(3), int(m.group(2) or 0), x.get("statuscode", ""), float(x.get("ultra_noofviolations") or 0), x.get("ultra_startdate") or ""))
DONE = ("Completed", "Suspended Under Appeal", "Suspended", "Obstruction")   # re-inspection held, count known (appeals: the owner contests the orders)
# hand updates from the portal newer than our pulls (replace the pulled row with the same name)
for x in csv.DictReader(open("dca_inspection_updates_manual.csv", encoding="utf-8")):
    m = RX.search(x["ultra_name"]); reg = x["bhi_registration"]
    ins[reg] = [z for z in ins[reg] if not (z[0] == m.group(3) and z[1] == int(m.group(2) or 0))]
    ins[reg].append((m.group(3), int(m.group(2) or 0), x["statuscode"], float(x["ultra_noofviolations"]), x.get("inspection_date") or ""))
FU = {}
for reg, v in ins.items():
    # fixed order (was set order, which changed between runs). Two records for one stage: earliest visit first.
    v = sorted(set(v), key=lambda z: (z[1], pd.Timestamp(z[4]) if z[4] else pd.Timestamp.max, z[2], z[3], z[0]))
    cy = [z for z in v if z[1] == 0 and z[2] == "Completed"]
    if not cy: continue
    last = max(cy, key=lambda z: (pd.Timestamp(z[0]), pd.Timestamp(z[4]) if z[4] else pd.Timestamp.min)); d0, n0 = last[0], last[3]
    # a second "RI1" can fall after an "RI2", so order by visit date, not by label.
    # An undated record (obstruction, appeal) goes right after the latest dated visit of its own or an earlier stage.
    ri = [z for z in v if z[0] == d0 and z[1] > 0]
    when = lambda z: pd.Timestamp(z[4]) if z[4] else max([pd.Timestamp(q[4]) for q in ri if q[4] and q[1] <= z[1]], default=pd.Timestamp.min)
    ri = sorted(ri, key=lambda z: (when(z), not z[4], z[1]))
    done = [z for z in ri if z[2] in DONE]
    left_first = done[0][3] if done else None
    left_now = done[-1][3] if done else None
    # violation-months (Dec 12): from the first re-inspection on, each re-inspection's count is taken as open until the
    # next one; after the last one, until now but for at most 12 months (later than that, the state data is probably stale)
    vm, open_ended = 0.0, False
    dd = [z for z in done if z[4]]
    for k, z in enumerate(dd):
        t = pd.Timestamp(z[4])
        if k + 1 < len(dd): t2 = pd.Timestamp(dd[k + 1][4])
        else:
            t2 = min(NOW, t + pd.Timedelta(days=365))
            open_ended = z[3] > 0 and (NOW - t).days > 365
        # each stretch weighs like other records, half per 2 years back from its end
        if z[3] > 0: vm += z[3] * max(0, (t2 - t).days) / 30.44 * tw(t2)
    FU[reg] = dict(vm=vm, open_ended=open_ended, cy_date=d0, cy_viol=n0, left_first=left_first, later=sum(z[3] for z in done[1:]),
                   reinsp_with_viol=sum(1 for z in done if z[3] > 0), left_now=left_now,
                   overdue=(not done) and n0 > 0 and (NOW - pd.Timestamp(d0)).days > 365)   # violations found, no re-inspection in a year
# a lot can hold several registrations (474 Warren: two towers): add them up, each at its own latest cyclical inspection
def fu(lot_regs):
    regs = [FU[r] for r in dict.fromkeys(str(lot_regs).replace(";", " ").split()) if r in FU]
    if not regs: return {}
    w = lambda d: 0.5 if (NOW - pd.Timestamp(d["cy_date"])).days > 5 * 365.25 else 1.0
    known = [d for d in regs if d["left_first"] is not None]
    return dict(cy_viol=sum(d["cy_viol"] * w(d) for d in regs), cy_date=max(regs, key=lambda d: pd.Timestamp(d["cy_date"]))["cy_date"],
                cy_viol_known=sum(d["cy_viol"] for d in known), left_first=sum(d["left_first"] for d in known) if known else np.nan,
                later=sum(d["later"] for d in known), reinsp_with_viol=max((d["reinsp_with_viol"] for d in regs), default=0),
                left_now=sum(d["left_now"] for d in known) if known else np.nan,
                overdue_viol=sum(d["cy_viol"] for d in regs if d["overdue"]),
                vm=sum(d["vm"] for d in regs), open_ended=any(d["open_ended"] for d in regs))
B["_fu"] = B.bhi_registrations.map(fu)
g = lambda k: B._fu.map(lambda d: d.get(k, np.nan) if d else np.nan)
B["violations_left_at_first_reinspection"] = g("left_first")
B["share_left_at_first_reinspection"] = (g("left_first") / g("cy_viol_known").replace(0, np.nan)).round(2)
B["later_reinspection_violations"] = g("later")
B["reinspections_with_violations"] = g("reinsp_with_viol")
B["violations_still_open"] = g("left_now")
B["overdue_unverified_violations"] = g("overdue_viol")
B["violation_months"] = g("vm").round(1)
B["needs_state_refresh"] = g("open_ended").map(lambda v: "yes: violations open at the last re-inspection, nothing newer in our data for 12+ months" if v is True else "")
_s = B.share_left_at_first_reinspection.dropna(); TYPICAL_LEFT = float(_s[g("cy_viol_known")[_s.index] >= 10].mean())
print("average share left at first re-inspection (buildings with 10+ violations):", round(TYPICAL_LEFT, 3))

# --- assemble components
num = lambda c: pd.to_numeric(B[c], errors="coerce")
B["has_state"] = B.dca_last_inspection.notna()
age_yrs = (NOW - pd.to_datetime(B.dca_last_inspection, errors="coerce")).dt.days / 365.25
_one = num("dca_last_inspection_violations").fillna(0) * np.where(age_yrs > 5, 0.5, 1.0)
_sum = g("cy_viol")   # summed across the lot's registrations
B["state_viol"] = np.where(B.has_state, np.where(_sum.notna(), np.maximum(_sum.fillna(0), _one), _one), np.nan)
B["has_city"] = B.lot_id.isin(searched)
B["city_complaints"] = np.where(B.has_city, B.lot_id.map(lambda x: cc[x]["complaints"] if x in cc else 0.0), np.nan)
B["city_construction"] = np.where(B.has_city, B.lot_id.map(lambda x: cc[x]["construct"] if x in cc else 0.0), np.nan)
B["city_failed_orders"] = np.where(B.has_city, B.lot_id.map(lambda x: cc[x]["fail_order"] if x in cc and cc[x]["construct"] > 0 else 0.0), np.nan)   # only where a counted violation exists
B["city_enforce"] = np.where(B.has_city, B.lot_id.map(lambda x: cc[x]["enforce"] if x in cc else 0.0), np.nan) + B.city_construction.fillna(0)
B["scf_episodes"] = B.lot_id.map(lambda x: ep.get(x, 0.0))
B["notfixed"] = ((num("dca_continuing_violation_penalties").fillna(0) > 0).astype(int) * 2
                 + (num("dca_open_balance").fillna(0) > 0).astype(int) + (num("dca_open_judgments").fillna(0) > 0).astype(int) * 2
                 + B.lot_id.map(lambda x: cc[x]["escalated"] if x in cc else 0) * 2
                 + B.lot_id.map(lambda x: cc[x]["open_cases"] if x in cc else 0)
                 + B.city_failed_orders.fillna(0).clip(0, 2)
                 + B.lot_id.map(lambda x: min(unres.get(x, 0), 3))
                 # follow-through: share of violations still open at the first re-inspection (0-4), each further
                 # re-inspection that still found violations (+1, up to 4), violations still open now (+2)
                 + (4 * B.share_left_at_first_reinspection.fillna(0)).clip(0, 4)
                 + (B.reinspections_with_violations.fillna(0) - 1).clip(0, 4)
                 + (B.violations_still_open.fillna(0) > 0).astype(int) * 2)

# peer score state part: the same persistence measure as the overall score, not the first count an inspector finds
#  (SEVERITY=0 turns it off): weight the state counts by what the itemized report found, using the ratio of
# severity points to items in the building's latest report (make_report_severity.py), scaled so the average is 1;
# buildings without a report keep their counts
SEV = pd.Series(1.0, index=B.index)
if os.environ.get("SEVERITY") != "0" and os.path.exists(f"out/report_severity_{D}.csv"):
    _sv = pd.read_csv(f"out/report_severity_{D}.csv", dtype={"lot_id": str})
    _sv = _sv[_sv.report_items > 0]
    _avg = _sv.severity_points.sum() / _sv.report_items.sum()
    _r = (_sv.severity_points / _sv.report_items / _avg).clip(0.1, 5)
    SEV = B.lot_id.map(dict(zip(_sv.lot_id, _r))).fillna(1.0)
    print(f"severity weighting on: {SEV.ne(1).sum()} buildings with reports; average points per item {_avg:.2f}")
# slow fixes: the time
# violations stay open is weighted by the report's mix, a serious item (life safety, pests, leaks / mold, heat) 3 and a
# minor one 0.5 (paperwork and no-access 0), scaled so the city average is 1
PER = pd.Series(1.0, index=B.index)
if os.environ.get("SEVERITY") != "0" and os.path.exists(f"out/report_severity_{D}.csv") and "serious_flagged" in _sv.columns:
    _n = (_sv.serious_flagged + _sv.minor_items)
    _sv2 = _sv[_n > 0]; _n = _n[_n > 0]
    _pp = (3 * _sv2.serious_flagged + 0.5 * _sv2.minor_items) / _n
    _pavg = (3 * _sv2.serious_flagged.sum() + 0.5 * _sv2.minor_items.sum()) / _n.sum()
    PER = B.lot_id.map(dict(zip(_sv2.lot_id, (_pp / _pavg).clip(0.1, 5)))).fillna(1.0)
B["state_viol"] = B.state_viol * SEV
for _c in ["violation_months", "overdue_unverified_violations"]:
    B[_c] = B[_c] * PER
B["state_persist"] = np.where(B.has_state, 0.1 * B.state_viol.fillna(0) + B.violation_months.fillna(0) / 3 + TYPICAL_LEFT * B.overdue_unverified_violations.fillna(0), np.nan)
K = 3   # small-number cushion: one or two records barely move a building
def ratio(col, mask):
    df = B[mask].copy(); df["y"] = df[col]
    m = smf.glm("y ~ log_units + C(age_band) + C(ward)", df, family=sm.families.Poisson()).fit()
    e = pd.Series(np.nan, index=B.index); e[mask] = m.predict(df)
    r = (B[col] + K) / (e + K); r[~mask] = np.nan
    return e, r
for col, mask in [("state_persist", B.has_state), ("city_complaints", B.has_city), ("city_enforce", B.has_city), ("scf_episodes", B.index == B.index), ("notfixed", B.index == B.index)]:
    B[col + "_expected"], B[col + "_ratio"] = ratio(col, mask)

# each part on an absolute scale: 50 = as expected, 75 = double, 25 = half, 100 = 4x or more, 0 = a quarter or less
def pts(r): return (50 + 25 * np.log2(r)).clip(0, 100)
for c in ["state_persist", "city_enforce", "city_complaints", "scf_episodes", "notfixed"]:
    B[c + "_pts"] = pts(B[c + "_ratio"])
B["inspector_score"] = B[["state_persist_pts", "city_enforce_pts"]].mean(axis=1, skipna=True).round(1)
B["tenant_score"] = B[["city_complaints_pts", "scf_episodes_pts"]].mean(axis=1, skipna=True).round(1)
B["notfixed_score"] = B["notfixed_pts"].round(1)
W = {"inspector": 0.6, "tenant": 0.3, "notfixed": 0.1}
def composite(w):
    num_ = sum(B[t + "_score"].fillna(0) * x for t, x in w.items()); den_ = sum(B[t + "_score"].notna() * x for t, x in w.items())
    c = (num_ / den_).round(1); c[~(B.has_state | B.has_city)] = np.nan   # SeeClickFix only: not enough data
    return c
B["condition_score"] = composite(W)
# weight test: does the ranking hold under other splits?
_alt = {"50/40/10": {"inspector": .5, "tenant": .4, "notfixed": .1}, "70/20/10": {"inspector": .7, "tenant": .2, "notfixed": .1},
        "60/40/0": {"inspector": .6, "tenant": .4, "notfixed": 0}, "45/45/10": {"inspector": .45, "tenant": .45, "notfixed": .1}}
_top = set(B.nlargest(50, "condition_score").lot_id)
for k, w in _alt.items():
    c = composite(w); m = c.notna()
    print("weights", k, "rank correlation", round(B.condition_score[m].rank().corr(c[m].rank()), 3), "| top-50 overlap", len(_top & set(B.assign(c=c).nlargest(50, "c").lot_id)))
# --- total score: absolute size of the
# problem, not compared with peers. Problem points = state violations at the last inspection (half if 5+ years old)
# + 2 x violations still open now + city notices / summonses (weighted) + 5 x city complaints (weighted)
# + 5 x SeeClickFix episodes (weighted) + 10 x not-fixed points other than follow-through
# v4: built around what stays broken, not what an inspector
# first finds, and reported as raw points (no percentile, which made every big building with a routine inspection top 1%).
#   0.1 x violations at the last cyclical inspection (all registrations on the lot; half weight if 5+ years old)
# + 1 x violations still open at the first re-inspection
# + 0.5 x violations found at each later re-inspection
# + overdue, unverified: re-inspection not held a year on -> the average share left (mean, 10+ violation buildings) x violations found
# + 10 each: continuing-violation penalties, open state judgment, escalated city case; 5 for an unpaid state balance
# + city notices / summonses (weighted) + 5 x city complaints + 5 x SeeClickFix episodes (both weighted, reporter-capped)
# v4.2 (Dec 12): the persisting part is violation-months / 3 (open-ended months capped at 12) instead of
# left-at-first-re-inspection + 0.5 x later counts, so violations fixed soon after the first re-inspection weigh little
B["state_persist_points"] = (0.1 * B.state_viol.fillna(0) + B.violation_months.fillna(0) / 3 + TYPICAL_LEFT * B.overdue_unverified_violations.fillna(0)).round(1)
B["penalty_points"] = (10 * ((num("dca_continuing_violation_penalties").fillna(0) > 0).astype(int) + (num("dca_open_judgments").fillna(0) > 0).astype(int)
                             + B.lot_id.map(lambda x: cc[x]["escalated"] if x in cc else 0))
                       + 5 * (num("dca_open_balance").fillna(0) > 0).astype(int) + 5 * B.city_failed_orders.fillna(0)).round(1)
B["complaint_points"] = (B.city_enforce.fillna(0) + 5 * B.city_complaints.fillna(0) + 5 * B.scf_episodes.fillna(0)).round(1)
B["problem_points"] = (B.state_persist_points + B.penalty_points + B.complaint_points).round(1)
B.loc[~(B.has_state | B.has_city), "problem_points"] = np.nan
B["problem_points_per_10_homes"] = (10 * B.problem_points / B.homes_used).round(1)
# --- OVERALL SCORE: the same parts as
# the peer score, but each as a rate per home compared with the whole city (no adjustment for size, age or ward).
# Expected at the city's average rate = city rate per home x the building's homes (no adjustment for size, age or
# ward); ratio = (observed + 3) / (expected + 3), the same small-number cushion as the peer score, so one complaint at a
# 3-home building does not max out the scale. Scale as the peer score: 50 = the city's average rate, +25 per doubling.
# (A first try that pulled rates toward the city rate as if each building had 10 more homes was too weak for sparse
# counts: 3- to 7-home buildings with one or two reports filled the top and big quiet buildings scored 0.)
def rate_pts(x, mask):
    x = x.fillna(0); h = B.homes_used
    city = x[mask].sum() / h[mask].sum()
    return (50 + 25 * np.log2((x + K) / (city * h + K))).clip(0, 100).where(mask)
_all = B.index == B.index
B["ov_state_pts"] = rate_pts(B.state_persist_points, B.has_state)
B["ov_city_enforce_pts"] = rate_pts(B.city_enforce, B.has_city)
B["ov_city_complaints_pts"] = rate_pts(B.city_complaints, B.has_city)
B["ov_scf_pts"] = rate_pts(B.scf_episodes, _all)
# penalties, judgments and failed orders are one-per-building events, so this part is compared per building, not per home
_pp = B.penalty_points.fillna(0); _pe = _pp.mean()
B["ov_penalty_pts"] = (50 + 25 * np.log2((_pp + K) / (_pe + K))).clip(0, 100)
B["overall_inspector"] = B[["ov_state_pts", "ov_city_enforce_pts"]].mean(axis=1, skipna=True).round(1)
B["overall_tenant"] = B[["ov_city_complaints_pts", "ov_scf_pts"]].mean(axis=1, skipna=True).round(1)
B["overall_notfixed"] = B.ov_penalty_pts.round(1)
_num = B.overall_inspector.fillna(0) * .6 + B.overall_tenant.fillna(0) * .3 + B.overall_notfixed.fillna(0) * .1
_den = B.overall_inspector.notna() * .6 + B.overall_tenant.notna() * .3 + B.overall_notfixed.notna() * .1
B["overall_score"] = (_num / _den).round(1).where(B.has_state | B.has_city)
B["overall_rank"] = B.overall_score.rank(ascending=False, method="min")
B["coverage"] = np.select([B.has_state & B.has_city, B.has_state, B.has_city], ["state + city + SeeClickFix", "state + SeeClickFix (no city search)", "city + SeeClickFix (no state inspection)"], "SeeClickFix only")
B["confidence"] = np.select([B.has_state & B.has_city, B.has_state | B.has_city], ["full", "partial"], "not scored")
B["peer_score"] = B.condition_score
cols = ["lot_id", "address", "merged_lots", "ward", "units", "homes_used", "year_built", "year_used", "owner_raw", "portfolio_id", "portfolio_name", "overall_score", "overall_rank", "peer_score", "overall_inspector", "overall_tenant", "overall_notfixed", "needs_state_refresh", "problem_points", "problem_points_per_10_homes", "state_persist_points", "penalty_points", "complaint_points", "confidence", "coverage",
        "inspector_score", "tenant_score", "notfixed_score", "dca_last_inspection", "dca_last_inspection_violations", "state_viol", "state_persist", "state_persist_expected",
        "violation_months", "violations_left_at_first_reinspection", "share_left_at_first_reinspection", "later_reinspection_violations", "reinspections_with_violations", "violations_still_open", "overdue_unverified_violations", "city_enforce", "city_construction", "city_failed_orders", "city_enforce_expected", "city_complaints", "city_complaints_expected", "scf_episodes", "scf_episodes_expected", "notfixed"]
O = B[cols].sort_values("overall_score", ascending=False)
for c in O.columns:
    if O[c].dtype.kind == "f" and c not in ("peer_score", "overall_score", "overall_rank", "overall_inspector", "overall_tenant", "overall_notfixed", "inspector_score", "tenant_score", "notfixed_score"): O[c] = O[c].round(2)
O.to_csv(f"out/building_condition_scores_{D}.csv", index=False)
# landlords: home-weighted average over scored buildings, groups with 3+ scored buildings
S = B[B.portfolio_id.notna() & B.condition_score.notna()]
def wavg(x, c):
    v = x[c].notna(); return round(np.average(x.loc[v, c], weights=x.loc[v, "homes_used"]), 1) if v.any() else np.nan
G = S.groupby(["portfolio_id", "portfolio_name"]).apply(lambda x: pd.Series(dict(
    buildings=len(x), homes=int(x.units.sum()), full_coverage_buildings=int((x.confidence == "full").sum()),
    overall_score=wavg(x, "overall_score"), peer_score=wavg(x, "condition_score"), problem_points=round(x.problem_points.sum(), 1),
    problem_points_per_10_homes=round(10 * x.problem_points.sum() / x.homes_used.sum(), 1), inspector_score=wavg(x, "inspector_score"),
    tenant_score=wavg(x, "tenant_score"), notfixed_score=wavg(x, "notfixed_score")))).reset_index()
G = G[G.buildings >= 3].sort_values("overall_score", ascending=False)
G.to_csv(f"out/landlord_condition_scores_{D}.csv", index=False)
print(len(O), "buildings;", O.confidence.value_counts().to_dict(), "|", len(G), "landlords with 3+ buildings")
