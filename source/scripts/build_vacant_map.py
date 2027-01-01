"""Vacant lots map (separate artifact). Usage: build_vacant_map.py <lots.geojson>
Vacant lot = tax class 1 (vacant land), on the city's vacant lot / vacant building / abandoned property list, or a
parking / vacant-land building description (same definition as vacant_holders.py, but all owners are kept and sorted
into owner kinds). Owner groups are the landlord groups from build_portfolios.py (jc_portfolios.csv), so linked LLCs
appear as one owner with the evidence that links them, as on the Top landlords tab.
Reads the boundary, street and redevelopment-plan layers from the built housing map (jc_housing_map.html) so both maps
draw the same base. Writes out/vacant_map/: index.html (from vacant_template.html), base.json, lots.json, groups.json."""
import csv, collections, json, os, re, sys
G = sys.argv[1]
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
M = {r["block_lot"]: r for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}
# Owner-reported plans not yet in the city's planning records
PLANX = {r["lot_id"]: r for r in csv.DictReader(open("planned_homes_overrides.csv", encoding="utf-8"))} if os.path.exists("planned_homes_overrides.csv") else {}
for _lid, _p in PLANX.items():
    _m = M.setdefault(_lid, {"block_lot": _lid})
    _m["homes_pipeline"] = _p["homes_planned"]
    _m["approvals"] = (("planned %s homes (%s)" % (_p["homes_planned"], _p["source"])) if float(_p["homes_planned"] or 0) else "part of the planned 30-home building at 326-328 Johnston Ave; homes counted there") + ("; " + _m["approvals"] if _m.get("approvals") else "")
# Pipeline updates from the partner project (Dec 15, partner_inputs/pipeline_changes_*.csv): statuses, home counts, lot
# corrections, denied or withdrawn plans, new projects. Phase splits, dates and stories are not used here.
import glob as _glob
_ST = {"approved": "approved", "under construction": "approved; under construction", "heard (decision unknown)": "heard (decision unknown)"}
def _pp(l): return float((M.get(l) or {}).get("homes_pipeline") or 0)
for _f in sorted(_glob.glob("partner_inputs/pipeline_changes_*.csv")):
    for _r in csv.DictReader(open(_f, encoding="utf-8")):
        _lots = [x for x in (_r["lots"] or "").split(";") if x]; _ch = _r["change"]; _tag = f"{_r['project']}; pipeline update {_r['date']}"
        if _ch == "status" and _r["after"] in _ST:
            for _l in _lots:
                _m = M.setdefault(_l, {"block_lot": _l}); _old = _m.get("approvals") or ""
                _m["approvals"] = f"{_ST[_r['after']]} ({_tag})" + (f"; {_old}" if _old and "approv" in _ST[_r["after"]] else "")
        elif _ch == "homes":
            _new = float(_r["after"]); _cur = [_pp(l) for l in _lots]; _tot = sum(_cur)
            _share = [c / _tot * _new for c in _cur] if _tot else [_new] + [0] * (len(_lots) - 1)
            for _l, _v in zip(_lots, _share):
                M.setdefault(_l, {"block_lot": _l})["homes_pipeline"] = str(round(_v))
        elif _ch == "removed (homes 0)" and re.search(r"Denied|Withdrawn", _r["evidence_and_source"] or ""):
            for _l in _lots:
                if _l in M:
                    M[_l]["homes_pipeline"] = "0"
                    M[_l]["approvals"] = ("denied (extension)" if "Denied" in _r["evidence_and_source"] else "withdrawn") + f" ({_tag})"
        elif _ch == "lots":
            _was = [x for x in (_r["before"] or "").split(";") if x and x not in _lots]
            for _w in _was:
                if _w in M and _lots:
                    _t = M.setdefault(_lots[0], {"block_lot": _lots[0]})
                    if not _pp(_lots[0]) and _pp(_w): _t["homes_pipeline"] = M[_w]["homes_pipeline"]
                    M[_w]["homes_pipeline"] = "0"    # the old lot's own planning cases stay with it
        elif _ch == "added" and _lots:
            _m = M.setdefault(_lots[0], {"block_lot": _lots[0]}); _hm = re.search(r"([\d,]+) homes", _r["evidence_and_source"] or "")
            _m["homes_pipeline"] = (_hm.group(1).replace(",", "") if _hm else _r["after"].split()[0])
            _m["approvals"] = f"approved ({_tag}; {(_r['evidence_and_source'] or '').split('|')[-1].strip()[:90]})"
# Planning case cited for a lot, corrected by hand where the partner's lot table matched the wrong case (Dec 2, population-model
# chat): 364 Sixth St's approval is P21-035 (7 stories, 17 homes); P2024-0008 (115 homes) is 33-39 Division St.
# both sites are under way (checked in the city portal); 341 and 359 Johnston are separate projects.
_MEC = "P2023-0107 (235 homes in three buildings, approved Oct 2025; building 1 with 60 homes under construction)"
_J341 = "P20-140 (35 homes, approved; no construction permit found, registered as a vacant lot Oct 2026)"
# Namdar footprints, from its redevelopment agreement (Hudson County Bk 10029 Pg 75, recorded Dec 9 2026) and planning cases
_N6 = "P2026-0119 (1,033 homes at 32-40 Cottage St and 703-707 Newark Ave, filed Jul 2026, pending; 648 homes approved Jan 2025)"
_N8 = "P2025-0218 (850 homes at 34-46 Van Reipen Ave, filed Oct 2025, pending)"
_NH = "P2025-0133 (Homestead Market, 1,517 homes in two towers, approved Aug 2026)"
_NL = "P2025-0067 (8-16 Lott St, 1,049 homes, approved Jun 2026; foundation permit issued)"
_NOT = "; Namdar Group's plan, lot not in its name yet"
_NAM = {**{f"7902-{i}": _N6 for i in (46, 47, 48, 49)}, **{f"7902-{i}": _N6 + _NOT for i in (22, 23, 24, 50)},
        **{f"7903-{i}": _N8 for i in (40, 43, 44, 46, 47)}, **{f"7903-{i}": _N8 + _NOT for i in (41, 42, 45)},
        **{f"7904-{i}": _NH for i in ("5", "6", "7", "8.01", "9", "10", "11")}, **{f"8001-{i}": _NL for i in range(16, 24)},
        "16803-75.01": "P20-145 (22 homes, approved; under construction)", "16701-24.01": "P21-059 (22 homes, approved Sep 2021; not started)"}
_S506 = "P2025-0169 (506 Summit Ave, 696 homes on seven lots, pending; not approved)"
APPROVAL_FIX = {**_NAM, **{l: _S506 for l in ("9605-4", "9605-2.01", "9605-3", "9604-11", "9604-12", "9604-13", "10803-27.01")},
                **{f"7905-{i}": "" for i in range(5, 12)},   # P2025-0133 (Homestead Market) is block 7904, not 53-65 Van Reipen
                "25901-44": "",   # 42-46 Van Nostrand: P2023-0093 only splits the lot (May 27 2025 agenda), no new homes; 515 was a mix-up
                "9803-8": "P21-035 (17u, approved; extended 2024, 2025, 2026)",
                # 400-420 Marin Blvd (P22-097) is lots 11603-3.03 and 11603-47.02,
                # not 11603-50.01 (400 Marin, the built commercial lot); Canal Crossing Phase 1 is 21501-20.01 (900 Garfield
                # Ave) and 21501-19.01, not 21501.02-1.01 (not on the tax list); homes not yet confirmed
                "11603-50.01": "",
                # later the same day: P22-097's building is 99 Provost St (11603-51.01, Hudson Exchange Phase 2, 802 homes on
                # the 2026 tax list), built; the older lots keep no approval
                "11603-47.02": "", "11603-3.03": "",
                **{"15401-%d" % i: _MEC for i in range(12, 26)}, **{l: _J341 for l in ("19001-3", "19001-4", "19001-5")},
                "17403-1": "P2024-0173 (35 homes, approved; under construction)", "17403-2": "P2024-0173 (part of 359-361 Johnston Ave; under construction)",
                "21501-19.01": "Canal Crossing Phase 1 (approved; its 293 homes are counted on 21501-20.01, 900 Garfield Ave)"}
M.setdefault("8001-16", {"block_lot": "8001-16"})["homes_pipeline"] = "1049"   # as approved Jun 9 2026 (1,141 when filed)
for _l in range(17, 24):
    if f"8001-{_l}" in M: M[f"8001-{_l}"]["homes_pipeline"] = "0"
for _k, _v in APPROVAL_FIX.items():
    if _k in M: M[_k]["approvals"] = _v
# board applications, agency plans and construction status checked in the city portal (make_planning_cases.py)
CASES = {r["lot_id"]: r for f in sorted(_glob.glob("partner_inputs/planning_cases_*.csv")) for r in csv.DictReader(open(f, encoding="utf-8"))}
for _l, _r in CASES.items():
    _m = M.setdefault(_l, {"block_lot": _l})
    if _r["homes_planned"] != "": _m["homes_pipeline"] = _r["homes_planned"]
    _m["approvals"] = _r["text"]
DT = {r["group_id"]: r for r in csv.DictReader(open("distress_list.csv", encoding="utf-8"))}
lists = collections.defaultdict(set)
for name, tag in (("vacant_lot_list", "city vacant lot list"), ("vacant_building_list", "city vacant building list"),
                  ("apra_list", "city abandoned property list")):
    for r in csv.DictReader(open(f"city_lists/{name}.csv", encoding="utf-8")):
        if r["lot_id"]: lists[r["lot_id"]].add(tag)
GOV = re.compile(r"JERSEY CITY|CITY OF|HOUSING AUTH|REDEVELOPMENT|STATE OF|COUNTY|BOARD OF ED|UNITED STATES|TRANSIT|PORT AUTH|"
                 r"PSE&G|PUBLIC SERVICE|CONRAIL|RAILROAD|RAILWAY|TURNPIKE|SECRETARY OF HOUSING|VERIZON|UNITED WATER|SUEZ|MUNICIPAL|"
                 r"J C REDEV|JCRA|HUDSON COUNTY|N J |NEW JERSEY", re.I)
INST = re.compile(r"CHURCH|PARISH|DIOCESE|TEMPLE|MOSQUE|MASJID|CONGREGATION|CEMETERY|UNIVERSITY|COLLEGE|HOSPITAL|SCHOOL|MINISTR|"
                  r"BAPTIST|EPISCOPAL|ISLAMIC|SYNAGOGUE|ARCHDIOCESE|FOUNDATION|COMMUNITY DEV", re.I)

def kind(r):
    o, t = r["owner"] or "", r["owner_type"]
    if t == "government/utility" or GOV.search(o): return "gov"
    if t == "institution" or INST.search(o): return "inst"
    if t == "condo/association": return "condo"
    if t in ("individual", "unknown"): return "ind"          # unknown = no name on the tax list (some are withheld by law): never show its address
    return "co"

def num(x):
    try: return float(x)
    except Exception: return 0.0

# Lot outlines
geo = {}
for f in json.load(open(G))["features"]:
    p = f["properties"]; lid = f"{p['block']}-{p['lot']}"
    g = f["geometry"]
    if not g: continue
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    rings = [[[round(x, 5), round(y, 5)] for x, y in poly[0]] for poly in polys]
    geo[lid] = rings

# Unbuildable lots from the partner buildout model (jc_unbuildable_lots.csv, Dec 1): rail, streets, parks, slivers, water...
UNBUILD = {r["block_lot"]: r["group"] for r in csv.DictReader(open("partner_inputs/jc_unbuildable_lots.csv", encoding="utf-8"))}
UNB_WHY = {r["block_lot"]: r["reason"] for r in csv.DictReader(open("partner_inputs/jc_unbuildable_lots.csv", encoding="utf-8"))}
DROPPED = collections.Counter()
DONE, GOING_UP = {}, {}
for _p in csv.DictReader(open("partner_inputs/project_schedule.csv", encoding="utf-8")):
    for _k in re.findall(r"\d+(?:\.\d+)?-\d+(?:\.\d+)?", _p["block_lots"]):
        if _p["status"] == "built" or (_p["status"] == "under construction" and re.search(r"\bCO issued", _p["basis"])): DONE[_k] = _p["basis"]
        elif _p["status"] == "under construction": GOING_UP[_k] = _p["basis"]
# Piers, water and permanent parkland: left out whatever the lot's type, and kept out of assemblages. A lot is parkland or water when
#  - the partner's unbuildable list calls it a park, open space, playground, pier, marina, dock, walkway or water; or
#  - its tax-list description is a pier, helipad, underwater lot, riparian grant, docks, marina, waterfront walkway, park,
#    playground or tennis courts; or
#  - its address is a body of water (Hudson River, New York Bay, Tidewater Basin, Hackensack River) and a public body owns it; or
#  - the NJ Department of Environmental Protection owns it (Liberty State Park and Caven Point in Jersey City).
PK_UNB = re.compile(r"PARK\b|OPEN SPACE|PLAYG|PIER|MARINA|DOCK|WALKWAY|PROMENADE|UNDERWATER|RIPARIAN|\bWATER\b|BEACH", re.I)
PK_DESC = re.compile(r"^\s*(PIER|HELIPAD|UNDER ?WATER|RIPARIAN|DOCKS?|MARINA|WALKWAY|PARK|PLAYGROUND|PLAY GROUND|TENNIS)\b|PIER ?#? ?\d|AMADEL PIER", re.I)
PK_ADDR = re.compile(r"HUDSON R|HUD\.? ?R|N\.? ?Y\.? ?BAY|NEW YORK BAY|TIDE ?WATER BASIN|HACKENSACK RIV|HACK\. ?RIV|PT\.? ?OF LIBERTY PARK", re.I)
PK_PUB = re.compile(r"CITY OF|CIT OF|JERSEY CITY REDEV|STATE OF|N ?J |NJDEP|DEPT|COUNTY OF|PORT AUTH", re.I)
PK_DEP = re.compile(r"DEPT\.? OF ENV|ENVIR(ONMENTAL)? PRO|NJDEP|DEPT CONS & ECON", re.I)
def parkland(lid, r, desc):
    own = (r.get("owner_raw") or r["owner"] or "").upper()
    if lid in XHAND: return XHAND[lid]
    _w = re.sub(r"street, rail, utility or park|parking or open space of the same owner's apartment building|\(walkway, canal bed[^)]*\)?", "", UNB_WHY.get(lid) or "", flags=re.I)
    if lid in UNB_WHY and PK_UNB.search(_w): return "partner list: " + UNB_WHY[lid][:60]
    if PK_DESC.search(desc or ""): return "tax-list description: " + desc.strip()
    if PK_ADDR.search(r["address"] or "") and PK_PUB.search(own): return "public land on the water: " + r["address"]
    if PK_DEP.search(own): return "state parkland (NJ DEP: Liberty State Park, Caven Point)"
    return ""
PARKLAND = {}
# Lots named by hand (vacant_map_exclusions.csv): piers and parkland the rules above cannot see, with the source
XHAND = {r["lot_id"]: r["reason"] for r in csv.DictReader(open("vacant_map_exclusions.csv", encoding="utf-8"))} if os.path.exists("vacant_map_exclusions.csv") else {}
PARKING = re.compile(r"PARKING|PAVED|DRIVEWAY|PKG")
EXCLUDE = re.compile(r"\b(PARK|PLAY ?GROUND|CHURCH|CHAPEL|SCHOOL|FIRE|POLICE|CEMETERY)\b")
PUBLICX = re.compile(r"BOARD OF EDUCATION|SCHOOL|REDEVELOP|STATE OF N|HOUSING AUTHORITY|CITY OF JERSEY|COUNTY OF HUDSON|NJ TRANSIT|NEW JERSEY TRANSIT|EDUCATIONAL FACILITIES")
VCASE = collections.defaultdict(int)
for _r in csv.DictReader(open("city_code_cases.csv", encoding="utf-8")):
    if (_r["status"] or "") in ("Closed - Unfounded", "Void"): continue            # the city found it was not vacant
    if _r["kind"] == "vacant property" or (_r["status"] or "").upper() == "NOV - VACANT":
        _y = re.search(r"\b(20\d\d)\b", _r["opened"] or "") or re.search(r"-(20\d\d)$", _r["case_number"] or "")
        VCASE[_r["lot_id"]] = max(int(_y.group(1)) if _y else 9999, VCASE[_r["lot_id"]])      # year of the latest case
# Lots the tax list still shows as vacant land but where homes now stand, on evidence of a certificate of occupancy
# (owner_overrides.csv / year_built_overrides.csv; partner pipeline changes, Dec 15: 126 DeKalb, 187 Columbia, 33 Bleecker...)
# Certificates of occupancy for homes in the city portal pulls: newest date per lot. A certificate newer than the vacancy
# evidence means the building is in use again. Shop and office certificates (change of use, fit-out) do not count.
import glob
CODATE = {}
_COM = re.compile(r"change of use|tire|office|fit.?out|retail|restaurant|store only|academy|sign\b", re.I)
for _f in glob.glob("energov_pull/*records*.csv") + glob.glob("energov_records/*.csv"):
    for _r in csv.DictReader(open(_f, encoding="utf-8-sig", errors="replace")):
        _n = _r.get("CaseNumber") or ""
        if not _n.startswith("CO-") or not re.search(r"issued|complete", _r.get("CaseStatus") or "", re.I) or _COM.search(_r.get("Description") or ""): continue
        _l = _r.get("_block_lot") or _r.get("lot_id") or _r.get("block_lot") or ""
        CODATE[_l] = max(CODATE.get(_l, ""), (_r.get("FinalDate") or _r.get("ApplyDate") or _n[3:7])[:10])
VDATE, VKIND = collections.defaultdict(str), collections.defaultdict(set)      # newest vacancy case and the kinds of case, per lot
for _r in csv.DictReader(open("city_code_cases.csv", encoding="utf-8")):
    if (_r["status"] or "") in ("Closed - Unfounded", "Void"): continue
    if _r["kind"] == "vacant property" or (_r["status"] or "").upper() == "NOV - VACANT":
        _y = re.search(r"-(20\d\d)$", _r["case_number"] or "")
        VDATE[_r["lot_id"]] = max(VDATE[_r["lot_id"]], (_r["opened"] or (_y.group(1) if _y else ""))[:10])
        VKIND[_r["lot_id"]].add(_r["kind"])
OUTUSE = re.compile(r"GOLF|HIGHWAY|JUG HANDLE|RAIL ?ROAD")                       # land in use, not vacant
CASEW = {"city vacant-property case", "city vacant building list", "city vacant lot list"}
REMOVED = []
UNFIN = {r["lot_id"] for r in csv.DictReader(open("proposed_building_overrides.csv", encoding="utf-8"))}
BUILT = set()
for _f in ("owner_overrides.csv", "year_built_overrides.csv"):
    if os.path.exists(_f):
        for _r in csv.DictReader(open(_f, encoding="utf-8")):
            if re.search(r"\bCO (?:[A-Z][a-z]{2} \d|-\d)|certificate of occupancy (?:passed|issued)|First occupancy|[Ff]irst temporary certificate", " ".join(str(v) for v in _r.values())): BUILT.add(_r["lot_id"])
# Same for a building finished in 2024 or later per the lot table, with nothing still planned: the city's vacant lot list is from February 2024
BUILT |= {k for k, m in M.items() if num(m.get("homes_existing")) > 0 and num(m.get("homes_pipeline")) == 0 and num(m.get("year_built_filled")) >= 2024}
lots = []
for lid, r in L.items():
    m = M.get(lid, {}); cls = m.get("class", ""); desc = (r.get("building") or m.get("building_desc") or "").upper()
    # Same tests as the Monticello list (build_monticello_list.py), applied citywide
    homes = num(m.get("homes_existing") or r["units"])
    own = (r.get("owner_raw") or r["owner"] or "").upper()
    why = []
    if "VACANT" in desc or (cls == "1" and (not desc.strip() or desc.startswith(("PROP", "PR.")))): why.append("vacant land")
    # tax-deal (PILOT) buildings can sit on a class 1 land line: a described building with homes in it is not vacant land (Dec 23)
    elif cls == "1" and not (homes > 0 and re.match(r"\d+(\.\d)?S", desc) and num(m.get("improvement_assessed")) > 100000):
        why.append("vacant land (tax class 1)")
    if PARKING.search(desc): why.append("parking / paved lot")
    if "existing per state registry" in (r.get("units_source") or ""): pass
    # a lot with an approval but no homes counts as unbuilt only if no real building stands on it (185 Hudson
    # St, a 34-story office tower with a planning case attached, is not vacant)
    elif desc.startswith(("PROP", "PR.")) or (homes == 0 and (m.get("approvals") or num(m.get("homes_pipeline")) > 0)
                                              and (cls == "1" or num(m.get("improvement_assessed")) < 0.25 * max(num(m.get("net_assessed")), 1))):
        why.append("approved / proposed, not built")
    if lid in PLANX and "approved / proposed, not built" not in why: why.append("approved / proposed, not built")
    if (CASES.get(lid) or {}).get("show") == "yes" and "approved / proposed, not built" not in why: why.append("approved / proposed, not built")
    # a case older than the building now standing (3045 Kennedy: 2024 case, 6 new homes in 2026) is not about it
    if VCASE.get(lid) and not (num(m.get("homes_existing")) > 0 and max(num(m.get("year_built")), num(r.get("year_built"))) > VCASE[lid]): why.append("city vacant-property case")
    # State registry (NJ DCA Bureau of Housing Inspection) status: vacant, vacant boarded & sealed, under renovation (Dec 2)
    if r.get("bhi_status") in ("Vacant", "Vacant Boarded & Sealed", "Under Renovation"):
        why.append("state registry: " + r["bhi_status"].lower())
    why += sorted(lists.get(lid, ()))
    bval, tval = num(m.get("improvement_assessed")), num(m.get("net_assessed"))
    private = r["owner_type"] not in ("government/utility", "institution", "condo/association")
    if private and not why and desc and (bval < 20000 or (tval and bval < 0.05 * tval)): why.append("little or no building value")
    if r["owner_type"] == "government/utility" and PUBLICX.search(own) and re.search(r"\d+U", desc) and num(m.get("homes")) == 0 and not why \
            and not (homes > 0 and ("HOUSING AUTHORITY" in own or r.get("bhi_status") == "Active")):    # occupied public housing is not empty (Dec 23)
        why.append("publicly owned, no homes in use")
    # A finished building with homes in it is not vacant (Dec 23): an active state registration, or 40+ homes with real building
    # value, outweighs a garage in the description, the class 1 tax-deal line and an old city vacant-lot listing. An approval
    # is dropped only where the building dates from 2010 on (the plan was built); older buildings can still have a new plan.
    _bv, _yr = num(m.get("improvement_assessed")), num(r.get("year_built"))
    if num(m.get("homes_existing")) > 0 and not {"city abandoned property list", "city vacant building list", "city vacant-property case"} & set(why) \
            and ((r.get("bhi_status") == "Active" and _bv >= 300000) or (num(m.get("homes_existing")) >= 40 and _bv >= 1000000)):
        why = [w for w in why if w not in ("vacant land", "vacant land (tax class 1)", "parking / paved lot", "city vacant lot list")
               and not (w == "approved / proposed, not built" and _yr >= 2010)]
    # Checks added Dec 31 (Liberty Harbor review)
    _ex, _st, _w0, _rule = num(m.get("homes_existing")), str(r.get("bhi_status") or ""), list(why), ""
    if _ex == 0 and "existing per" in (r.get("units_source") or ""): _ex = num(r["units"])
    # homes planned: the pipeline count, or the number in the approval text when the homes are counted on another lot of the project
    _plan = max([num(m.get("homes_pipeline"))] + [int(x) for x in re.findall(r"\b(\d+) ?(?:homes|u\b)", m.get("approvals") or "")])
    _bad = lambda w: w in CASEW or w.startswith("state registry")
    _co = CODATE.get(lid, "")
    if why and _co and _ex + num(r["units"]) > 0 and _co[:4] >= "2023" and _co >= VDATE[lid][:len(_co)] and not (  # certificate newer than the case
            "city abandoned property list" in why and _co[:4] < "2026"):
        why = [w for w in why if not _bad(w) and w != "city abandoned property list" and not (w in ("vacant land", "vacant land (tax class 1)") and _plan <= max(_ex, num(r["units"])))
               and not (w == "approved / proposed, not built" and _plan <= max(_ex, num(r["units"])))]
        _rule = "certificate of occupancy newer than the vacancy evidence"
    elif why and _ex >= 5 and num(r.get("year_built") or m.get("year_built_filled")) >= 2020 and lid not in UNFIN and "under construction" not in (m.get("approvals") or "") \
            and not any(w.startswith("state registry") or w == "city abandoned property list" for w in why) \
            and VDATE[lid][:4] <= str(int(num(r.get("year_built") or m.get("year_built_filled")))):           # new building, older evidence
        why = []; _rule = "new building with homes, evidence older than the building"
    elif why and set(why) <= {"city vacant-property case"} and VKIND[lid] == {"housing complaint"} and (
            (_ex >= 6 and _st == "Active") or (_ex >= 10 and "COMMON AREA" in desc) or re.search(r"\d{3}U", desc)):
        why = []; _rule = "one city notice at an occupied apartment building"
    if why and _rule == "" and OUTUSE.search(desc) and not _w0.count("approved / proposed, not built"): why = []; _rule = "land in use: " + desc.strip()
    if "parking / paved lot" in why and re.match(r"\d+(\.\d)?S", desc) and num(m.get("improvement_assessed")) >= 1000000:
        why.remove("parking / paved lot"); _rule = "building with a garage"
    if desc.startswith("PROP") and num(m.get("improvement_assessed")) >= 5000000 and num(m.get("homes_pipeline")) == 0 and _ex == 0:
        why = []; _rule = "finished building the tax list still calls proposed"
    if _w0 and not why: REMOVED.append((lid, r["address"], _rule, "; ".join(_w0))); continue
    on_list = bool(lists.get(lid)) or any(w.startswith("state registry") for w in why)
    _case = (CASES.get(lid) or {}).get("show") == "yes"    # a checked plan for new homes always shows
    if not why or (EXCLUDE.search(desc) and not on_list and not _case): continue
    if r["owner_type"] == "condo/association" and not on_list: continue          # a condo's common area is not a vacant lot
    # built since the tax list (a certificate of occupancy); a city vacant-lot listing or an older vacant-property case
    # does not outweigh the certificate, the abandoned and vacant building lists and a state registry status do
    if lid in BUILT and num(r["units"]) > 0 and not ({"city abandoned property list", "city vacant building list"} & set(why)
                                                     or any(w.startswith("state registry") for w in why)): continue
    # one type per lot, checked in this order
    W = set(why)
    c = ("aband" if "city abandoned property list" in W else
         "vbldg" if "city vacant building list" in W or "city vacant-property case" in W or any(w.startswith("state registry") for w in W) else
         "park" if "parking / paved lot" in W else
         "unbuilt" if "approved / proposed, not built" in W and not {"vacant land", "vacant land (tax class 1)", "city vacant lot list"} & W else
         "land" if {"vacant land", "vacant land (tax class 1)", "city vacant lot list"} & W else
         "lowval" if "little or no building value" in W else "pubempty")
    # The partner project's list of projects (Dec 31): a finished building comes off the map; one going up is its own type,
    # whatever the tax list or an old city notice still says about the lot.
    if lid in DONE and lid not in GOING_UP and "city abandoned property list" not in W and "city vacant building list" not in W:
        REMOVED.append((lid, r["address"], "finished, per the project list: " + DONE[lid][:140], "; ".join(_w0))); continue
    if lid not in DONE and re.search(r"\bunder construction\b", m.get("approvals") or "", re.I): GOING_UP.setdefault(lid, m["approvals"])     # lots numbered differently on the project list
    if lid in GOING_UP and lid in UNBUILD:       # a private street the project list names: not a lot anyone builds on
        REMOVED.append((lid, r["address"], "private street or strip inside a project under construction", "; ".join(_w0))); continue
    if lid in GOING_UP and "city abandoned property list" not in W:       # not the private streets a project list names
        c = "uc"; why = ["under construction"] + [w for w in why if w == "city vacant building list"]
    pk = parkland(lid, r, desc)
    if pk:
        PARKLAND[lid] = pk; DROPPED["pier, water or permanent park"] += 1; continue
    # a road, strip or sliver stays unbuildable when the city opens a case on it; a building on the vacant building list still shows
    if c in ("vbldg", "aband") and lid in UNBUILD and not _case and num(m.get("improvement_assessed")) < 50000 and _ex == 0 and "city vacant building list" not in W and "city abandoned property list" not in W:
        REMOVED.append((lid, r["address"], "unbuildable: " + UNBUILD[lid], "; ".join(_w0))); continue
    if c in ("land", "lowval", "unbuilt") and lid in UNBUILD and not _case:                   #: vacant land the buildout model treats as unbuildable is left out
        DROPPED[UNBUILD[lid]] += 1; continue
    rings = geo.get(lid)
    lat, lng = num(r.get("lat") or 0), num(r.get("lng") or 0)
    if rings:
        xs = [p for ring in rings for p in ring]
        lng, lat = sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs)
    if not lat: continue
    g = r["portfolio_id"] or ("name:" + r["parent"] if (r.get("parent") or "").startswith("NJ TRANSIT / ") else "")   # one state transport group
    ab = ("appr" if re.search(r"approv", m.get("approvals") or "", re.I) else "pend" if (m.get("approvals") or "").strip() else "none")
    lots.append(dict(k=lid, c=c, ab=ab, a=r["address"], w=r["ward"], h=r["neighborhood"], o=r["owner"] or f"Owner not listed {r['lot_id']}", t=kind(r), g=g,
                     why="; ".join(dict.fromkeys(why)), sq=int(num(m.get("lot_area_sqft"))), z=m.get("zone", ""),
                     pl=m.get("redevelopment_plan", ""), ap=(m.get("approvals") or "")[:140], pp=int(num(m.get("homes_pipeline"))),
                     d=r.get("last_deed_date", ""), u=int(num(r["units"])), ma=(r.get("mailing_raw") or "")[:80],
                     lat=round(lat, 6), lng=round(lng, 6), r=rings or []))

# Land assemblages: find_assemblages.py, fed the lots above. Each lot in one gets 'as' (assemblage id) and
# 'gp' (1 = a gap: someone else's lot between the assembler's lots). Assemblage lots that are not on this map (built lots
# of the assembler, and gaps) are added as type 'asm', shown only with the Assemblages filter on.
import runpy
_PKALL = {lid for lid, r in L.items() if parkland(lid, r, (r.get("building") or M.get(lid, {}).get("building_desc") or ""))}
# Finished high-rises are never part of an assemblage: 7 or more stories; 100+ homes where the tax list gives no height; or 300+
# homes at any height (some towers are coded by their base). Lots on this map count only with real building value and no PROP. code.
def highrise(lid):
    m, r = M.get(lid, {}), L[lid]
    d = (m.get("building_desc") or r.get("building") or "").strip()
    st = max([float(x) for x in re.findall(r"(?<![\d.])(\d{1,2}(?:\.\d)?)S(?![A-Z])", d)] + [num(m.get("stories"))] + [0])
    hm = num(m.get("homes_existing") or r["units"])
    if lid in _VM: return st >= 7 and not d.startswith("PR") and num(m.get("improvement_assessed")) >= 10000000
    if "proposed" in (r.get("units_source") or "") and "exist" not in r["units_source"]: return False
    return st >= 7 or (st == 0 and hm >= 100) or hm >= 300
_VM = {x["k"] for x in lots}
_HIGH = {lid for lid in L if highrise(lid)}
print("high-rises kept out of assemblages:", len(_HIGH))
A = runpy.run_path("find_assemblages.py", init_globals={"G_IN": G, "VMAP_IN": {x["k"]: x["c"] for x in lots}, "EXCL_IN": _PKALL | _HIGH})
ASUM = {s["assemblage"]: s for s in A["summ"]}
inmap = {x["k"]: x for x in lots}
for r in A["rows"]:
    lid = r["lot_id"]; x = inmap.get(lid)
    if x is None:
        rr = L[lid]; m = M.get(lid, {}); rings = geo.get(lid) or []
        if not rings: continue
        xs = [p for ring in rings for p in ring]
        x = dict(k=lid, c="asm", ab=("appr" if re.search(r"approv", m.get("approvals") or "", re.I) else "pend" if (m.get("approvals") or "").strip() else "none"),
                 a=rr["address"], w=rr["ward"], h=rr["neighborhood"], o=rr["owner"] or f"Owner not listed {rr['lot_id']}", t=kind(rr), g=rr["portfolio_id"] or ("name:" + rr["parent"] if (rr.get("parent") or "").startswith("NJ TRANSIT / ") else ""),
                 why=("gap: held by someone else, between the assembler's lots" if r["role"] == "gap" else "built lot held by the assembler"),
                 sq=int(num(m.get("lot_area_sqft"))), z=m.get("zone", ""), pl=m.get("redevelopment_plan", ""), ap=(m.get("approvals") or "")[:140],
                 pp=int(num(m.get("homes_pipeline"))), d=rr.get("last_deed_date", ""), u=int(num(rr["units"])), ma=(rr.get("mailing_raw") or "")[:80],
                 lat=round(sum(p[1] for p in xs) / len(xs), 6), lng=round(sum(p[0] for p in xs) / len(xs), 6), r=rings)
        lots.append(x); inmap[lid] = x
    x["as"] = r["assemblage"]
    if r["role"] == "gap": x["gp"] = 1
# A colour for every assemblage: 12 palette colours, reused, but never shared by two assemblages whose lots
# come within ACOL_M metres of each other (greedy colouring, most crowded first; ties go to the least-used colour, then
# a fixed shuffle so the map does not read as a gradient).
import math, random
ACOL_M = 400
apts = collections.defaultdict(list)
for x in lots:
    if x.get("as"): apts[x["as"]].append((x["lng"], x["lat"]))
def _near(a, b):
    kx = 111320 * math.cos(math.radians(40.72))
    (ax0, ax1, ay0, ay1), (bx0, bx1, by0, by1) = a, b
    dx = max(0, max(ax0, bx0) - min(ax1, bx1)) * kx; dy = max(0, max(ay0, by0) - min(ay1, by1)) * 110540
    return math.hypot(dx, dy) < ACOL_M
abox = {k: (min(p[0] for p in v), max(p[0] for p in v), min(p[1] for p in v), max(p[1] for p in v)) for k, v in apts.items()}
ak = sorted(abox)
anb = {k: [j for j in ak if j != k and _near(abox[k], abox[j])] for k in ak}
rnd = random.Random(7); order = list(range(12)); rnd.shuffle(order)
acol, used = {}, collections.Counter()
for k in sorted(ak, key=lambda k: (-len(anb[k]), k)):
    taken = {acol[j] for j in anb[k] if j in acol}
    free = [c for c in order if c not in taken] or order
    c = min(free, key=lambda c: (used[c], order.index(c))); acol[k] = c; used[c] += 1
print("assemblage colours: clashes within", ACOL_M, "m:", sum(1 for k in ak for j in anb[k] if acol[k] == acol[j]) // 2)
asm = [dict(id=s["assemblage"], n=s["assembler"], g=s["assembler_key"], b=s["blocks"], ol=int(s["owned_lots"]), gl=int(s["gap_lots"]),
            vl=int(s["vacant_map_lots"]), ac=float(s["acres"]), hm=int(s["homes_now"]), d=s["last_deed"], ci=acol.get(s["assemblage"], 0)) for s in A["summ"]]

# Owner groups: landlord group where there is one, else the owner name on its own
by = collections.defaultdict(list)
for x in lots:
    by[x["g"] or "name:" + x["o"]].append(x)
for gid in list(by):                                # an owner's counts are its map lots; 'asm' lots count only for owners with none
    main = [x for x in by[gid] if x["c"] != "asm"]
    if main: by[gid] = main
groups = []
for gid, xs in by.items():
    p = P.get(gid, {}) if not gid.startswith("name:") else {}
    allg = [r for r in L.values() if gid and r["portfolio_id"] == gid] if p else []
    kinds = collections.Counter(x["t"] for x in xs)
    dt = DT.get(gid, {})
    groups.append(dict(id=gid, n=p.get("portfolio_name") or (gid[5:] if gid.startswith("name:") else xs[0]["o"]), c=p.get("confidence", ""), t=kinds.most_common(1)[0][0],
                       vl=len(xs), sq=sum(x["sq"] for x in xs), gl=len(allg) or len(xs), gu=int(num(p.get("units"))) if p else sum(x["u"] for x in xs),
                       on=len({x["o"] for x in xs}), names=p.get("top_owner_names") or "; ".join(sorted({x["o"] for x in xs}))[:400],
                       nn=int(num(p.get("owner_names"))) if p else len({x["o"] for x in xs}),
                       ev=(p.get("evidence") or "")[:400], ma=(p.get("top_mailing_addresses") or xs[0]["ma"])[:300], co=(p.get("care_of") or "")[:160],
                       nt=(p.get("notes") or "")[:300], ls=sum(1 for x in xs if "city" in x["why"]), ap=sum(1 for x in xs if x["ap"] or x["pp"]),
                       pp=sum(x["pp"] for x in xs), pl=sum(1 for x in xs if x["pl"]),
                       hood=collections.Counter(x["h"] for x in xs).most_common(1)[0][0],
                       dts=(5 - int(dt["tier"][:1])) if dt else 0, dt=dt.get("tier", "")[2:] if dt else "",
                       dd=(f"{dt.get('tax_liens_since_2022','0')} tax liens since 2022; {dt.get('foreclosure_suits_lender','0')} lender and "
                           f"{dt.get('foreclosure_suits_tax_lien','0')} tax-lien foreclosure suits") if dt else "",
                       last=max((x["d"] for x in xs if x["d"]), default=""),
                       ids=[x["k"] for x in xs]))
groups.sort(key=lambda g: (-g["vl"], -g["sq"]))

# Income-restricted homes promised in planned projects: planned_restricted_homes.csv, read from county documents
PR = {r["lot_id"]: r["text"] for r in csv.DictReader(open("planned_restricted_homes.csv", encoding="utf-8"))}
for x in lots:
    if x["k"] in PR: x["pr"] = PR[x["k"]]
print("planned restricted homes: shown on", sum("pr" in x for x in lots), "lots; not on this map:", sorted(set(PR) - {x["k"] for x in lots}))
# Base layers from the built housing map
h = open("jc_housing_map.html", encoding="utf-8").read()
D, _ = json.JSONDecoder().raw_decode(h[h.index('{"wards"'):])
base = dict(wards=D["wards"], nbh=D["nbh"], plans=D["plans"], streets=D["streets"])

out = "out/vacant_map"; os.makedirs(out, exist_ok=True)
json.dump(base, open(f"{out}/base.json", "w"), separators=(",", ":"))
for _x in lots:    # the researched company behind an owner with a single lot (Dec 23)
    _r = L.get(_x["k"]) or {}
    if _r.get("parent") and str(_r.get("portfolio_lots") or "1") in ("", "1") and not _r["parent"].startswith("NJ TRANSIT / "): _x["o"] += f" ({_r['parent']})"
# Internal copies with the real owner names, for the internal lists (make_lot_lists.py, make_county_gap_list.py ...). Never publish.
os.makedirs("out/vacant_map_internal", exist_ok=True)
for _n, _o in (("lots", lots), ("groups", groups), ("asm", asm)): json.dump(_o, open(f"out/vacant_map_internal/{_n}.json", "w"), separators=(",", ":"))
# Public privacy rule, same as the housing map: individual owners are "Individual owner", with no name, mailing address or
# care-of. Grouping, assemblages and colours above still use the real names; the public files get a neutral owner id.
import public_text as PT
from public_sources import public as _src
_LABEL = {r["anchor_lot"]: r["label"] for r in csv.DictReader(open("group_labels.csv", encoding="utf-8-sig"))}
_named = {L[k]["portfolio_id"] for k in _LABEL if k in L}
IND_NAMES = {(r[c] or "").strip() for r in L.values() if r["owner_type"] == "individual" for c in ("owner", "owner_raw")}
# A lot since sold to a person keeps the old owner in owner_raw: a company, agency or church there is not a person
_ORG = {(r["owner"] or "").strip() for r in L.values() if r["owner_type"] not in ("individual", "unknown")}
IND_NAMES -= _ORG
# A group is shown under a company it owns through when its top name is a person's (same rule as the tenant map)
_GCO = collections.defaultdict(collections.Counter)
for _r in L.values():
    if _r["portfolio_id"] and _r["owner_type"] not in ("individual", "unknown"): _GCO[_r["portfolio_id"]][(_r["owner"] or "").strip()] += 1
def _pub_name(raw, n):
    co = [c for c, _ in sorted(_GCO.get(raw, {}).items(), key=lambda t: (-t[1], t[0])) if c and c not in IND_NAMES]
    if co: return f"{co[0]} (and related owners)"
    if n.startswith("Owner not listed"): return "Owner not listed"
    return "Individual co-owners" if " & " in n or ("," in n) else "Individual owner"
IND_MAIL = {(r.get("mailing_raw") or "").strip() for r in L.values() if r["owner_type"] == "individual"}
IND_MAIL |= {m[:80] for m in IND_MAIL}
_ids, _gt = {}, {g["id"]: g for g in groups}
def _gid(i):
    g = _gt.get(i)
    if i.startswith("name:") and (g is None or g["t"] == "ind" or not PT.COMPANY.search(i[5:])) and (g is None or g["t"] not in ("gov", "inst", "condo")):
        return _ids.setdefault(i, f"own{len(_ids) + 1:04d}")
    return i
for x in lots:
    gid = x["g"] or "name:" + x["o"]
    x["gid"] = _gid(gid)
    if x["t"] == "ind":
        x["o"], x["ma"] = _pub_name("", x["o"]), ""
    elif x["ma"].strip() in IND_MAIL: x["ma"] = ""
for g in groups:
    raw = g["id"]; g["id"] = _gid(raw)
    person = g["t"] == "ind" and raw not in _named
    if person or g["id"].startswith("own") or (g["n"].strip() in IND_NAMES and raw not in _named): g["n"] = _pub_name(raw, g["n"])
    g["names"] = PT.companies(g["names"], IND_NAMES) if g["t"] in ("co", "ind") else PT._split(g["names"], lambda t: t not in IND_NAMES, lambda n: "individual" + "s" * (n > 1))
    g["ma"] = "" if person else PT.mail(g["ma"], IND_MAIL)
    g["co"] = PT.care(g["co"]) if g["t"] in ("co", "ind") else g["co"]
    g["nt"] = PT.group_note(g["n"], P.get(raw, {}).get("notes")); g["ev"] = PT.clean(g["ev"])
_gn = {g["id"]: g["n"] for g in groups}
for a in asm:
    k = _gid(a["g"]) if a["g"] in _gt else _gid("name:" + a["g"]) if "name:" + a["g"] in _gt else a["g"]
    if k in _gn: a["n"] = _gn[k]
    elif not PT.COMPANY.search(a["n"]) or a["n"].strip() in IND_NAMES: a["n"], k = _pub_name("", a["n"]), _gid("name:" + a["n"])
    a["g"] = k
for x in lots:
    if x["g"] and x["g"] != x["gid"]: x["g"] = x["gid"]
lots = [PT.walk(x) for x in lots]; groups = [PT.walk(g) for g in groups]; asm = PT.walk(asm)
_shown = {t.strip() for g in groups for t in g["names"].split(";") + [g["n"]]} | {x["o"].strip() for x in lots} | {a["n"].strip() for a in asm}
_leak = {t for t in _shown if t in IND_NAMES and not PT.COMPANY.search(t)}
assert not _leak, f"individual owners named on the public vacant map: {sorted(_leak)[:5]}"
assert not [x for x in lots if x["t"] == "ind" and (x["o"] not in ("Individual owner", "Individual co-owners", "Owner not listed") or x["ma"])]
with open(f"{out}/lots.json", "w") as f:
    f.write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":")) for x in lots) + "\n]")
with open(f"{out}/groups.json", "w") as f:
    f.write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":")) for x in groups) + "\n]")
json.dump(asm, open(f"{out}/asm.json", "w"), separators=(",", ":"))
t = open("vacant_template.html", encoding="utf-8").read()
asof = max((x["d"] for x in lots if x["d"]), default="")
open(f"{out}/index.html", "w", encoding="utf-8").write(t.replace("__NLOTS__", f"{sum(1 for x in lots if x['c'] != 'asm'):,}"))
print("assemblages", len(asm), "| lots added for them (built or gap)", sum(1 for x in lots if x["c"] == "asm"))
k = collections.Counter(x["t"] for x in lots)
with open("out/vacant_map_removed.csv", "w", newline="", encoding="utf-8") as _h:      # internal check list, not published
    _w = csv.writer(_h); _w.writerow(["lot_id", "address", "rule", "was_shown_because"]); _w.writerows(sorted(REMOVED, key=lambda x: x[2]))
print("not vacant, left out:", dict(collections.Counter(x[2].split(":")[0] for x in REMOVED)))
print("unbuildable vacant land left out:", sum(DROPPED.values()), dict(DROPPED))
print(f"vacant lots {len(lots)} ({sum(1 for x in lots if x['r'])} with outlines) {dict(k)} | owners {len(groups)} | "
      f"groups with 2+ lots {sum(1 for g in groups if g['vl'] >= 2)} | sizes KB:",
      {f: os.path.getsize(f'{out}/{f}') // 1024 for f in ('base.json', 'lots.json', 'groups.json')})
