"""
Build Jersey City landlord portfolios from owner names and 2026 tax-bill mailing addresses.

Inputs: lots.geojson                     (jct.rbw.sh 2026 lots: owner, address, units, ward)
         jc_mailing_addresses.csv         (from build_address_lookup.py: standardized mailing keys per tax record)
         jc_housing_reports_with_lots.csv (SeeClickFix reports with lot_id_best)
Outputs: jc_portfolios.csv                one row per portfolio (2+ lots), with evidence, confidence and complaints
         jc_lot_portfolios.csv            one row per lot: owner, mailing address, portfolio_id, how it was linked
         jc_mailing_address_flags.csv     every shared mailing address, and whether it was used as a link (and why not)

Usage:   python build_portfolios.py lots.geojson jc_mailing_addresses.csv jc_housing_reports_with_lots.csv

Linking rules (each link keeps its evidence):
  1. Same owner name: company owners with the same normalized name are one owner.
     Individuals are only joined by name when they also share a mailing address (common names collide).
  2. Shared mailing address: owners whose tax bills go to the same standardized address (suite/apt kept)
     are linked, UNLESS the address looks like a manager, lender or tax service (see flag_mailing).
     At a large operator's address (500+ homes, or a 7+ story / 100+ home building billed there) where one operator's
     names hold at least half the lots, an owner that doesn't fit (no shared distinctive name word, lots over 1 km from
     the operator's own) is not linked by the address alone; it needs a second piece of evidence. Listed in
     address_link_outliers.csv.
  Government, utility/railroad, institution and condo-association owners are never linked.
"""
from partner_join import load_neighborhoods, hood_name
PILOT_FIX = {r["lot_id"] for r in __import__("csv").DictReader(open("pilot_overrides.csv", encoding="utf-8"))} \
    if __import__("os").path.exists("pilot_overrides.csv") else set()
HOODS = load_neighborhoods()
from jc_address import display_fix
import glob
import csv, json, os, re, sys, collections, difflib
from partner_join import load_register, load_sales, plan_area_of, load_multi_lot_deeds
from jc_address import parse_street

LOTS, MAIL = sys.argv[1], sys.argv[2]
REPORTS = sys.argv[3] if len(sys.argv) > 3 else "-"     # "-" = no complaint data: complaint columns are left out
OVERRIDES = sys.argv[4] if len(sys.argv) > 4 else "owner_overrides.csv"   # optional; researched facts with sources
PARTNER = os.environ.get("PARTNER_DIR", "partner_inputs")                 # optional; the partner project register, sales, plan layer

# ---------------------------------------------------------------- owner names
# Public, utility and rail owners (prefix patterns, since tax-list names are often cut off: "REDEVELOPMENT AGEN")
GOV = re.compile(r"\b(CITY OF|J ?C ?H ?A\b|J ?C REDEV|JERSEY CITY REDEV|REDEVEL|HOUSING AUTH|BOARD OF ED|BD OF ED|EDUCATION|"
                 r"SCHOOL DIST|SCH DIST|SCHOOL DISTR|PUBLIC SCHOOLS|STATE[- ]OPERATED|STATE OF|COMMONWEALTH|"
                 r"N ?J ?DEP|NJ DEPARTMENT|DEPT OF|DEPARTMENT OF|COUNTY OF|HUDSON COUNTY|TRANSIT|PORT AUTH|"
                 r"UNITED STATES|U ?S ?A\b|USA\b|TURNPIKE|EDUCATIONAL FACILITIES|CONSOLIDATED R|CONSOLDIATED|CONRAIL|"
                 r"PUBLIC SERVICE|PSE ?& ?G|PATH\b|NORFOLK SOUTHERN|CSX|AMTRAK|RAILROAD|RAILWAY|VERIZON|"
                 r"MUNICIPAL|IMPROVEMENT AUTH|AUTHORITY|UTILITIES AUTH|MUNICIPAL UTIL)")
CONDO = re.compile(r"\b(CONDO\w*|HOMEOWNERS?|HOME OWNERS|HOA|CO-?OP|COOPERATIVE|OWNERS ASS\w*|"
                   r"TENANTS ASS\w*|ASSOCIATION)\b")
INST = re.compile(r"\b(CHURCH|CONGREGATION|MINISTR\w*|TEMPLE|MOSQUE|SYNAGOGUE|MASJID|DIOCESE|ARCHDIOCESE|PARISH|"
                  r"FOUNDATION|UNIVERSITY|UNIV|COLLEGE|SCHOOL|HOSPITAL|MEDICAL CENTER|YMCA|SALVATION ARMY|CEMETERY)\b")
COMPANY = re.compile(r"\b(LLC|INC|CORP|CO|LP|LLP|LTD|UR|TRUST|PARTNERS\w*|HOLDINGS?|REALTY|PROPERT\w+|DEVELOPMENT|DEV|"
                     r"MANAGEMENT|MGMT|GROUP|ENTERPRISES?|VENTURES?|INVESTMENTS?|INVESTORS?|FUND|ESTATES?|EQUITIES|"
                     r"CAPITAL|APARTMENTS?|ASSOCIATES|ASSOC|COMPANY|BUILDERS?|HOMES|RESIDENTIAL|OWNER|NOMINEE|"
                     r"CENTRE|CENTER|BANK|REIT|INDUSTRIAL|SAVINGS|RLTY|ASSO|ASSOCS|ASSN)\b|^MID CITY\b")


def split_owner(raw):
    """'693 HENDERSON ST., LLC % KOBRICKS' -> ('693 HENDERSON ST., LLC', 'KOBRICKS')"""
    parts = re.split(r"\s*(?:%|\bC\s*/\s*O\b|\bATTN:?)\s*", raw or "", maxsplit=1)
    return parts[0].strip(), (parts[1].strip() if len(parts) > 1 else "")


def norm_owner(name):
    s = (name or "").upper()
    s = re.sub(r"[.,;:'\"()]", " ", s)
    s = re.sub(r"\bL\s*L\s*C\b|\bLIMITED LIABILITY (COMPANY|CO)\b", "LLC", s)
    s = re.sub(r"\bL\s*L\s*P\b", "LLP", s)
    s = re.sub(r"\bL\s*P\b", "LP", s)
    s = re.sub(r"\bINCORPORATED\b", "INC", s)
    s = re.sub(r"\bCORPORATION\b", "CORP", s)
    s = re.sub(r"\bCOMPANY\b", "CO", s)
    s = re.sub(r"\bURBAN RENEWAL\b|\bU\s*R\b", "UR", s)
    s = re.sub(r"\bLIMITED\b", "LTD", s)
    s = re.sub(r"\bAND\b", "&", s)
    s = re.sub(r"^THE\s+", "", s)
    s = re.sub(r"\s+(ET\s*AL|ETALS?)$", "", s)
    s = re.sub(r"\s*&\s*", " & ", s)
    s = re.sub(r"\s*-\s*", "-", s)                # "EQR - LINCOLN" = "EQR-LINCOLN"
    return " ".join(s.split())


PRIVATE = re.compile(r"\b(LLC|LLP|LP|INC|UR|REALTY|HOLDINGS?|PROPERT\w+|EQUITIES|PARTNERS\w*|ASSOCIATES)\b")
CLEARLY_PUBLIC = re.compile(r"(AGEN|AUTH|CITY OF|STATE|COUNTY|BOARD OF|BD OF|DISTRICT|DISTR|SCHOOLS|CONSOLIDATED R|"
                            r"CONSOLDIATED|CONRAIL|PUBLIC SERVICE|PSE|TRANSIT|UNITED STATES|DEPT|DEPARTMENT|TURNPIKE)")


# Owner names the patterns below read as a person (cut-off or misspelled company, church and agency names), checked by hand Dec 31.
OWNER_TYPES = {r["owner"]: r["owner_type"] for r in csv.DictReader(open("owner_types.csv", encoding="utf-8"))}


def owner_type(norm):
    if not norm:
        return "unknown"
    if norm in OWNER_TYPES:
        return OWNER_TYPES[norm]
    if GOV.search(norm) and not (PRIVATE.search(norm) and not CLEARLY_PUBLIC.search(norm)):
        return "government/utility"
    if CONDO.search(norm):
        return "condo/association"
    if INST.search(norm):
        return "institution"
    if COMPANY.search(norm) or re.match(r"^\d", norm):
        return "company"
    return "individual"


LINKABLE = {"company", "individual"}
def linkable(L):                                    # names in owner_types.csv keep the groups they were already in
    return L["owner_type"] in LINKABLE or L["owner"] in OWNER_TYPES

# ---------------------------------------------------------------- lots
lots = {}
for f in json.load(open(LOTS))["features"]:
    p = f["properties"]
    lid = f'{p["block"]}-{p["lot"]}'
    raw = (p.get("owner") or "").strip()
    name, care = split_owner(raw)
    n = norm_owner(name)
    lots[lid] = dict(lot_id=lid, address=display_fix(p.get("addr") or ""), ward=p.get("ward") or "", neighborhood=HOODS.get(lid) or hood_name(p.get("hood")),
                     owner_raw=raw, owner=n, care_of=norm_owner(care), owner_type=owner_type(n),
                     units=int(p["units"]) if p.get("units") is not None else 0, building=p.get("bldg_desc") or "")
    try:                                              # rough centroid (lon, lat), used only to spot far-off outliers
        _g = f["geometry"]; _ring = _g["coordinates"][0] if _g["type"] == "Polygon" else _g["coordinates"][0][0]
        lots[lid]["_xy"] = (sum(q[0] for q in _ring) / len(_ring), sum(q[1] for q in _ring) / len(_ring))
    except Exception:
        lots[lid]["_xy"] = None
    # "PR.42S-C-904U-P" / "PROP.42S-887U": a proposed (not yet built) building
    lots[lid]["proposed_building"] = bool(re.match(r"^\s*PR(OP)?\b|^\s*PR\.", lots[lid]["building"]))

# Researched owner facts (owner_overrides.csv): replace the owner, assign a known parent company, fix units.
# Every override carries its source; lots with the same parent are joined into one portfolio.
try:
    for o in csv.DictReader(open(OVERRIDES, encoding="utf-8")):
        L = lots.get(o["lot_id"])
        if not L:
            continue
        if o["owner_override"]:
            L["owner_before_override"] = L["owner"]
            L["owner"] = norm_owner(o["owner_override"])
            L["owner_type"] = owner_type(L["owner"])
        if o.get("owner_type_override"):
            L["owner_type"] = o["owner_type_override"]
        if o["units_override"]:
            L["units"] = int(o["units_override"]); L["units_from_override"] = True
        L["parent"] = o["parent"].strip().upper()
        L["override_source"] = o["source"]
        L["public_housing"] = (o.get("public_housing") or "").strip()
        L["tenure"] = (o.get("tenure") or "").strip()
except FileNotFoundError:
    pass
# Sold since the owner names were downloaded: the newest whole-lot county deed gives the owner (deed_owner_updates.csv,
# make_deed_updates.py; Dec 22 2026). The seller's parent, care-of, mailing address, registry and reviewed links no longer apply.
DEEDED = {}
if os.path.exists("deed_owner_updates.csv"):
    for r in csv.DictReader(open("deed_owner_updates.csv", encoding="utf-8")):
        L = lots.get(r["lot_id"])
        if not L:
            continue
        DEEDED[r["lot_id"]] = r
        L["owner_before_override"] = L["owner"]
        L["owner"] = norm_owner(r["buyer"]); L["owner_type"] = owner_type(L["owner"])
        L["care_of"] = ""; L["parent"] = ""
        L["override_source"] = f"Hudson County deed Bk/Pg {r['book_page']}, recorded {r['recorded']}"
    print(f"owners updated from county deeds: {len(DEEDED)}")
# Jersey City Housing Authority (public housing): one parent name for every spelling on the tax list
for L in lots.values():
    if L["lot_id"] in DEEDED:
        continue
    if not L.get("parent") and re.search(r"HOUSING AUTH|\bJ ?C ?H ?A\b", L.get("owner_raw") or L["owner"]) and re.search(r"JERSEY|\bJ ?\.? ?C\b|JC%|\bJ ?C ?H ?A\b", L.get("owner_raw") or L["owner"]):
        L["parent"] = "JERSEY CITY HOUSING AUTHORITY"
# NJ Transit and the NJ Department of Transportation shown as one owner group, every tax-list spelling.
# The tax-list name stays on each lot. Private companies with TRANSIT in the name are not matched.
STATE_TRANSPORT = "NJ TRANSIT / NJ DEPARTMENT OF TRANSPORTATION"
_ST = re.compile(r"\b(N ?J|NEW JERSEY) TRANSIT\b|\b(N ?J|NEW JERSEY)\b.*\b(DEP(T|ARTMENT)? (OF )?TRANS\w*|COMMISSIONER OF TRANS\w*|D ?O ?T)\b")
for L in lots.values():
    if L["lot_id"] not in DEEDED and _ST.search(" ".join(re.sub(r"[^A-Z0-9]+", " ", (L.get("owner_raw") or L["owner"]).upper()).split())):
        L["parent"] = STATE_TRANSPORT; L["owner_type"] = "government/utility"
for L in lots.values():
    L.setdefault("parent", ""); L.setdefault("override_source", "")

# mailing key per lot: the lot's own (no-qualifier) record, else the most common among its unit records
recs = collections.defaultdict(list)
for r in csv.DictReader(open(MAIL, encoding="utf-8")):
    recs[r["lot_id"]].append(r)
for lid, rs in recs.items():
    if lid not in lots:
        continue
    base = [r for r in rs if not r["qualifier"]]
    pick = base[0] if base else collections.Counter(
        (r["mailing_key_full"], r["raw_street"], r["raw_city"]) for r in rs).most_common(1)[0][0]
    if isinstance(pick, dict):
        key, rs_, rc = pick["mailing_key_full"], pick["raw_street"], pick["raw_city"]
    else:
        key, rs_, rc = pick
    lots[lid].update(mailing_key=key, mailing_raw=f"{rs_}, {rc}".strip(", "))
# Lots renumbered after the parcel map was drawn: the map lot has no tax-list lot, so no mailing address.
# Within the block, take the tax lots with no map shape that share the lot number before the decimal
# (the partner project's rule); if they all bill to one mailing address, use it.
no_shape = collections.defaultdict(list)
for lid in recs:
    if lid not in lots:
        b_, l_ = lid.split("-", 1)
        no_shape[(b_, l_.split(".")[0])].append(lid)
renumbered = 0
for lid, L in lots.items():
    if "mailing_key" in L:
        continue
    b_, l_ = lid.split("-", 1)
    cands = no_shape.get((b_, l_.split(".")[0]), [])
    keys = {r["mailing_key_full"] for c in cands for r in recs[c] if r["mailing_key_full"]}
    if len(keys) == 1:
        r = next(r for c in cands for r in recs[c] if r["mailing_key_full"])
        L.update(mailing_key=r["mailing_key_full"], mailing_raw=f'{r["raw_street"]}, {r["raw_city"]}'.strip(", "),
                 mailing_note="from renumbered tax lot(s) " + "; ".join(sorted(cands)))
        renumbered += 1
for L in lots.values():
    L.setdefault("mailing_key", ""); L.setdefault("mailing_raw", ""); L.setdefault("mailing_note", "")
# Reviewed: a stale billing address (e.g. the seller's office still on one lot of a multi-lot purchase) replaced by
# the owner's own for linking only; mailing_raw keeps what the tax list says (owner_overrides.csv: mailing_override).
if os.path.exists("owner_overrides.csv"):
    for _o in csv.DictReader(open("owner_overrides.csv", encoding="utf-8")):
        if (_o.get("mailing_override") or "").strip() and _o["lot_id"] in lots:
            _L = lots[_o["lot_id"]]
            _L["mailing_note"] = (_L["mailing_note"] + "; " if _L["mailing_note"] else "") + \
                f"linked by {_o['mailing_override'].strip()} instead of {_L['mailing_key']} (reviewed: {_o.get('note', '')[:80]})"
            _L["mailing_key"] = _o["mailing_override"].strip()
            if "Hudson County deed Bk" in _o.get("source", "") or "land deed" in _o.get("source", ""):
                _L["mailing_raw"] = ""                     # sold: never show the seller's address beside the buyer's name

# The buyer's address is not in the county index and the tax list still has the seller's, so a deeded lot gets a key of its own.
for _l in DEEDED:
    if lots[_l].get("mailing_key"):
        lots[_l]["mailing_note"] = "not linked by mailing address: sold since the owner names were downloaded, address on file is the seller's"
        lots[_l]["mailing_key"] = f"BUYER ADDRESS NOT KNOWN|{_l}|"
        lots[_l]["mailing_raw"] = ""                       # never show the seller's address beside the buyer's name
# Buyer addresses read from the deeds themselves (deed_buyer_addresses.csv, Dec 22)
if os.path.exists("deed_buyer_addresses.csv"):
    for _b in csv.DictReader(open("deed_buyer_addresses.csv", encoding="utf-8")):
        if _b["lot_id"] in DEEDED:
            lots[_b["lot_id"]]["mailing_key"] = _b["mailing_key"]; lots[_b["lot_id"]]["mailing_raw"] = _b["address"]
            lots[_b["lot_id"]]["mailing_note"] = "buyer address from the deed"

# the partner project: corrected homes, tax status, plan area; SR-1A latest deed
REG = load_register(os.path.join(PARTNER, "partner_buildings.csv"))
from partner_join import load_lot_homes
LOT_HOMES = load_lot_homes(os.path.join(PARTNER, "partner_lots.csv"))
# Lots the tax list still codes as proposed but the state registry shows as built (existing_building_overrides.csv)
EXISTING_OVR = {r["lot_id"]: r for r in csv.DictReader(open("existing_building_overrides.csv", encoding="utf-8"))} \
    if os.path.exists("existing_building_overrides.csv") else {}
PROPOSED_OVR = {r["lot_id"]: r for r in csv.DictReader(open("proposed_building_overrides.csv", encoding="utf-8"))} \
    if os.path.exists("proposed_building_overrides.csv") else {}
PARTNER_YEAR = {}
DECADE = {r["lot_id"]: r["decade"] for r in csv.DictReader(open("build_decades.csv", encoding="utf-8"))} \
    if os.path.exists("build_decades.csv") else {}
YEAR_OVR = {r["lot_id"]: r for r in csv.DictReader(open("year_built_overrides.csv", encoding="utf-8"))} \
    if os.path.exists("year_built_overrides.csv") else {}     # researched opening years with their evidence (Nov 25)
# Ward / neighborhood for lots the parcel map leaves blank: the partner project fills them from the lot's block (place_source, Nov 14)
if os.path.exists(os.path.join(PARTNER, "partner_lots.csv")):
    for _r in csv.DictReader(open(os.path.join(PARTNER, "partner_lots.csv"), encoding="utf-8")):
        _L = lots.get(_r["block_lot"])
        if _L is not None:
            if not _L["ward"] and _r.get("ward"):
                _L["ward"] = _r["ward"]
            if not _L["neighborhood"] and _r.get("neighborhood"):
                _L["neighborhood"] = hood_name(_r["neighborhood"]) or _r["neighborhood"]
        if _r.get("year_built_filled"):     # The partner project's corrected / filled build year, applied after the tax-list year
            PARTNER_YEAR[_r["block_lot"]] = (_r["year_built_filled"], _r.get("year_source", ""))
# Sub-lots with homes but no outline in the parcel map are not in our lot list (e.g. Battery View, 11606-1.01, 237
# homes): fold their homes into the mother lot (11606-1) when it has none of its own, and say so.
SUBLOT_FOLD = {}
for _sid, (_e, _p, _m) in list(LOT_HOMES.items()):
    if _sid in lots or "." not in _sid.split("-")[-1]:
        continue
    _mom = _sid.split("-")[0] + "-" + _sid.split("-")[-1].split(".")[0]
    if _mom in lots and (_e > 0 or _p > 0):
        me, mp, mm = LOT_HOMES.get(_mom, (0, 0, ""))
        if me == 0 and (_e > 0 or mp == 0):
            LOT_HOMES[_mom] = (me + _e, mp + _p, mm)
            SUBLOT_FOLD.setdefault(_mom, []).append(_sid)
CONDO = {r["lot_id"]: {k: int(v) for k, v in r.items() if k != "lot_id"}
         for r in csv.DictReader(open("jc_condo_units.csv"))} if os.path.exists("jc_condo_units.csv") else {}
SALES = load_sales(os.path.join(PARTNER, "partner_sales.json"))
PLAN = plan_area_of(os.path.join(PARTNER, "redev.geojson"), LOTS)
for lid, L in lots.items():
    g = REG.get(lid, {})
    if g and not L.get("units_from_override") and g["homes"] >= L["units"]:
        L["units"] = g["homes"]
    elif g and not L.get("units_from_override"):
        g = dict(g, homes_source="map data (larger than the MOD-IV count)")
    # Condo complexes (20+ condo-unit tax records): each record repeats the building's description with small
    # spelling differences, which the partner project counts as separate buildings (Society Hill 164 units -> 2,986). Use the
    # largest unit count in those descriptions instead.
    c = CONDO.get(lid)
    if c and c["unit_records"] >= 20 and not L.get("units_from_override"):
        # a typo can inflate the largest count (14 Locust St "1674U" for 164U): then use the record count
        cap = c["max_desc_units"] if 0 < c["max_desc_units"] <= c["unit_records"] * 1.2 else c["unit_records"]
        if L["units"] > cap * 1.2:
            L["units"] = cap
            g = dict(g, homes_source="condo unit records (largest count in their descriptions)")
    # The partner project's recounted lot table (Nov 4) replaces the register's homes: existing and pipeline homes kept apart,
    # and a building copied onto several lots already split across them (so those lots are summed, not de-duplicated).
    h = LOT_HOMES.get(lid)
    if h and not L.get("units_from_override"):
        e, p, mid = h
        if lid in PROPOSED_OVR:          # not yet lived in, or a corrected planned count (city permits)
            L["units"], L["proposed_building"], L["split"] = round(float(PROPOSED_OVR[lid]["homes"])), True, bool(mid)
            g = dict(g, homes_source="MOD-IV lot table (proposed / under construction; homes per city permit records)")
        elif e > 0:
            L["units"], L["proposed_building"], L["split"] = round(e), False, bool(mid)
            g = dict(g, homes_source="MOD-IV lot table (existing homes)")
        elif lid in EXISTING_OVR:          # built and lived in; the tax list's proposed code (or blank) is stale
            _hh = EXISTING_OVR[lid].get("homes") or ""
            L["units"], L["proposed_building"], L["split"] = round(float(_hh)) if _hh else round(p), False, bool(mid)
            g = dict(g, homes_source="MOD-IV lot table (proposed code out of date; existing per " +
                     ("state registry" if "state" in EXISTING_OVR[lid].get("reason", "").lower() else "city records") + ")")
        elif p > 0:
            L["units"], L["proposed_building"], L["split"] = round(p), True, bool(mid)
            g = dict(g, homes_source="MOD-IV lot table (proposed / under construction)")
        elif not (g.get("homes_source") or "").startswith(("building description", "map data")):
            L["units"] = 0
            g = dict(g, homes_source="MOD-IV lot table (no homes)")
    L["units_source"] = "researched (owner_overrides.csv)" if L.get("units_from_override") else \
                        (g.get("homes_source") if g else "map data")
    if lid in SUBLOT_FOLD:
        L["units_source"] += f"; homes of sub-lot {', '.join(SUBLOT_FOLD[lid])} (no outline in the parcel map)"
    L["tax_status"] = g.get("tax_status", ""); L["plan_area"] = g.get("plan_area", "")
    # PILOT list entries the parcel data had not tied to a lot (pilot_overrides.csv): a lot the tax list
    # calls taxable or nothing becomes pilot; "mixed" (PILOT and regular bills on one lot) stays as it is
    if lid in PILOT_FIX and L["tax_status"] in ("", "taxable"):
        L["tax_status"] = "pilot"
    L["plan_area_source"] = g.get("plan_area_source", "")
    if not L["plan_area"] and lid in PLAN:
        L["plan_area"], L["plan_area_source"] = PLAN[lid][0], "city plan layer (lot inside)"
    L["year_built"] = g.get("year_built", "")
    if lid in PARTNER_YEAR and PARTNER_YEAR[lid][0] != L["year_built"]:     # permits, PILOT start, building register (partner project)
        L["year_source"] = (f"SR1A/MOD-IV: {PARTNER_YEAR[lid][1]}" + (f" (tax list: {L['year_built']})" if L["year_built"] else ""))[:240]
        L["year_built"] = PARTNER_YEAR[lid][0]
    if lid in YEAR_OVR:
        L["year_source"] = ("research: " + YEAR_OVR[lid]["source"] + (f" (was: {L['year_built']})" if L["year_built"] else ""))[:240]
        L["year_built"] = YEAR_OVR[lid]["year"]
    if not L["year_built"] and lid in DECADE:          # decade only, from the state sales file (make_build_decades.py)
        L["build_decade"] = DECADE[lid]
    s_ = SALES.get(lid, {})
    L["last_deed_date"] = max(s_.get("last_deed_date", "") or "", DEEDED.get(lid, {}).get("recorded", "")); L["deeds_since_2019"] = s_.get("deeds_since_2019", 0)

# ---------------------------------------------------------------- flag service / manager mailing addresses
SERVICE_WORDS = re.compile(r"\b(TAX|ESCROW|LERETA|CORELOGIC|CORE LOGIC|MORTGAGE|SERVICING|SERVICER|BANK|LENDING|"
                           r"ATTN|ACCOUNTS PAYABLE|REAL ESTATE TAX|PROPERTY TAX)\b")
# Approved fuzzy address pairs (fuzzy_review.csv / fuzzy_approved.csv, decision = yes): spellings of one address
# become one mailing key here, so the manager / service checks below run on the combined address.
key_alias = {}


def _root(k):
    while k in key_alias:
        k = key_alias[k]
    return k


for _f in ("fuzzy_review.csv", "fuzzy_approved.csv"):
    if os.path.exists(_f):
        for r in csv.DictReader(open(_f, encoding="utf-8")):
            if r["kind"] == "mailing address" and (r.get("decision") or "").strip().lower() in ("yes", "y"):
                ra, rb = _root(r["key_a"]), _root(r["key_b"])
                if ra != rb:
                    key_alias[max(ra, rb)] = min(ra, rb)
n_alias = 0
for L in lots.values():
    if L["mailing_key"] and _root(L["mailing_key"]) != L["mailing_key"]:
        L["mailing_key_as_written"], L["mailing_key"] = L["mailing_key"], _root(L["mailing_key"])
        n_alias += 1
print(f"fuzzy address spellings merged: {len(key_alias)} keys, {n_alias} lots")
by_key = collections.defaultdict(list)
for L in lots.values():
    if L["mailing_key"]:
        by_key[L["mailing_key"]].append(L)
# Management offices: a shared mailing address that is a property manager's, not the owners'. Reviewed addresses come
# from manager_offices.csv; otherwise the rule: the BHI authorized agent at this address is a management-type company,
# is not itself an owner billed here, and serves 10+ registered owners citywide.
from jc_address import mailing_keys as _mk
MGR_WORDS = re.compile(r"MANAG|MGMT|MGT|MNGT|PROPERTY CARE|PROP CARE|REALTY|PROPERTIES|PROPERTY SERVICES|"
                       r"PINNACLE CITY LIVING")   # Nov 12: NYC third-party manager (agent for the Essendon-group LLCs)
_bn = lambda x: re.sub(r"[^A-Z0-9]", "", re.split(r"%|C/O", (x or "").upper())[0])
office_review = {}
if os.path.exists("manager_offices.csv"):
    office_review = {r["mailing_key"]: r for r in csv.DictReader(open("manager_offices.csv", encoding="utf-8"))}
agent_at = collections.defaultdict(lambda: collections.defaultdict(set))   # mailing key -> agent -> registered owners
if os.path.exists("bhi_owners_jc.csv"):
    for o in csv.DictReader(open("bhi_owners_jc.csv", encoding="utf-8")):
        p = [x.strip() for x in (o["agent_address"] or "").split(",")]
        if p and p[0]:
            for k in set(_mk(p[0], ", ".join(p[1:3]), p[3] if len(p) > 3 else "")):
                if k:
                    agent_at[k][o["agent_name"].strip()].add(_bn(o["owner_name"]))
agent_reach = collections.defaultdict(set)
for k, ags in agent_at.items():
    for a_, owners in ags.items():
        agent_reach[_bn(a_)] |= owners
manager_office = {}
for key in by_key:
    rv = office_review.get(key)
    if rv:
        if rv["decision"] == "manager":
            manager_office[key] = (rv["manager"], "reviewed")
        continue
    owners_here = {_bn(L["owner"]) for L in by_key[key]}
    for a_, _ in sorted(agent_at.get(key, {}).items(), key=lambda kv: -len(kv[1])):
        if MGR_WORDS.search(a_.upper()) and _bn(a_) not in owners_here and len(agent_reach[_bn(a_)]) >= 10:
            manager_office[key] = (a_.upper(), "rule")
            break

flags = {}
for key, Ls in by_key.items():
    names = {L["owner"] for L in Ls if L["owner"]}
    link_names = {L["owner"] for L in Ls if linkable(L)}
    if len(names) < 2:
        continue
    ind = {L["owner"] for L in Ls if L["owner_type"] == "individual"}
    condo = {L["owner"] for L in Ls if L["owner_type"] == "condo/association"}
    cares = collections.Counter(L["care_of"] for L in Ls if L["care_of"])
    raw = " ".join(sorted({L["mailing_raw"] for L in Ls}))
    share_ind = len(ind) / max(1, len(names))
    reason = ""
    if SERVICE_WORDS.search(raw):
        reason = "lender / tax-service wording in address"
    elif len(names) >= 5 and share_ind >= 0.5:
        reason = f"mostly individual owners ({len(ind)} of {len(names)} names): likely a manager or agent"
    elif len(condo) >= 3 and len(condo) >= len(names) / 2:
        reason = "mostly condo associations: likely a management company"
    _rv = office_review.get(key, {})
    if not reason and _rv.get("decision") == "not an owner":
        reason = _rv["reason"]
    if not reason and _rv.get("decision") == "manager" and _rv.get("manager") and key not in manager_office:
        manager_office[key] = (_rv["manager"], "reviewed")
    if not reason and key in manager_office:
        reason = f"management office: {manager_office[key][0]} ({manager_office[key][1]})"
    if not reason and len(link_names) < 2:
        reason = "fewer than 2 private owners here (others are government, condo or institution)"
    use = not reason
    top_care = cares.most_common(1)[0] if cares else ("", 0)
    manager = top_care[0] if top_care[1] >= max(2, len(Ls) / 2) else ""
    if _rv.get("decision") == "owner's office":                # reviewed: the care-of is the owner's own office
        manager = ""
    flags[key] = dict(mailing_key=key, mailing_raw=raw[:200], lots=len(Ls), owner_names=len(names),
                      individual_names=len(ind), condo_names=len(condo), common_care_of=manager,
                      used_as_link="yes" if use else "no", reason_not_used=reason if not use else "")

def _pl(k):
    return "|".join(k.split("|")[:2])                   # same street and ZIP = one place (suite spelled or not)


# ---------------------------------------------------------------- cluster (union-find over owner entities)
parent = {}


def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[rb] = ra


# Reviewed splits (keep_separate.csv): lots that share an owner name or billing address with a group but are shown to
# belong to someone else (e.g. Newport Centre mall lots billed via Simon Property's tax service). Each label is its own
# entity, and these lots are held out of shared-address, hint, fuzzy and deed links.
SEPARATE = {}
if os.path.exists("keep_separate.csv"):
    SEPARATE = {r["lot_id"]: r["entity_label"].strip().upper() for r in csv.DictReader(open("keep_separate.csv", encoding="utf-8"))}


def entity(L):
    if L["lot_id"] in SEPARATE:
        return ("S", SEPARATE[L["lot_id"]])
    # companies are one entity per name; individuals are one entity per (name, mailing address)
    return ("C", L["owner"]) if L["owner_type"] == "company" else ("I", L["owner"], L["mailing_key"])


link_reason = collections.defaultdict(set)
for L in lots.values():
    if linkable(L) and L["owner"]:
        e = entity(L)
        find(e)
        link_reason[e].add("same owner name")
# An individual's lot that changed hands after the tax list's owner date, billed to an address other owners share:
# either the owner name or the mailing address is stale, so the person named is not linked through that address.
OWNER_DATE = "2025-10-01"
held_out = set(k for k in SEPARATE)
for key, info in flags.items():
    if info["used_as_link"] == "yes":
        for L in by_key[key]:
            if L["owner_type"] == "individual" and (L.get("last_deed_date") or "") >= OWNER_DATE:
                held_out.add(L["lot_id"])
                L["mailing_note"] = ((L.get("mailing_note") or "") + "; " if L.get("mailing_note") else "") + \
                    "not linked: sold after the owner date, so owner name or mailing address is likely stale"
print(f"individual lots held out of shared-address links (sold since {OWNER_DATE}): {len(held_out)}")
# Outliers at big-operator addresses: where a shared billing address belongs to a large operator
# (500+ homes bill there, or a high-rise of 7+ stories / a 100+ home building does), the address alone links only owners that fit the
# operator's pattern: a "core" name (3+ lots there), a name sharing a distinctive word with another name there, or lots
# within 1 km of the core names' lots. Anyone else needs a second piece of evidence (state filing, reviewed
# hint, same deed, known parent), which the later passes add if it exists. Portfolios of small buildings are unaffected,
# and so is an address where core names hold under half the lots (one LLC per building is that operator's pattern).
BIG_ADDR_HOMES, HIGHRISE_STORIES, HIGHRISE_HOMES, OUTLIER_KM = 500, 7, 100, 1.0
_GENERIC = {"LLC", "INC", "CORP", "CO", "LP", "LLP", "LTD", "UR", "THE", "OF", "AND", "&", "ASSOC", "ASSOCIATES",
            "ASSOCIATION", "HOLDING", "HOLDINGS", "GROUP", "REALTY", "PROPERTY", "PROPERTIES", "DEVELOPMENT", "MANAGEMENT",
            "STREET", "ST", "AVENUE", "AVE", "PLACE", "PL", "DRIVE", "BLVD", "ROAD", "FIRST", "SECOND", "THIRD", "TENTH",
            "NINTH", "EIGHTH", "FEE", "OWNER", "PARTNERS", "INVESTMENTS", "ESTATES", "EST", "TRUST", "JERSEY", "CITY",
            "NEW", "URBAN", "RENEWAL", "VENTURES", "ENTERPRISES", "CAPITAL", "EQUITIES", "NJ", "JC", "II", "III", "IV", "X"}
def _stories(b):
    m = re.match(r"\s*(\d+)\s*S", b or "")
    return int(m.group(1)) if m else 0
def _tokens(name):
    return {t for t in re.findall(r"[A-Z]{3,}", name or "") if t not in _GENERIC}
addr_outliers = {}                                   # mailing key -> set of owner entities not linked by the address alone
for key, info in flags.items():
    if info["used_as_link"] != "yes":
        continue
    Ls = [L for L in by_key[key] if linkable(L) and L["owner"] and L["lot_id"] not in held_out]
    big = (sum(L["units"] for L in by_key[key]) >= BIG_ADDR_HOMES or
           any(_stories(L.get("building")) >= HIGHRISE_STORIES or L["units"] >= HIGHRISE_HOMES for L in by_key[key]))
    if not big:
        continue
    n_by = collections.Counter(L["owner"] for L in Ls)
    core = {o for o, n in n_by.items() if n >= 3}
    if not core or sum(n_by[o] for o in core) < 0.5 * len(Ls):    # no dominant operator name: one LLC per building
        continue                                                  # is this operator's pattern, so nothing stands out
    core_xy = [L["_xy"] for L in Ls if L["owner"] in core and L.get("_xy")]
    def _km(a, b):
        return ((a[0] - b[0]) * 84.2) ** 2 + ((a[1] - b[1]) * 111.0) ** 2   # squared km at Jersey City's latitude
    out = set()
    for o in n_by:
        if o in core or any(_tokens(o) & _tokens(o2) for o2 in n_by if o2 != o):
            continue                                   # a core name, or shares a distinctive word with another name here
        xy = [L["_xy"] for L in Ls if L["owner"] == o and L.get("_xy")]
        if not xy or not core_xy or min(_km(a, b) for a in xy for b in core_xy) <= OUTLIER_KM ** 2:
            continue                                   # within OUTLIER_KM of the operator's own lots
        out |= {entity(L) for L in Ls if L["owner"] == o}
    if out:
        addr_outliers[key] = out
print("big-operator addresses with outlier owners held out of address links:", len(addr_outliers),
      "| owners:", sum(len(v) for v in addr_outliers.values()))
with open("address_link_outliers.csv", "w", newline="", encoding="utf-8") as _f:
    _w = csv.writer(_f); _w.writerow(["mailing_key", "owner", "lots", "addresses", "neighborhoods"])
    for key, out in sorted(addr_outliers.items()):
        for e in sorted(out):
            _ls = [L for L in by_key[key] if entity(L) == e]
            _w.writerow([key, e[1], len(_ls), "; ".join(L["address"] for L in _ls), "; ".join(sorted({L["neighborhood"] for L in _ls}))])
            for L in _ls:
                L["mailing_note"] = ((L.get("mailing_note") or "") + "; " if L.get("mailing_note") else "") + \
                    "not linked by this address alone: outlier at a large operator's billing address (needs a second piece of evidence)"
for key, info in flags.items():
    if info["used_as_link"] != "yes":
        continue
    ents = sorted({entity(L) for L in by_key[key] if linkable(L) and L["owner"]
                   and L["lot_id"] not in held_out} - addr_outliers.get(key, set()))
    for e in ents[1:]:
        union(ents[0], e)
    for e in ents:
        link_reason[e].add("shared mailing address")

# Reviewed fuzzy matches (fuzzy_review.csv, decision = yes): spelling variants of one owner name or one mailing address
FUZZY = "fuzzy_review.csv"
if os.path.exists(FUZZY) or os.path.exists("fuzzy_approved.csv"):   # approved pairs apply even with no open review list
    ents_by_owner = collections.defaultdict(set)
    for L in lots.values():
        if linkable(L) and L["owner"]:
            if L["lot_id"] not in SEPARATE:
                ents_by_owner[L["owner"]].add(entity(L))
    n_fuzzy = 0
    fz_rows = list(csv.DictReader(open(FUZZY, encoding="utf-8"))) if os.path.exists(FUZZY) else []
    if os.path.exists("fuzzy_approved.csv"):                 # approved pairs moved out of the review list
        fz_rows += list(csv.DictReader(open("fuzzy_approved.csv", encoding="utf-8")))
    for r in fz_rows:
        if (r.get("decision") or "").strip().lower() not in ("yes", "y"):
            continue
        if r["kind"] != "owner name":
            continue                                       # addresses were merged into one key above
        ents = sorted(ents_by_owner.get(r["key_a"], set()) | ents_by_owner.get(r["key_b"], set()))
        why = "fuzzy owner name (reviewed)"
        for e in ents[1:]:
            union(ents[0], e)
        for e in ents:
            link_reason[e].add(why)
        n_fuzzy += 1
    print(f"fuzzy owner-name matches applied: {n_fuzzy}")
    for L in lots.values():                                # mark lots whose address spelling was merged
        if L.get("mailing_key_as_written"):
            link_reason[entity(L)].add("fuzzy mailing address (reviewed)")

# Reviewed hints (linking_review.csv, decision = yes): same-day sales, LLC naming families
HINT_MAX = 20     # a hint never joins two groups that are each this big already: too little evidence for that much
_hint_rows = []
for _f in ("linking_review.csv", "linking_approved.csv"):
    if os.path.exists(_f):
        _hint_rows += list(csv.DictReader(open(_f, encoding="utf-8")))
_BHI_OWN = collections.defaultdict(set)
if os.path.exists("bhi_owners_jc.csv"):
    for _r in csv.DictReader(open("bhi_owners_jc.csv", encoding="utf-8")):
        if _r["lot_id"] and _r["owner_name"]:
            _BHI_OWN[_r["lot_id"]].add(_r["owner_name"])


_GEN_T = set("LLC INC CORP THE AND REALTY PROPERTIES HOLDINGS GROUP ASSOCIATES MANAGEMENT INVESTMENTS DEVELOPMENT "
             "URBAN RENEWAL STREET AVENUE AVE JERSEY CITY NJ FAMILY TRUST".split())


_STREET_T = {w for r in csv.DictReader(open("jc_street_names.csv", encoding="utf-8")) for w in r["canonical_street"].split()} \
    if os.path.exists("jc_street_names.csv") else set()
_STREET_T |= set("FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH TENTH ELEVENTH TWELFTH CONDO CONDOMINIUM "
                 "CONDOMINIUMS ASSOC ASSN ASSOCIATION ASS HOUSING HOME HOMES PARK VIEW PLAZA TOWER TOWERS GARDENS JFK MLK".split())


def _toks(x, digits=False):
    x = re.split(r"%|\bC/O\b", (x or "").upper())[0]
    return {t for t in re.sub(r"[^A-Z0-9 ]", " ", x.replace(".", "")).split()
            if t not in _GEN_T and (t.isdigit() and digits or len(t) >= 3 and not t.isdigit())}


def _simple(x):
    return "".join(sorted(_toks(x)))                   # word order differs (tax list: surname first)


def _full(x):
    return "".join(sorted(_toks(x, digits=True)))      # with house numbers: "127-129 CARLTON AVE" is not "45 CARLTON"


def _tax_is_bhi_owner(lid):
    """Is the registry owner still the tax-list owner? Shared name word (co-owners, surname-first) or a close spelling;
    otherwise only a company owner with no sale since the tax list (the registry often names an LLC's member).
    A lot that fails was most likely sold: its tax owner is the seller, so a BHI hint must not link it."""
    L = lots[lid]
    t = L["owner"] if lid in DEEDED else L["owner_raw"] or L["owner"]
    if lid in DEEDED:      # '737 COMMUNIPAW JC LLC' sold to '737 COMMUNIPAW REALTY LLC': only the very same name counts
        _ex = lambda x: re.sub(r"[^A-Z0-9]", "", re.sub(r"\b(LLC|L L C|INC|CORP|LP)\b", "", re.sub(r"[.,]", "", x.upper())))
        return any(_ex(t) == _ex(o) for o in _BHI_OWN.get(lid, ()))
    for o in _BHI_OWN.get(lid, ()):
        if (_toks(t) & _toks(o)) - _STREET_T or difflib.SequenceMatcher(None, _simple(t), _simple(o)).ratio() >= 0.85:
            return True
    return L["owner_type"] == "company" and (L.get("last_deed_date") or "") < OWNER_DATE


if _hint_rows:
    n_hint = 0
    _size = collections.Counter()
    for L in lots.values():
        if linkable(L) and L["owner"]:
            _size[find(entity(L))] += 1
    for r in _hint_rows:
        if (r.get("decision") or "").strip().lower() not in ("yes", "y"):
            continue
        ids = [k for k in r["lot_ids"].split() if k in lots and linkable(lots[k]) and lots[k]["owner"]
               and k not in SEPARATE and (k not in DEEDED or r["kind"].startswith(("BHI", "DCA", "Buyer")))]   # other hints were about the seller
        if r["kind"].startswith(("BHI", "DCA")):                    # registry owner must still be the tax-list owner: when the
            ids = [k for k in ids if _tax_is_bhi_owner(k)]  # state has a newer owner, the tax owner is the seller
        ents = sorted({entity(lots[k]) for k in ids})
        if len(ents) < 2:
            continue
        big = [g for g in {find(e) for e in ents} if _size[g] >= HINT_MAX]
        if len(big) >= 2 and "[guard waived]" not in (r.get("reviewer_note") or ""):
            print(f'  hint not applied (would join {len(big)} groups of {HINT_MAX}+ lots): {r["hint"]}')
            continue
        roots = {find(e) for e in ents}
        total = sum(_size[g] for g in roots)
        for e in ents[1:]:
            union(ents[0], e)
        _size[find(ents[0])] = total if ents else 0
        for e in ents:
            link_reason[e].add(f'reviewed hint: {r["kind"]}')
        n_hint += 1
    print(f"reviewed hints applied: {n_hint}")

# One deed conveying several lots = one buyer. Linked when that deed is still each lot's latest and came before the
# tax list's owner date (so the owner names shown are the buyer's).
for date, ks in load_multi_lot_deeds(os.path.join(PARTNER, "partner_sales.json")):
    if date >= OWNER_DATE:
        continue
    ents = sorted({entity(lots[k]) for k in ks if k in lots and k not in SEPARATE and lots[k].get("last_deed_date") == date
                   and linkable(lots[k]) and lots[k]["owner"]})
    for e in ents[1:]:
        union(ents[0], e)
    if len(ents) > 1:
        for e in ents:
            link_reason[e].add("same deed (multi-lot sale)")

# NJ DCA Bureau of Housing Inspection registry (multiple dwellings and condos; bhi_registry_jc.csv)
BHI = collections.defaultdict(list)
if os.path.exists("bhi_registry_jc.csv"):
    for r in csv.DictReader(open("bhi_registry_jc.csv", encoding="utf-8")):
        if r["lot_id"]:
            BHI[r["lot_id"]].append(r)
# BHI owners / agents (bhi_owners_jc.csv, from the Bureau of Housing Inspection Dashboard): kept beside the tax owner
BHI_O = collections.defaultdict(list)
if os.path.exists("bhi_owners_jc.csv"):
    for r in csv.DictReader(open("bhi_owners_jc.csv", encoding="utf-8")):
        if r["lot_id"]:
            BHI_O[r["lot_id"]].append(r)
_SUFFIX = re.compile(r"\b(LLC|L L C|INC|CORP|CORPORATION|CO|COMPANY|LP|LLP|LTD|THE|ET ALS?|ETAL|C/O.*)\b")


_EXP = {"AVE": "AVENUE", "AV": "AVENUE", "ST": "STREET", "MGMT": "MANAGEMENT", "MGT": "MANAGEMENT", "MANAGMENT": "MANAGEMENT",
        "MNGT": "MANAGEMENT", "DEV": "DEVELOPMENT", "PROP": "PROPERTIES", "PROPS": "PROPERTIES", "ASSOC": "ASSOCIATES",
        "ASSN": "ASSOCIATION", "RLTY": "REALTY", "INV": "INVESTMENTS", "HLDGS": "HOLDINGS", "AUTH": "AUTHORITY",
        "BLVD": "BOULEVARD", "JC": "JERSEY CITY", "ENTERPRISESINC": "ENTERPRISES"}


def _nm(x):
    x = re.split(r"%|\bC/O\b|\bATTN\b", (x or "").upper())[0].replace(".", "").replace(",", " ")   # drop "% manager"
    x = re.sub(r"[^A-Z0-9 ]", " ", _SUFFIX.sub(" ", x))
    toks = []
    for t in x.split():
        toks += _EXP.get(t, t).split()
    return "".join(sorted(t for t in toks if t not in ("L", "C", "LLC", "INC")))


for L in lots.values():
    os_ = BHI_O.get(L["lot_id"], [])
    L["bhi_owner"] = "; ".join(sorted({r["owner_name"] for r in os_ if r["owner_name"]}))
    L["bhi_owner_address"] = "; ".join(sorted({r["owner_address"] for r in os_ if r["owner_address"]}))
    L["bhi_agent"] = "; ".join(sorted({r["agent_name"] for r in os_ if r["agent_name"]}))
    L["bhi_agent_address"] = "; ".join(sorted({r["agent_address"] for r in os_ if r["agent_address"]}))
    L["bhi_last_inspection"] = max((r["last_cyclical_inspection"] for r in os_), default="")
    L["bhi_built"] = min((r["built_month_year"] for r in os_ if r["built_month_year"]), default="")
    L["bhi_stories"] = max((int(r["stories"] or 0) for r in os_), default="") if os_ else ""
    # bhi_registry_jc.csv is the dashboard view filtered to "Excluded from Local Lead Inspection? = true" (lead-exempt);
    # a registration only in the owners list is not exempt, so municipal lead inspection (P.L. 2021, c.182) applies.
    if os_ or BHI.get(L["lot_id"]):
        regs_exempt = {r["bhi_registration"] for r in BHI.get(L["lot_id"], []) if r.get("url")}
        regs_all = {r["bhi_registration"] for r in os_} | regs_exempt
        not_exempt = regs_all - regs_exempt
        L["bhi_lead_local_inspection"] = ("applies" if not_exempt and not regs_exempt else
                                          "applies to some registrations" if not_exempt else "exempt")
    else:
        L["bhi_lead_local_inspection"] = ""
    if not os_ or not L["bhi_owner"]:
        L["bhi_owner_vs_tax"] = ""
    else:
        t = _nm(L["owner_raw"] or L["owner"])
        best = max(difflib.SequenceMatcher(None, t, _nm(r["owner_name"])).ratio() for r in os_ if r["owner_name"])
        if best < 0.85 and any((_toks(L["owner_raw"] or L["owner"]) & _toks(r["owner_name"])) - _STREET_T
                               for r in os_ if r["owner_name"]):
            best = 0.85                                     # co-owners / one of several names ("YE TAO & LI BIN" ~ "BIN LI")
        L["bhi_owner_vs_tax"] = "same" if best >= 0.97 else "similar" if best >= 0.85 else \
            ("differs; sold since the tax list" if (L.get("last_deed_date") or "") >= OWNER_DATE else "differs")
    if not BHI.get(L["lot_id"]) and os_:                  # registered, but missing from the registry list
        BHI[L["lot_id"]] = [dict(bhi_registration=r["bhi_registration"], units=r["units"], status=r["status"], url="",
                                 address=r["address"]) for r in os_]

# Registrations that repeat another registration for the same building (reviewed): not counted again.
DUP_REG = set()
if os.path.exists("bhi_duplicate_registrations.csv"):
    DUP_REG = {r["duplicate_registration"] for r in csv.DictReader(open("bhi_duplicate_registrations.csv", encoding="utf-8"))}


def _bhi_addr(a):
    a = re.sub(r"\b(STREET|ST|AVENUE|AVE|BOULEVARD|BLVD|PLACE|PL|DRIVE|DR)\b", "", (a or "").upper())
    return re.sub(r"\W", "", a)


for L in lots.values():
    rs = BHI.get(L["lot_id"], [])
    L["bhi_registrations"] = "; ".join(dict.fromkeys(r["bhi_registration"] for r in rs))   # one entry per registration (the owner list has a row per building)
    # one building registered twice (e.g. old and new owner entity at 547 Montgomery St): same address and same unit
    # count on one lot -> counted once
    _once = {(_bhi_addr(r.get("address", "")), r["units"]): r for r in rs}
    # ... and one building filed under two registrations (reviewed list, bhi_duplicate_registrations.csv)
    _once = {k_: r for k_, r in _once.items() if r["bhi_registration"] not in DUP_REG}
    L["bhi_units"] = sum(int(float(r["units"] or 0)) for r in _once.values()) if rs else ""
    L["bhi_duplicate_registrations"] = len(rs) - len(_once) if rs else ""
    L["bhi_status"] = "; ".join(sorted({r["status"] for r in rs}))
    L["bhi_url"] = rs[0]["url"] if len(rs) == 1 else ""
    L["bhi_units_vs_ours"] = "" if not rs else ("same" if L["bhi_units"] == L["units"] else
                                                  f'differs (ours {L["units"]})')

# DCA licensed rooming / boarding houses and shelters (licensed_facilities_jc.csv, from RBHS_Facility_List)
FAC = collections.defaultdict(list)
if os.path.exists("licensed_facilities_jc.csv"):
    for r in csv.DictReader(open("licensed_facilities_jc.csv", encoding="utf-8")):
        if r["lot_id"]:
            FAC[r["lot_id"]].append(r)
PERM = {}                                               # NJ construction permit data, Jersey City (permits_by_lot_jc.csv)
if os.path.exists("permits_by_lot_jc.csv"):
    PERM = {r["lot_id"]: r for r in csv.DictReader(open("permits_by_lot_jc.csv", encoding="utf-8"))}
for L in lots.values():
    p_ = PERM.get(L["lot_id"], {})
    for c in ("permits", "last_permit_date", "alteration_permits", "new_construction_permits", "demolition_permits",
              "units_net_certified", "permit_construction_cost"):
        L[c] = p_.get(c, "")
AFF = collections.defaultdict(list)                     # NJ Guide to Affordable Housing, Hudson 2022 (affordable_housing_jc.csv)
if os.path.exists("affordable_housing_jc.csv"):
    for r in csv.DictReader(open("affordable_housing_jc.csv", encoding="utf-8")):
        if r["lot_id"]:
            AFF[r["lot_id"]].append(r)
for L in lots.values():
    a_ = AFF.get(L["lot_id"], [])
    L["affordable_development"] = "; ".join(r["development"] for r in a_)
    L["affordable_program"] = "; ".join(sorted({r["program"] for r in a_ if r["program"]}))
    L["affordable_units"] = "; ".join(r["units"] for r in a_ if r["units"])
    L["affordable_manager"] = "; ".join(sorted({r["manager"] for r in a_ if r["manager"]}))
for L in lots.values():
    L["licensed_facility"] = "; ".join(f'{r["facility_type"].title()}: {r["facility_name"]}' for r in FAC.get(L["lot_id"], []))

# Owner-occupied: an individual whose tax bill goes to the property itself most likely lives there.
# A mailing street that is itself a real Jersey City street (HAWTHORNE PL vs HAWTHORNE AVE) is a different street.
JC_STREETS = {r["canonical_street"] for r in csv.DictReader(open("jc_street_names.csv", encoding="utf-8"))} \
    if os.path.exists("jc_street_names.csv") else set()
_STREET_T |= set("FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH TENTH ELEVENTH TWELFTH CONDO CONDOMINIUM "
                 "CONDOMINIUMS ASSOC ASSN ASSOCIATION ASS HOUSING HOME HOMES PARK VIEW PLAZA TOWER TOWERS GARDENS JFK MLK".split())
def _num_street(text, jc):
    p = parse_street(text or "", jc=jc)
    return p["number_low"], p["number_high"] or p["number_low"], p["street"]


for L in lots.values():
    L["owner_occupied"] = ""
    if L["owner_type"] != "individual" or not L.get("mailing_raw"):
        continue
    mk = L["mailing_key"].split("|")
    if len(mk) < 2 or not mk[1].startswith("073"):
        continue
    lo, hi, st = _num_street(L["address"], True)
    mlo, _, mst = _num_street(L["mailing_raw"].split(",")[0], True)
    if lo is None or mlo is None or not st or not lo <= mlo <= (hi or lo):
        continue
    if st == mst:
        L["owner_occupied"] = "likely"
    elif mst and mst not in JC_STREETS and difflib.SequenceMatcher(None, st, mst).ratio() >= 0.8:   # "EIGTH ST" for 8TH ST
        L["owner_occupied"] = "likely (street spelled differently)"

# Second evidence for large-operator outliers: the state affordable-housing guide names the same manager for the
# outlier's building and for another owner's building at the same billing address (e.g. RPM Development, 77 Park St).
_am = lambda x: re.sub(r"(.)\1+", r"\1", re.sub(r"[^A-Z]", "", (x or "").upper()))
for key, out in addr_outliers.items():
    others = [L for L in by_key[key] if entity(L) not in out and L.get("affordable_manager")]
    for e in out:
        mine = {_am(m) for L in by_key[key] if entity(L) == e for m in (L.get("affordable_manager") or "").split("; ") if m}
        hit = [L for L in others if mine & {_am(m) for m in L["affordable_manager"].split("; ")}]
        if hit:
            union(entity(hit[0]), e)
            link_reason[e].add("shared mailing address + same affordable-housing manager")
            for L in by_key[key]:
                if entity(L) == e:
                    L["mailing_note"] = L["mailing_note"].replace("not linked by this address alone: outlier at a large operator's billing address (needs a second piece of evidence)",
                                                              "outlier at a large operator's billing address, linked by a second piece of evidence (same affordable-housing manager)")

by_parent = collections.defaultdict(set)
for L in lots.values():
    if L["parent"] and linkable(L) and L["owner"]:
        by_parent[L["parent"]].add(entity(L))
for parent_name, ents in by_parent.items():
    ents = sorted(ents)
    for e in ents[1:]:
        union(ents[0], e)
    for e in ents:
        link_reason[e].add(f"known parent: {parent_name}")

comp = collections.defaultdict(list)
for L in lots.values():
    if linkable(L) and L["owner"]:
        comp[find(entity(L))].append(L)

# ---------------------------------------------------------------- complaints per lot
rep = collections.defaultdict(lambda: dict(reports=0, unresolved=0))
HAVE_REPORTS = REPORTS != "-"
for r in (csv.DictReader(open(REPORTS, encoding="utf-8")) if HAVE_REPORTS else []):
    lid = r.get("lot_id_best") or r.get("lot_id_by_map_pin")
    if lid:
        rep[lid]["reports"] += 1
        rep[lid]["unresolved"] += r["status"] in ("Open", "Acknowledged")

# ---------------------------------------------------------------- portfolio rows
# Reviewed group labels (group_labels.csv): the group holding anchor_lot gets this public name and kind
# (e.g. a management group whose ownership is not confirmed).
GROUP_LABELS = {}
if os.path.exists("group_labels.csv"):
    GROUP_LABELS = {r["anchor_lot"]: r for r in csv.DictReader(open("group_labels.csv", encoding="utf-8"))}
portfolios, pid_of = [], {}
ordered = sorted(comp.values(), key=lambda Ls: (-len(Ls), -sum(L["units"] for L in Ls)))
# Stable IDs (2026-11-17): a group keeps the ID of the previous build's group it shares the most lots with
# (largest groups choose first); new groups get numbers never used before. Registry: portfolio_ids.csv.
_prev, _maxid = {}, 0
if os.path.exists("portfolio_ids.csv"):
    for r in csv.DictReader(open("portfolio_ids.csv", encoding="utf-8")):
        if r["lot_id"] == "_max":
            _maxid = int(r["portfolio_id"][1:])
        else:
            _prev[r["lot_id"]] = r["portfolio_id"]
    _maxid = max([_maxid] + [int(v[1:]) for v in _prev.values()])
_taken, _ids = set(), []
for Ls in ordered:
    c = collections.Counter(_prev[L["lot_id"]] for L in Ls if L["lot_id"] in _prev and L["lot_id"] not in DEEDED)   # a sold lot does not carry the seller's ID
    pick = next((o for o, _ in sorted(c.items(), key=lambda x: (-x[1], x[0])) if o not in _taken), None)
    if pick is None and all(L["lot_id"] in DEEDED for L in Ls) and os.path.exists("portfolio_ids_deeded.csv"):
        _pd = globals().setdefault("_PD", {r["lot_id"]: r for r in csv.DictReader(open("portfolio_ids_deeded.csv", encoding="utf-8"))})
        pick = next((_pd[L["lot_id"]]["portfolio_id"] for L in Ls if L["lot_id"] in _pd and _pd[L["lot_id"]]["buyer"] == L["owner"]
                     and _pd[L["lot_id"]]["portfolio_id"] not in _taken), None)
    if pick is None:
        _maxid += 1
        pick = f"P{_maxid:05d}"
    _taken.add(pick); _ids.append(pick)
for Ls, pid in zip(ordered, _ids):
    for L in Ls:
        pid_of[L["lot_id"]] = pid
    if len(Ls) < 2:
        continue
    names = collections.Counter(L["owner"] for L in Ls)
    keys = collections.Counter(L["mailing_key"] for L in Ls if L["mailing_key"])
    linked_keys = [k for k in keys if flags.get(k, {}).get("used_as_link") == "yes"]
    types = collections.Counter(L["owner_type"] for L in Ls)
    cares = collections.Counter(L["care_of"] for L in Ls if L["care_of"])
    managers = sorted({flags[k]["common_care_of"] for k in linked_keys if flags[k]["common_care_of"]})
    evidence = []
    if any(n > 1 for n in names.values()):
        evidence.append("same owner name")
    if linked_keys:
        evidence.append(f"shared mailing address ({len(linked_keys)})")
    hints = sorted({w for L in Ls for w in link_reason.get(entity(L), ()) if w.startswith("reviewed hint")})
    if hints:
        evidence.append("; ".join(hints))
    if any("same deed (multi-lot sale)" in link_reason.get(entity(L), ()) for L in Ls):
        evidence.append("same deed (multi-lot sale)")
    fz = sorted({w for L in Ls for w in link_reason.get(entity(L), ()) if w.startswith("fuzzy")})
    if fz:
        evidence.append("; ".join(fz))
    parents = sorted({L["parent"] for L in Ls if L["parent"]})
    if parents:
        evidence.append("researched parent: " + "; ".join(parents))
    review, notes = [], []
    _reviewed_places = {_pl(k) for k in linked_keys if office_review.get(k, {}).get("decision") in ("operator", "owner's office")}
    _all_reviewed = bool(linked_keys) and {_pl(k) for k in linked_keys} <= _reviewed_places
    _one_place_llcs = len({_pl(k) for k in linked_keys}) == 1 and set(types) <= {"company"}
    if len(names) > 25 and not (_all_reviewed or _one_place_llcs):
        review.append(f"{len(names)} owner names")
    _place = _pl
    linked_places = {_place(k) for k in linked_keys}
    if len(linked_places) >= 3 and not _all_reviewed:
        review.append(f"joined through {len(linked_places)} mailing addresses (chain)")
    if managers:
        review.append("shared address is a care-of manager's: " + "; ".join(managers)[:80])
    # Bridges: one owner name billed at two linked addresses that each carry other owners' lots.
    # Removing that name would split the portfolio, so the join rests on it alone.
    if len(linked_places) >= 2:
        keys_of = collections.defaultdict(set)
        for L in Ls:
            if L["mailing_key"] in linked_keys:
                keys_of[L["owner"]].add(_place(L["mailing_key"]))
        lots_at = collections.Counter(_place(L["mailing_key"]) for L in Ls)
        bridges = [o for o, ks in keys_of.items()
                   if len(ks) >= 2 and sum(1 for k in ks if lots_at[k] >= 5) >= 2]
        if bridges and not _all_reviewed:
            review.append("groups joined only through: " + "; ".join(bridges[:3]))
    if types["individual"] and types["company"] and linked_keys:
        notes.append("individual owner(s) share a mailing address with companies")
    if all(L["lot_id"] in SEPARATE for L in Ls) and len({SEPARATE[L["lot_id"]] for L in Ls}) == 1 and len({L["parent"] for L in Ls}) == 1 and Ls[0]["parent"]:
        confidence, review = "high", []          # set apart by hand under a researched parent (keep_separate.csv + owner_overrides.csv)
    elif len(names) == 1:
        confidence = "high"                      # one owner name across several lots
    elif review:
        confidence = "low - review"
    elif len(linked_keys) == 1 and len(names) <= 10:
        confidence = "high"                      # a handful of names, all billed at one address
    else:
        confidence = "medium"
    # Units: existing buildings only; a large building repeated on several lots of one owner counts once
    seen_bldg, units, proposed_units = set(), 0, 0
    for L in Ls:
        k = (L["lot_id"],) if L.get("split") or L["units"] < 20 else (L["owner"], L["building"], L["units"])
        if k in seen_bldg:
            continue
        seen_bldg.add(k)
        if L["proposed_building"]:
            proposed_units += L["units"]
        else:
            units += L["units"]
    reports = sum(rep[L["lot_id"]]["reports"] for L in Ls)
    _lab = next((GROUP_LABELS[L["lot_id"]] for L in Ls if L["lot_id"] in GROUP_LABELS), None)
    if _lab:
        notes.append(_lab["note"]) if _lab.get("note") else None
    portfolios.append(dict(
        portfolio_id=pid, portfolio_name=(_lab["label"] if _lab else parents[0] if len(parents) == 1 else names.most_common(1)[0][0]),
        group_kind=(_lab["group_kind"] if _lab else "ownership group"),
        confidence=confidence,
        lots=len(Ls), units=units, proposed_units=proposed_units, owner_names=len(names),
        owner_types="; ".join(f"{t} {n}" for t, n in types.most_common()),
        top_owner_names="; ".join(n for n, _ in names.most_common(8)),
        mailing_addresses=len(keys),
        top_mailing_addresses="; ".join(sorted({L["mailing_raw"] for L in Ls if L["mailing_key"] == k})[0]
                                        for k, _ in keys.most_common(3)),
        care_of="; ".join(c for c, _ in cares.most_common(3)),
        evidence="; ".join(evidence), review_reasons="; ".join(review), notes="; ".join(notes),
        wards="".join(sorted({L["ward"] for L in Ls if L["ward"]})),
        buildings_with_reports=sum(1 for L in Ls if rep[L["lot_id"]]["reports"]),
        reports=reports, unresolved_reports=sum(rep[L["lot_id"]]["unresolved"] for L in Ls),
        reports_per_100_units=round(100 * reports / units, 1) if units else "",
        sample_addresses="; ".join(L["address"] for L in sorted(Ls, key=lambda L: -L["units"])[:5]),
        lots_with_deed_since_2019=sum(1 for L in Ls if L["last_deed_date"]),
        latest_deed=max((L["last_deed_date"] for L in Ls if L["last_deed_date"]), default=""),
        tax_status_mix="; ".join(f"{t} {n}" for t, n in collections.Counter(L["tax_status"] or "n/a" for L in Ls).most_common(4)),
        owner_occupied_lots=sum(1 for L in Ls if L.get("owner_occupied")),
        bhi_registered_lots=sum(1 for L in Ls if L.get("bhi_registrations")),
        bhi_units=sum(L["bhi_units"] or 0 for L in Ls if L.get("bhi_registrations")),
    ))

COMPLAINT_COLS = {"buildings_with_reports", "reports", "unresolved_reports", "reports_per_100_units"}
HAVE_OVERRIDES = any(L["parent"] or L["override_source"] for L in lots.values())
with open("jc_portfolios.csv", "w", newline="", encoding="utf-8") as f:
    pcols = [c for c in portfolios[0] if HAVE_REPORTS or c not in COMPLAINT_COLS]
    w = csv.DictWriter(f, fieldnames=pcols, extrasaction="ignore"); w.writeheader(); w.writerows(portfolios)

with open("jc_lot_portfolios.csv", "w", newline="", encoding="utf-8") as f:
    cols = ["lot_id", "address", "ward", "neighborhood", "owner_raw", "owner", "owner_type", "care_of", "units",
            "units_source", "building", "year_built", "build_decade", "year_source", "tax_status", "plan_area", "plan_area_source", "last_deed_date",
            "deeds_since_2019", "owner_occupied", "permits", "last_permit_date", "alteration_permits",
            "new_construction_permits", "demolition_permits", "units_net_certified", "permit_construction_cost", "licensed_facility", "affordable_development", "affordable_program",
            "affordable_units", "affordable_manager", "bhi_registrations", "bhi_units", "bhi_duplicate_registrations", "bhi_units_vs_ours",
            "bhi_status", "bhi_url", "bhi_owner", "bhi_owner_vs_tax", "bhi_owner_address", "bhi_agent",
            "bhi_agent_address", "bhi_last_inspection", "bhi_built", "bhi_stories", "bhi_lead_local_inspection", "mailing_raw", "mailing_key", "mailing_note", "mailing_key_used_as_link",
            "portfolio_id", "portfolio_lots",
            "linked_by"] + (["parent", "public_housing", "tenure", "override_source"] if HAVE_OVERRIDES else []) + \
           (["reports", "unresolved_reports"] if HAVE_REPORTS else [])
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
    size = collections.Counter(pid_of.values())
    for L in sorted(lots.values(), key=lambda L: L["lot_id"]):
        pid = pid_of.get(L["lot_id"], "")
        e = entity(L) if linkable(L) and L["owner"] else None
        w.writerow({**{k: L[k] for k in cols if k in L},
                    "mailing_key_used_as_link": flags.get(L["mailing_key"], {}).get("used_as_link", "n/a (not shared)"),
                    "portfolio_id": pid, "portfolio_lots": size.get(pid, ""),
                    "linked_by": "; ".join(sorted(link_reason.get(e, ()))) if e and size.get(pid, 0) > 1 else "",
                    "reports": rep[L["lot_id"]]["reports"], "unresolved_reports": rep[L["lot_id"]]["unresolved"]})

with open("portfolio_ids.csv.tmp", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["lot_id", "portfolio_id"])
    w.writerows(sorted(pid_of.items())); w.writerow(["_max", f"P{_maxid:05d}"])
os.replace("portfolio_ids.csv.tmp", "portfolio_ids.csv")
with open("portfolio_ids_deeded.csv", "w", newline="", encoding="utf-8") as f:       # keeps buyers' group IDs stable from build to build
    w = csv.writer(f); w.writerow(["lot_id", "buyer", "portfolio_id"])
    w.writerows([l, lots[l]["owner"], pid_of.get(l, "")] for l in sorted(DEEDED) if pid_of.get(l))

with open("jc_mailing_address_flags.csv", "w", newline="", encoding="utf-8") as f:
    rows = sorted(flags.values(), key=lambda r: -r["lots"])
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

types = collections.Counter(L["owner_type"] for L in lots.values())
print("lots:", len(lots), dict(types))
print(f"renumbered lots given a mailing address: {renumbered} | partner register lots: {len(REG)} | "
      f"lots with a deed since 2019: {sum(1 for L in lots.values() if L['last_deed_date'])}")
print("shared mailing addresses:", len(flags), "| used as links:", sum(f["used_as_link"] == "yes" for f in flags.values()))
print("portfolios (2+ lots):", len(portfolios), "| lots in them:", sum(p["lots"] for p in portfolios),
      "| by confidence:", dict(collections.Counter(p["confidence"] for p in portfolios)))


# ---------------------------------------------------------------- newer owner per the state registry (context, not a link)
_by_taxname = collections.defaultdict(set)
for L in lots.values():
    if pid_of.get(L["lot_id"]) and linkable(L) and _simple(L["owner_raw"] or L["owner"]):
        _by_taxname[_full(L["owner_raw"] or L["owner"])].add(pid_of[L["lot_id"]])
_psize = collections.Counter(pid_of.values())
_by_taxname.pop("", None)
for L in lots.values():
    L["bhi_owner_portfolio"] = ""
    if (L.get("bhi_owner_vs_tax") or "").startswith("differs"):
        pids = set()
        for o in _BHI_OWN.get(L["lot_id"], ()):
            pids |= _by_taxname.get(_full(o), set())
        pids.discard(pid_of.get(L["lot_id"], ""))
        L["bhi_owner_portfolio"] = "; ".join(f"{p} ({_psize[p]} lot{'s' if _psize[p] > 1 else ''})" for p in sorted(pids))


# ---------------------------------------------------------------- DCA property pages (dca_building_summary.csv, targeted pull)
DCA_COLS = ["dca_last_inspection", "dca_last_inspection_violations", "dca_inspection_history", "dca_max_violations",
            "dca_violations_since_2019", "dca_penalties_billed", "dca_continuing_violation_penalties", "dca_open_balance",
            "dca_written_off", "dca_open_judgments", "dca_open_judgment_amount", "dca_next_inspection_due"]
DCA = {}
if os.path.exists("dca_building_summary.csv"):
    _by = collections.defaultdict(list)
    for _r in csv.DictReader(open("dca_building_summary.csv", encoding="utf-8")):
        if _r["lot_id"]:
            _by[_r["lot_id"]].append(_r)
    _n = lambda x: int(float(x)) if x not in ("", None) else 0
    for _lid, _rs in _by.items():
        _last = max(_rs, key=lambda r: r["last_inspection"])     # latest inspected registration on the lot
        DCA[_lid] = dict(
            dca_last_inspection=_last["last_inspection"], dca_last_inspection_violations=_last["last_inspection_violations"],
            dca_inspection_history=" | ".join(r["inspection_history"] for r in _rs if r["inspection_history"]),
            dca_max_violations=max((_n(r["max_violations"]) for r in _rs), default=""),
            dca_violations_since_2019=sum(_n(r["violations_since_2019"]) for r in _rs),
            dca_penalties_billed=sum(_n(r["penalties_billed"]) for r in _rs),
            dca_continuing_violation_penalties=sum(_n(r["continuing_violation_penalties"]) for r in _rs),
            dca_open_balance=sum(_n(r["open_balance"]) for r in _rs), dca_written_off=sum(_n(r["written_off"]) for r in _rs),
            dca_open_judgments=sum(_n(r["open_judgments"]) for r in _rs),
            dca_open_judgment_amount=sum(_n(r["open_judgment_amount"]) for r in _rs),
            dca_next_inspection_due=min((r["next_inspection_due"] for r in _rs if r["next_inspection_due"]), default=""))
    print("lots with DCA property-page data:", len(DCA))


# ---------------------------------------------------------------- rent-control chat handoff (2026-11-13)
def _fold(lid):
    """Sub-lot with no outline in the parcel map -> its mother lot (as SUBLOT_FOLD does for homes)."""
    if lid in lots or "." not in lid.split("-")[-1]:
        return lid
    mom = lid.split("-")[0] + "-" + lid.split("-")[-1].split(".")[0]
    return mom if mom in lots else lid


# City code enforcement (EnerGov, city_code_cases_summary.py): counts summed onto the lot
CITY_COLS = ["city_housing_complaints", "city_housing_complaints_since_2021", "city_pest_complaints",
             "city_mold_leak_complaints", "city_heat_complaints", "city_open_housing_cases", "city_violation_notices", "city_summonses", "city_vacant_notices", "city_escalated_cases",
             "city_construction_code_cases",
             "city_zoning_code_cases", "city_vacant_property", "city_lead_safe_certificate", "city_last_housing_complaint"]
CITY = {}
if os.path.exists("city_code_cases_by_lot.csv"):
    for _r in csv.DictReader(open("city_code_cases_by_lot.csv", encoding="utf-8")):
        _l = _fold(_r["lot_id"])
        if _l not in lots:
            continue
        _num = [k for k in CITY_COLS if k not in ("city_lead_safe_certificate", "city_last_housing_complaint")]
        c = CITY.setdefault(_l, {k: 0 for k in _num})
        for k in _num:
            c[k] += int(_r[k] or 0)
        if _r["city_lead_safe_certificate"]:
            c["city_lead_safe_certificate"] = "yes"
        c["city_last_housing_complaint"] = max(c.get("city_last_housing_complaint", ""), _r["city_last_housing_complaint"])
    print("lots with city code-enforcement records:", len(CITY))

# Subsidies (subsidy_by_lot.py: HUD Section 8 / public housing, LIHTC, NJHMFA)
SUB_COLS = ["subsidy_programs", "hud_assisted_units", "lihtc_low_income_units", "affordability_end_year",
            "fha_insured_now", "federal_rent_preemption", "njhmfa_regulated"]
SUB = {}
if os.path.exists("subsidy_by_lot.csv"):
    for _r in csv.DictReader(open("subsidy_by_lot.csv", encoding="utf-8")):
        _l = _fold(_r["lot_id"])
        if _l in lots:
            s = SUB.setdefault(_l, {k: "" for k in SUB_COLS})
            for k in SUB_COLS:
                if _r[k] and not s[k]:
                    s[k] = _r[k]
                elif _r[k] and k == "subsidy_programs" and _r[k] not in s[k]:
                    s[k] += "; " + _r[k]
    print("lots with a subsidy record:", len(SUB))

# Rent control status (rent-control chat's verification of 471 lots; blank = not checked)
RC_COLS = ["rent_controlled_now", "rent_control_reason", "rent_control_exemption", "rent_control_exemption_end",
           "rent_control_confidence", "rent_control_city_list", "rent_control_filing", "rent_control_filing_rule"]
RC = {}
_rcf = "rent_control_inputs/rent_control_verification.csv"
if os.path.exists(_rcf):
    from match_address import Matcher as _M
    _mt = _M("jc_address_lookup.csv")
    # City list (rentcontrol.jcnj.org, Aug 2026): group B = listed; group A = not listed, except A1 = listed under a
    # mistyped block/lot. C1 (newer buildings neither counts) come only from the no-exempt working list.
    _ne = "rent_control_inputs/rent_control_verification_no_exempt.csv"
    _cat = {r["block_lot"]: r for r in csv.DictReader(open(_ne, encoding="utf-8"))} if os.path.exists(_ne) else {}
    _rows = list(csv.DictReader(open(_rcf, encoding="utf-8")))
    _seen = {r["block_lot"] for r in _rows}
    for _b, _r in _cat.items():
        if _b not in _seen and _r["category"].startswith("C1"):
            _rows.append(dict(_r, group="C1", rent_controlled_now="unknown"))
    for _r in _rows:
        _cl = ("on city list" if _r["group"] == "B" else
               "on city list (mistyped lot)" if _cat.get(_r["block_lot"], {}).get("category", "").startswith("A1") else
               "not on city list")
        _l = _fold(_r["block_lot"])
        if _l not in lots:                                    # old block numbers (e.g. 231036-14): match the address
            _x = _mt.match(_r["address"])
            _l = _x["lot_id"] if _x["method"] in ("exact", "near") else _l
        if _l in lots and _l not in RC:
            RC[_l] = dict(rent_controlled_now=_r["rent_controlled_now"], rent_control_reason=_r["reason"][:300],
                          rent_control_exemption=_r["program_or_exemption"][:200],
                          rent_control_exemption_end=_r["exemption_end_year"], rent_control_confidence=_r["confidence"],
                          rent_control_city_list=_cl)
    # Reviewed changes from the rent-control chat (rent_control_overrides.csv) win over the verification file.
    _ovf = "rent_control_inputs/rent_control_overrides.csv"
    if os.path.exists(_ovf):
        for _r in csv.DictReader(open(_ovf, encoding="utf-8")):
            _l = _fold(_r["block_lot"])
            if _l in lots:
                RC.setdefault(_l, dict(rent_control_exemption="", rent_control_exemption_end="", rent_control_city_list="not on city list"))
                RC[_l].update(rent_controlled_now=_r["rent_controlled_now"], rent_control_confidence=_r["confidence"],
                              rent_control_reason=(_r["reason"] + " Source: " + _r["source"])[:300])
    # User rule (Nov 18, 12:06): a filing on record that hasn't been read doesn't make a building exempt. It is
    # "likely covered until proven otherwise". Overrides the rent-control chat's "likely exempt, filing unread" rows.
    UNREAD_FLIP = []
    for _l, _rc in RC.items():
        _t = ((_rc.get("rent_control_exemption") or "") + " " + (_rc.get("rent_control_reason") or "")).lower()
        if _rc.get("rent_controlled_now") == "no" and _rc.get("rent_control_confidence") == "low" and \
                ("unread" in _t or "filing on fil" in _t):
            _rc.update(rent_controlled_now="yes", rent_control_confidence="low", rent_control_exemption="",
                       rent_control_exemption_end="", rent_control_filing_rule="unread filing: likely covered until read",
                       rent_control_reason=("Exemption filing on record (city's 1987-2022 filings) but not yet read: "
                                            "likely covered until the filing shows otherwise. " + (_rc.get("rent_control_reason") or ""))[:300])
            UNREAD_FLIP.append(_l)
    print("unread filings -> likely covered:", len(UNREAD_FLIP))
    # Exemption filing in the city's 1987-2022 records (2022 OPRA list). User's rule (Nov 18): a filing counts as exempt
    # for at most 30 years after the building was built or converted (N.J.S.A. 2A:42-84.2: 30 years from the certificate
    # of occupancy, or less if the first mortgage is paid off sooner; the claim had to be filed 30+ days before the
    # certificate, which we haven't checked). The end year is a ceiling, not a fixed date.
    # - Lots in the rent-control chat's verification file: its status stands (it adopted the rule on Nov 18).
    # - Other lots: redevelopment-area buildings with 25+ homes built after the plan was adopted are exempt
    #   permanently (Ch. 260), with no end year; otherwise year built (or conversion) + 30.
    #   Year: filing_year_overrides.csv, then the filing list's tax-list year, then the lot's. No year = unchanged.
    _ff = "rent_control_inputs/rent_control_exemption_filings_1987_2022.csv"
    if os.path.exists(_ff):
        _inv = set(RC)                                       # lots the rent-control chat's files cover
        _ovy = {_fold(r["lot_id"]): (r["year"], r["basis"]) for r in csv.DictReader(open("filing_year_overrides.csv", encoding="utf-8"))} \
            if os.path.exists("filing_year_overrides.csv") else {}
        _plan = {r["block_lot"]: (r.get("redevelopment_plan", "").strip(), r.get("plan_adopted", "")[:4])
                 for r in csv.DictReader(open(os.path.join(PARTNER, "partner_lots.csv"), encoding="utf-8"))}
        if os.path.exists("plan_adoption_overrides.csv"):   # adoption years the lot table lacks
            _pao = {r["redevelopment_plan"].strip().upper(): r["plan_adopted"][:4]
                    for r in csv.DictReader(open("plan_adoption_overrides.csv", encoding="utf-8"))}
            _plan = {k: (n, a or _pao.get(n.upper(), "")) for k, (n, a) in _plan.items()}
        _fl = collections.defaultdict(set)
        _fy = {}
        _read = set()
        _say = {}                                       # what a read filing says (rent-control chat, Nov 18)
        for _r in csv.DictReader(open(_ff, encoding="utf-8")):
            if _r["block_lot"] and (_r.get("filing_read") or "").startswith("yes"):
                _read.add(_fold(_r["block_lot"]))
                _say[_fold(_r["block_lot"])] = _r.get("what_it_says") or ""
            if _r["block_lot"]:
                _l = _fold(_r["block_lot"]); _fl[_l].add(_r["filing_address"])
                _fy[_l] = _fy.get(_l) or _r.get("year_built", "")
                _plan.setdefault(_l, (_r.get("redevelopment_plan", "").strip(), ""))
        FILING_RULE = collections.Counter()
        _blank = dict(rent_controlled_now="", rent_control_reason="", rent_control_exemption="", rent_control_exemption_end="",
                      rent_control_confidence="", rent_control_city_list="not compared")
        for _l, _addrs in _fl.items():
            if _l not in lots:
                continue
            _ft = "; ".join(sorted(_addrs))
            if _l in _inv:                                   # the rent-control chat's status stands
                RC[_l]["rent_control_filing"] = _ft
                RC[_l].setdefault("rent_control_filing_rule", "status from the rent-control chat's file (rule applied there)")
                if not RC[_l]["rent_control_filing_rule"]:
                    RC[_l]["rent_control_filing_rule"] = "status from the rent-control chat's file (rule applied there)"
                FILING_RULE["in the rent-control chat's file"] += 1
                continue
            _ov = _ovy.get(_l)
            _y = _ov[0] if _ov else next((y for y in (_fy.get(_l), str(lots[_l].get("year_built") or ""))
                                          if re.match(r"^(1[6-9]|20)\d\d", y or "")), "")
            _u = int(float(lots[_l].get("units") or 0))
            _pn, _pa = _plan.get(_l, ("", ""))
            # No adoption date on file: a read filing decides instead (366 West Side: certified 30-year exemption)
            if _pn and _u >= 25 and _y and (int(_y[:4]) >= int(_pa) if _pa else _l not in _read):
                RC[_l] = dict(_blank, rent_controlled_now="no", rent_control_confidence="medium",
                              rent_control_exemption="Redevelopment area, 25+ homes, built after the plan (Ch. 260): permanent",
                              rent_control_filing=_ft, rent_control_filing_rule="permanent: redevelopment area, 25+ homes",
                              rent_control_reason=(f"New building ({_y[:4]}, {_u} homes) in the {_pn} redevelopment plan area"
                                                   + (f" (adopted {_pa})" if _pa else "") + ": exempt with no end year. "
                                                   "It also has an exemption filing in the city's 1987-2022 records."))
                FILING_RULE["permanent: redevelopment area, 25+ homes"] += 1
                continue
            if _l in _read:                                  # read filing outside the chat's status files: use what it says
                _w = _say.get(_l, "")
                _wl = _w.lower()
                _m = re.search(r"ends (?:about |by )?(\d{4})", _wl)
                if "no exemption" in _wl or "rent controlled" in _wl:
                    _st, _ex, _end, _cf = "yes", "", "", "high"
                elif "4 or fewer units" in _wl:
                    _st, _ex, _end, _cf = "no", _w, "", "medium"
                elif "permanent" in _wl and ("certified" in _wl or "a(5)" in _wl or "a(6)" in _wl or "a(7)" in _wl or "260-6 d" in _wl):
                    _st, _ex, _end, _cf = "no", _w, "", "high"
                elif ("certified" in _wl or "approved" in _wl) and _m and int(_m.group(1)) > 2026:
                    _st, _ex, _end, _cf = "no", _w, _m.group(1), "high"
                else:                                        # claimed, late, or no city certificate: covered until proven
                    _st, _ex, _end, _cf = "yes", "", "", "low"
                RC[_l] = dict(_blank, rent_controlled_now=_st, rent_control_confidence=_cf, rent_control_exemption=_ex[:200],
                              rent_control_exemption_end=_end, rent_control_filing=_ft,
                              rent_control_filing_rule=f"filing read: {_w[:120]}",
                              rent_control_reason=(f"Exemption filing read (city's 1987-2022 filings): {_w}."
                                                   + ("" if _st == "no" else " No city grant of an exemption, so likely covered."
                                                      if _cf == "low" else ""))[:300])
                FILING_RULE[f"read filing: {_st}"] += 1
                continue
            if not _y:
                FILING_RULE["no year built: unchanged"] += 1
                continue
            _end = int(_y[:4]) + 30
            if _end > 2026 and _l not in _read:
                RC[_l] = dict(_blank, rent_controlled_now="yes", rent_control_confidence="low", rent_control_filing=_ft,
                              rent_control_filing_rule="unread filing: likely covered until read",
                              rent_control_reason=(f"Exemption filing on record (city's 1987-2022 filings) but not yet read; "
                                                   f"built {_y[:4]}. Likely covered until the filing shows otherwise (it could "
                                                   f"give a 30-year exemption to {_end} at most)."))
                FILING_RULE["unread, within 30 years: likely covered"] += 1
            elif _end > 2026:
                _how = "converted" if _ov and "convert" in _ov[1] else "built"
                RC[_l] = dict(_blank, rent_controlled_now="no", rent_control_confidence="medium",
                              rent_control_exemption="30-year new-construction exemption (filing in the city's 1987-2022 records)",
                              rent_control_exemption_end=str(_end), rent_control_filing=_ft,
                              rent_control_filing_rule=f"exempt until {_end} at most",
                              rent_control_reason=(f"Exemption filing on record (city's 1987-2022 filings); {_how} {_y[:4]}, so exempt "
                                                   f"until {_end} at most: 30 years from the certificate of occupancy, or less if the "
                                                   "first mortgage is paid off sooner. Whether the claim was filed on time is unchecked."))
                FILING_RULE["exempt until year 30 at most"] += 1
            else:
                FILING_RULE["30 years passed: unchanged"] += 1
        print("exemption filings rule:", dict(FILING_RULE))
    # The rent-control chat's newer-buildings file (71 buildings built 1997+ outside redevelopment areas, with CO dates
    # and exemption requests): its settled yes/no fills lots our status files leave blank or unknown.
    NB = 0
    _nbf = "rent_control_inputs/newer_buildings_outside_plans.csv"
    if os.path.exists(_nbf):
        for _r in csv.DictReader(open(_nbf, encoding="utf-8")):
            _l = _fold(_r["block_lot"])
            if _l in lots and _r["rent_controlled_now"] in ("yes", "no") and \
                    (RC.get(_l, {}).get("rent_controlled_now") or "") in ("", "unknown") and \
                    not RC.get(_l, {}).get("rent_control_city_list", "").startswith("on city list"):
                _m = re.search(r"expires \w+ \d+,? (\d{4})|expiring \w+ (\d{4})", _r["exemption_request"] + " " + _r["reason"])
                _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption=""))
                _rc.update(rent_controlled_now=_r["rent_controlled_now"], rent_control_confidence="medium",
                           rent_control_reason=_r["reason"][:300],
                           rent_control_exemption=(_r["exemption_request"] if _r["rent_controlled_now"] == "no" else "")[:200],
                           rent_control_exemption_end=(next(g for g in _m.groups() if g) if _m else ""))
                NB += 1
    print("newer buildings file applied:", NB)
    # Buildings tenants asked about on SeeClickFix, evaluated from the data on hand (reviewed):
    # tenant_question_status.csv. Fills only lots our files hadn't settled (not checked, or blank).
    TQ = 0
    if os.path.exists("tenant_question_status.csv"):
        for _r in csv.DictReader(open("tenant_question_status.csv", encoding="utf-8")):
            _l = _fold(_r["lot_id"])
            if _l in lots and (RC.get(_l, {}).get("rent_controlled_now") or "") in ("", "unknown") and \
                    not RC.get(_l, {}).get("rent_control_city_list", "").startswith("on city list"):
                _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end=""))
                _rc.update(rent_controlled_now=_r["rent_controlled_now"], rent_control_confidence=_r["confidence"],
                           rent_control_exemption=_r["exemption"], rent_control_reason=_r["reason"][:300])
                _rc.setdefault("rent_control_city_list", "not on city list")
                if not _rc.get("rent_control_city_list") or _rc["rent_control_city_list"] == "not compared":
                    _rc["rent_control_city_list"] = "not on city list"
                TQ += 1
    print("tenant-question buildings evaluated:", TQ)
    # Rent-control exemption cases (RCE-) in the city's EnerGov system, 2023 on (read Nov 24, 2026, no login):
    # rent_control_inputs/energov_rce_cases_*.csv. Complete/Approved = exemption confirmed; void, duplicate, on hold or
    # submitted = not proven, so "likely covered until proven otherwise". The city's list stays definitive.
    RCEN = 0
    for _f in sorted(glob.glob("rent_control_inputs/energov_rce_cases_*.csv")):
        for _r in csv.DictReader(open(_f, encoding="utf-8")):
            _l = _fold(_r["lot_id"])
            if _l not in lots or RC.get(_l, {}).get("rent_control_city_list", "").startswith("on city list"):
                continue
            _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end=""))
            if not _rc.get("rent_control_city_list") or _rc["rent_control_city_list"] == "not compared":
                _rc["rent_control_city_list"] = "not on city list"
            _co = f'; certificate of occupancy {_r["co_date"]}' if _r["co_date"] else ""
            if _r["decision"] == "exempt":
                _rc.update(rent_controlled_now="no", rent_control_confidence="high",
                           rent_control_exemption=f'{_r["case"]}: {_r["status"]} ({_r["basis"]}{_co})'[:200],
                           rent_control_reason=f'City EnerGov exemption case {_r["case"]}, {_r["status"]}: {_r["basis"]}{_co}.'[:300],
                           rent_control_exemption_end="" if "permanent" in _r["basis"] else (_r.get("end_year") or _rc.get("rent_control_exemption_end", "")))
            else:
                _rc.update(rent_controlled_now="yes", rent_control_confidence="low", rent_control_exemption="",
                           rent_control_reason=f'City EnerGov exemption case {_r["case"]} is {_r["status"].lower()}: {_r["basis"]}{_co}. '
                                               f'Not proven, so likely covered until proven otherwise.'[:300])
            RCEN += 1
    print("EnerGov exemption cases applied:", RCEN)
    # New construction (after 1996, outside redevelopment areas) with no 30-year exemption claim found anywhere:
    # not in the 1987-2022 filings archive, not in the city's EnerGov exemption cases (Oct 2023 on). Under 260-6 C the
    # exemption needs a claim, so these count as likely covered; confidence reflects the Jan-Oct 2023 records gap.
    # rent_control_inputs/no_exemption_filing_found_*.csv (Nov 24, 2026). Fills only lots still unsettled or blank.
    NOF = 0
    for _f in sorted(glob.glob("rent_control_inputs/no_exemption_filing_found_*.csv")):
        for _r in csv.DictReader(open(_f, encoding="utf-8")):
            _l = _fold(_r["lot_id"])
            if _l not in lots or RC.get(_l, {}).get("rent_control_city_list", "").startswith("on city list"):
                continue
            if (RC.get(_l, {}).get("rent_controlled_now") or "") not in ("", "unknown"):
                continue
            _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end=""))
            if not _rc.get("rent_control_city_list") or _rc["rent_control_city_list"] == "not compared":
                _rc["rent_control_city_list"] = "not on city list"
            _occ = f' First occupancy {_r["first_occupancy"]}.' if _r["first_occupancy"] else ""
            _rc.update(rent_controlled_now="yes", rent_control_confidence=_r["confidence"], rent_control_exemption="",
                       rent_control_reason=("New construction outside a redevelopment area with no 30-year exemption claim found "
                                            "(1987-2022 filings archive; city EnerGov cases from Oct 2023), so likely covered." +
                                            _occ + " " + _r["timing"][:1].upper() + _r["timing"][1:] + ".")[:300])
            NOF += 1
    print("no-exemption-filing buildings applied:", NOF)
    # Manual statuses for new buildings checked one by one (rent_control_inputs/manual_status_*.csv); unsettled or blank
    # lots only; the city's list stays definitive.
    MAN = 0
    for _f in sorted(glob.glob("rent_control_inputs/manual_status_*.csv")):
        for _r in csv.DictReader(open(_f, encoding="utf-8")):
            _l = _fold(_r["lot_id"])
            if _l not in lots or RC.get(_l, {}).get("rent_control_city_list", "").startswith("on city list"):
                continue
            if (RC.get(_l, {}).get("rent_controlled_now") or "") not in ("", "unknown") and _r.get("replace_earlier") != "yes":
                continue
            _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end=""))
            if not _rc.get("rent_control_city_list") or _rc["rent_control_city_list"] == "not compared":
                _rc["rent_control_city_list"] = "not on city list"
            _rc.update(rent_controlled_now=_r["status"], rent_control_confidence=_r["confidence"],
                       rent_control_exemption=_r["exemption"], rent_control_reason=_r["reason"][:300],
                       rent_control_exemption_end="" if "permanent" in _r["exemption"] else _rc.get("rent_control_exemption_end", ""))
            MAN += 1
    print("manual rent-control statuses applied:", MAN)
    # The city's rent-control list is definitive: a listed building counts as covered, whatever our
    # research or an exemption filing says. The research finding is kept in the reason text.
    # The city's full list (rentcontrol.jcnj.org data file, generated 2026-08-03, 1,732 entries; re-supplied by the):
    # every listed lot (block_lot_corrected) is marked "on city list", not only the lots the rent-control chat compared.
    CITY_FULL = collections.Counter()
    _clf = "city_rent_control_list/city_rent_control_list_2026-08.csv"
    if os.path.exists(_clf):
        for _r in csv.DictReader(open(_clf, encoding="utf-8")):
            _l = _fold(_r["block_lot_corrected"] or _r["block_lot"])
            if _l not in lots:
                _x = _mt.match(_r["address"])
                _l = _x["lot_id"] if _x["method"] in ("exact", "near") else _l
            if _l not in lots:
                CITY_FULL["not matched"] += 1; continue
            _rc = RC.get(_l)
            if _rc and "lot error" in ((_rc.get("rent_control_exemption") or "") + (_rc.get("rent_control_reason") or "")).lower():
                CITY_FULL["lot error (skipped)"] += 1; continue
            _u = int(float(_r["units"] or 0))
            if _rc is None:
                RC[_l] = dict(rent_controlled_now="yes", rent_control_confidence="high", rent_control_exemption="",
                              rent_control_exemption_end="", rent_control_city_list="on city list",
                              rent_control_reason=f"On the city's rent-control list (rentcontrol.jcnj.org, Aug 2026 data"
                                                  + (f", {_u} units listed" if _u else "") + ").")
                CITY_FULL["added"] += 1
            elif not (_rc.get("rent_control_city_list") or "").startswith("on city list"):
                _rc["rent_control_city_list"] = "on city list"; CITY_FULL["marked listed (was " + (_rc.get("rent_controlled_now") or "blank") + ")"] += 1
                if _rc.get("rent_controlled_now") == "yes" and (_rc.get("rent_control_reason") or "").startswith("Presumed"):
                    # covered by the list itself, not only presumed (Dec 2)
                    _rc["rent_control_confidence"] = "high"
                    _rc["rent_control_reason"] = (f"On the city's rent-control list as \"{_r['address']}\"" + (f" (printed with lot {_fold(_r['block_lot'])})" if _r.get("lot_corrected") == "yes" else "")
                                                  + ". Our research also found: " + _rc["rent_control_reason"])[:300]
            else:
                CITY_FULL["already listed"] += 1
    print("city full list:", dict(CITY_FULL))
    CITY_DEF = collections.Counter()
    for _l, _rc in RC.items():
        _lot_err = "lot error" in ((_rc.get("rent_control_exemption") or "") + (_rc.get("rent_control_reason") or "")).lower()
        if _lot_err:
            continue                                     # handled below: the listing moves to the building the entry means
        if _rc.get("rent_control_city_list", "").startswith("on city list") and _rc.get("rent_controlled_now") != "yes":
            CITY_DEF[_rc.get("rent_controlled_now") or "blank"] += 1
            _was = _rc.get("rent_controlled_now") or "not checked"
            _ex = _rc.get("rent_control_exemption") or ""
            _rc.update(rent_controlled_now="yes", rent_control_confidence="low" if _was == "no" else "high",
                       rent_control_reason=(("Conflict: " if _was == "no" else "") + f"On the city's rent-control list, which we treat as definitive. Our research had "
                                            f"'{_was}'" + (f" ({_ex[:80]})" if _ex else "") + ": " + (_rc.get("rent_control_reason") or ""))[:300],
                       rent_control_exemption="", rent_control_exemption_end="")
            if _rc.get("rent_control_filing_rule"):
                _rc["rent_control_filing_rule"] = "on the city's list: covered (list is definitive)"
    # City-list entries printed with the wrong lot number (rent-control chat: "City list lot error"): the listing belongs
    # to the building at the entry's address. That building is listed (and so covered); the mistyped lot is not listed.
    LOT_FIX = []
    for _l, _rc in list(RC.items()):
        if "lot error" not in ((_rc.get("rent_control_exemption") or "") + (_rc.get("rent_control_reason") or "")).lower():
            continue
        _m = (re.search(r'City list entry "([^"]+)" belongs to block/lot ([0-9.]+-[0-9.]+)', _rc.get("rent_control_reason") or "")
              or re.search(r'CITY LOT ERROR: this row is the city\'s entry "([^"]+)", which the city lists under [0-9.]+-[0-9.]+; '
                           r'the building is actually lot ([0-9.]+-[0-9.]+)', _rc.get("rent_control_reason") or ""))   # Dec 2 wording
        if not _m:
            continue
        _addr, _true = _m.group(1), _fold(_m.group(2))
        _cl = re.search(r"which the city lists under ([0-9.]+-[0-9.]+)", _rc.get("rent_control_reason") or "")
        if _true == _l:                                  # the row was matched onto the right building by address (Dec 2)
            _rc.update(rent_controlled_now="yes", rent_control_city_list="on city list (mistyped lot)",
                       rent_control_reason=(f"On the city's rent-control list as \"{_addr}\"" + (f", printed with lot {_cl.group(1)}" if _cl else "")
                                            + "; the city's list is definitive." + (" " + _rc["rent_control_reason"].split("covered", 1)[1].strip(" ().")
                                            if "HUD" in (_rc.get("rent_control_reason") or "") else ""))[:300])
            LOT_FIX.append((_cl.group(1) if _cl else "", _true, "yes")); continue
        _rc["rent_control_city_list"] = f"not on city list (the city's entry for {_addr.title()} has this lot number by mistake)"
        if _true in lots:
            _t = RC.setdefault(_true, dict(rent_control_exemption="", rent_control_exemption_end="", rent_control_reason="",
                                           rent_control_confidence=""))
            _was = _t.get("rent_controlled_now") or "not checked"
            _t["rent_control_city_list"] = "on city list (mistyped lot)"
            if _was != "yes":
                _t.update(rent_controlled_now="yes", rent_control_confidence="high", rent_control_exemption="",
                          rent_control_exemption_end="",
                          rent_control_reason=(f"On the city's rent-control list as \"{_addr}\" (printed with lot {_l}); the city's "
                                               f"list is definitive. Our research had '{_was}': " + (_t.get("rent_control_reason") or ""))[:300])
            LOT_FIX.append((_l, _true, _was))
        # the row describes the city's entry, not this lot ("the tax data on this row describe the wrong lot"), so the
        # mistyped lot gets no status of its own from it.
        if "CITY LOT ERROR" in (_rc.get("rent_control_reason") or ""):
            del RC[_l]
    # Nov 26 rule: only the city's list says a building is covered. A newer building (one that could have claimed an
    # exemption) that is not on the list and has no exemption on file is "unclear", not "likely eligible": the city's filings
    # are incomplete (the 1987-2022 archive has known gaps; Jan-Oct 2023 claims are in neither it nor EnerGov). Older
    # buildings presumed covered (pre-1987 / unknown year, no exemption possible) are left as they are.
    # Exception: a 25+ home building in a redevelopment area built after the plan was adopted is permanently exempt
    # (260-1A(3)); RDP_NEW lists such buildings whose opening year we lack but whose records show they are new.
    RDP_NEW = {"10601-49": ("2853-57 Kennedy Blvd (41 homes) is in the Journal Square 2060 plan (adopted 2010) and is a newer "
                            "building: state housing registration first issued in the 2020s (0906043171), ground-floor fit-out with "
                            "a certificate of occupancy in Jan 2024, and a 2026 city exemption request (RCE-004888-2026, voided). "
                            "Built after the plan, so likely permanently exempt (Chapter 260-1A(3)); opening year not confirmed.")}
    NEWRULE = collections.Counter()
    for _l, _rc in RC.items():
        if (_rc.get("rent_control_city_list") or "").startswith("on city list"): continue
        if _l in RDP_NEW and _rc.get("rent_controlled_now") != "no":
            _rc.update(rent_controlled_now="no", rent_control_confidence="low", rent_control_exemption="redevelopment area (260-1A(3))",
                       rent_control_reason=RDP_NEW[_l] + " Earlier: " + (_rc.get("rent_control_reason") or "")[:200])
            NEWRULE["redevelopment-area exception -> no"] += 1; continue
        if _rc.get("rent_controlled_now") != "yes": continue
        _why = _rc.get("rent_control_reason") or ""
        if _why.startswith("Presumed covered") or _why.startswith("City Bureau"): continue   # a city reply confirming coverage stays yes
        _rc.update(rent_controlled_now="unknown", rent_control_confidence="low",
                   rent_control_reason=("Unclear: not on the city's rent-control list and no exemption on file, but the city's "
                                        "exemption records are incomplete (1987-2022 archive gaps; Jan-Oct 2023 in no record), so "
                                        "an exemption cannot be ruled out. Earlier finding: " + _why)[:900])
        NEWRULE["newer building, no exemption on file -> unclear"] += 1
    # a newer building (built 1996 or later, so a 30-year exemption could still run) that is not on the
    # city's list and has no exemption claim on file is "likely not covered" (no, low confidence), consistent with the city's
    # list being the only thing that makes a building "yes". Hand-reviewed unclear cases (converted buildings, pending or
    # voided exemption requests, specific notes) stay unclear; so do older buildings (1987-1995 exemptions would have ended).
    _nc = re.compile(r"no (30-year )?exemption (claim )?(found|on file)|no claim found", re.I)
    for _l, _rc in RC.items():
        if (_rc.get("rent_control_city_list") or "").startswith("on city list"): continue
        if _rc.get("rent_controlled_now") != "unknown" or not _nc.search(_rc.get("rent_control_reason") or ""): continue
        # An exemption request that exists but is on hold, void, duplicate, pending or denied, or an unread filing, is not
        # "no claim": those buildings stay unclear.
        if re.search(r"void|duplicate|on hold|on-hold|submitted|pending|denied|not yet read|unread|conver", _rc.get("rent_control_reason") or "", re.I):
            NEWRULE["claim exists but not proven -> stays unclear"] += 1; continue
        _y = str((lots.get(_l) or {}).get("year_built") or "")[:4]
        if not (_y.isdigit() and int(_y) >= 1996): continue
        # A state inspection more than a year before the recorded year built means the building was operating earlier, so
        # the year is probably a renovation, PILOT or hearing year: not a reliable sign of a newer building. Stays unclear,
        # unless the year comes from our own research (certificates of occupancy, EnerGov).
        _ins = [int(m) for m in re.findall(r"(?:^|\| )(\d{4})-\d\d-\d\d:", (DCA.get(_l) or {}).get("dca_inspection_history") or "")]
        if _ins and min(_ins) < int(_y) - 1 and "research:" not in str((lots.get(_l) or {}).get("year_source") or ""):
            NEWRULE["year built doubtful (earlier state inspections) -> stays unclear"] += 1; continue
        _rc.update(rent_controlled_now="no", rent_control_confidence="low", rent_control_exemption="",
                   rent_control_reason=(f"Likely not covered: built {_y}, not on the city's rent-control list, and no exemption claim "
                                        "found (the city's list is the only thing that makes a newer building covered). Low "
                                        "confidence: the city's records have gaps (Jan-Oct 2023). Earlier note: "
                                        + (_rc.get("rent_control_reason") or ""))[:900])
        NEWRULE["newer building (1996+), no claim, not on city list -> likely not covered"] += 1
    print("Nov 26 rule:", dict(NEWRULE))
    print("city list definitive, changed to yes:", dict(CITY_DEF), "| mistyped lots moved:", len(LOT_FIX),
          [x for x in LOT_FIX if x[2] != "yes"])
    print("lots with a rent-control check:", len(RC), dict(collections.Counter(v["rent_controlled_now"] for v in RC.values())),
          dict(collections.Counter((v["rent_control_city_list"], v["rent_controlled_now"]) for v in RC.values())))
    # Dec 1 audit: fixes to statuses added Nov 26-28. Runs after the rules above, before public housing.
    AUD = collections.Counter()
    _SUBX = re.compile(r"HUD Section 8")
    def _preempt(_l, _L):
        s = SUB.get(_l) or {}
        why = []
        if s.get("njhmfa_regulated") == "yes": why.append("NJHMFA-regulated")
        if s.get("federal_rent_preemption") in ("yes", "likely"): why.append("FHA-insured / HUD-held mortgage")
        if (s.get("hud_assisted_units") or "0") not in ("", "0") and _SUBX.search(s.get("subsidy_programs") or ""):
            why.append(f"HUD project-based Section 8 contract ({s['hud_assisted_units']} assisted homes)")
        if re.search(r"HMFA", str(_L.get("affordable_program") or "")): why.append("financed by NJHMFA (state affordable-housing guide)")
        if (_L.get("owner") or "") in _SCAT and _l not in _SCATL:
            why.append(f"same owner as {_SCAT[_L['owner']]}, whose HUD Section 8 contract covers more homes than that lot holds, "
                       "so it spans this owner's other lots")
        if re.search(r"SALEM[- ]LAFAYETTE", _L.get("owner") or "", re.I):
            why.append("part of Salem-Lafayette Apartments, whose HUD Section 8 contracts cover the complex's scattered lots "
                       "(assisted homes on the contract match the homes on these lots)")
        return why
    # Scattered-site HUD complexes: an owner whose Section 8 contract lists more assisted homes than the contract's lot holds
    # (e.g. Van Wagenen I: 231 assisted homes, 21 on the lot named; Lexington Manor: 148 vs 34).
    _SCAT, _SCATL = {}, set()
    for _l2, _s2 in SUB.items():
        _L2 = lots.get(_l2) or {}
        try: _ha, _u2 = int(float(_s2.get("hud_assisted_units") or 0)), int(float(_L2.get("units") or 0))
        except Exception: continue
        if "HUD Section 8" in (_s2.get("subsidy_programs") or "") and _ha > _u2 + 2 and _L2.get("owner"):
            _SCAT[_L2["owner"]] = f"{_L2.get('address','').title()} ({_ha} assisted homes on a {_u2}-home lot)"; _SCATL.add(_l2)
    # (1) Subsidized buildings not on the city's list: state or federal rules set the rents, as for the other HUD / NJHMFA
    # buildings already marked not covered. The older-building step had only caught "yes" flags.
    for _l, _rc in RC.items():
        if (_rc.get("rent_control_city_list") or "").startswith("on city list"): continue
        if _rc.get("rent_controlled_now") not in ("yes", "unknown"): continue
        _w = _preempt(_l, lots.get(_l) or {})
        if not _w: continue
        _rc.update(rent_controlled_now="no", rent_control_confidence="medium",
                   rent_control_exemption="NJHMFA / HUD-regulated (rents set by the state or HUD)", rent_control_exemption_end="",
                   rent_control_reason=("Not covered: " + "; ".join(_w) + ". State or federal rules govern the rents, so local rent "
                                        "control does not apply. Earlier: " + (_rc.get("rent_control_reason") or ""))[:900])
        AUD["subsidized -> no"] += 1
    # (1b) Presumed covered needs a build year before 1987 (no year anywhere = unclear; 1987-1995 buildings
    # stay unclear). Older "presumed covered" rows from the first check set carried "pre-1987/unknown year".
    for _l, _rc in RC.items():
        if (_rc.get("rent_control_city_list") or "").startswith("on city list") or _rc.get("rent_controlled_now") != "yes": continue
        if not str(_rc.get("rent_control_reason") or "").startswith("Presumed covered"): continue
        if str(_rc.get("rent_control_reason") or "").startswith("Presumed covered (state registration"): continue   # dated by registration number (Dec 1 research)
        _L = lots.get(_l) or {}; _y = str(_L.get("year_built") or "")[:4]
        _b = re.search(r"(1[6-9]|20)\d\d", str(_L.get("bhi_built") or ""))
        _yy = int(_y) if _y.isdigit() and int(_y) > 1700 else (int(_b.group(0)) if _b else None)
        if _yy is not None and _yy < 1987: continue
        _txt = ("no build year in the tax record or the state registry, so the 1987 cutoff cannot be applied" if _yy is None else
                f"built {_yy} ({'tax record' if _y.isdigit() else 'state registry'}), after the 1987 cutoff, so a new-construction exemption was possible")
        _rc.update(rent_controlled_now="unknown", rent_control_confidence="low",
                   rent_control_reason=("Unclear: not on the city's list, no exemption claim on file, and " + _txt + ". Earlier: "
                                        + (_rc.get("rent_control_reason") or ""))[:900])
        AUD["presumed covered without a pre-1987 year -> unclear"] += 1
    # (2) Not apartments: hotels and buildings not built yet come off the tab (as 1 Exchange Pl, a hotel, already is).
    NOT_APTS = {"10603-6": "Ramada hotel (city permits: 'existing hotel / Ramada Inn', 2006; rooftop permits on the Ramada Hotel, 2024)",
                "7801-9": "tax list shows a proposed building (PRO. 4S-12U), not built", "7801-10": "tax list shows a proposed building (PRO. 4S-12U), not built",
                "20704-1": "100 Water Street project: first 125-home phase under construction, due 2027; the tax list's common-area lot is a condo association formed ahead of construction (population-model chat, Dec 1)"}
    for _l in NOT_APTS:
        if _l in RC and not (RC[_l].get("rent_control_city_list") or "").startswith("on city list"):
            del RC[_l]; AUD["off the tab (hotel / not built)"] += 1
    # (3) Student housing: a college dormitory is not an ordinary rental.
    for _l, _txt in {"14801-18": "St. Peter's University building with a dormitory (tax list: 5 homes and dorm)"}.items():
        if _l in RC and RC[_l].get("rent_controlled_now") == "yes" and not (RC[_l].get("rent_control_city_list") or "").startswith("on city list"):
            RC[_l].update(rent_controlled_now="unknown", rent_control_confidence="low", rent_control_exemption="",
                          rent_control_reason=("Unclear: " + _txt + "; check whether any apartments are rented as ordinary homes. Earlier: "
                                               + (RC[_l].get("rent_control_reason") or ""))[:900])
            AUD["student housing -> unclear"] += 1
    # (4) Condominiums and co-ops: unclear. Rented condo units may or may not be covered, and the association
    # lot says nothing about which units are rented. Kept as they are: the city's list (definitive), a city Bureau reply, and
    # documented exemptions (redevelopment area, 30-year exemption, NJHMFA / HUD). Condos with no status get one.
    _CRX = re.compile(r"CONDO|COMDO|\bCOND\b|\bCOA\b|HORIZONTAL|\bCO-?OP\b|COOPERATIVE|HOMEOWNERS?|UNIT OWNERS?|OWNERS ASS", re.I)
    _OVR = {o["lot_id"] for o in csv.DictReader(open(OVERRIDES, encoding="utf-8"))} if os.path.exists(OVERRIDES) else set()
    _NB = re.compile(r"^\s*(PRO?P?\.|PROP|PR\b|FOUNDATION|VACANT|PAVED|PARKING|MISC)", re.I)
    CONDO_LOTS = {"12608-6": "Residences at Dixon Mills (condominium)", "14301-5": "83 Montgomery St (condominium units sold individually)",
                  "26102-14": "Society Hill at Droyers Point (homeowners' association)"}
    def _is_condo(_l, _L):
        if _l in CONDO_LOTS: return CONDO_LOTS[_l]
        if _l in _OVR: return ""                                   # researched owner (e.g. 70 Greene St, an Equity rental)
        o, b = _L.get("owner") or "", str(_L.get("building") or "")
        if _L.get("owner_type") == "condo/association" or _CRX.search(o): return "the owner name is a condominium / association"
        if _CRX.search(str(_L.get("bhi_owner") or "")): return "the state housing registry names a condominium association"
        if b.upper().startswith("COMMON AREA") and re.search(r"\bASSO", o, re.I) and not re.search(r"\b(LP|LLC|L P|UR|URBAN)\b", o):
            return "the tax list shows a common-area lot owned by an association"
        return ""
    _KEEP = re.compile(r"redevelopment|30-year|260-1A\(3\)|260-6|NJHMFA|HUD|public housing|condominium conversion|"
                       r"260-1 ?A\((5|7)\)|conversion from", re.I)   # A(5)/A(7) added Dec 1: 154-158 Newark Ave's city certificate
    def _same_addr(k, addr):                                       # unit billed to the building itself = its resident
        _ORD = {"FIRST": "1ST", "SECOND": "2ND", "THIRD": "3RD", "FOURTH": "4TH", "FIFTH": "5TH", "SIXTH": "6TH", "SEVENTH": "7TH",
                "EIGHTH": "8TH", "NINTH": "9TH", "TENTH": "10TH", "ELEVENTH": "11TH", "TWELFTH": "12TH", "THIRTEENTH": "13TH",
                "FOURTEENTH": "14TH", "FIFTEENTH": "15TH", "SIXTEENTH": "16TH", "EIGHTEENTH": "18TH"}
        _n = lambda t: " ".join(_ORD.get(w, w) for w in t.upper().replace("ST.PAULS", "ST PAULS").replace(".", ". ").split())
        _pre = r"(?:SAINT\s+|ST\.\s*|ST\s+(?=PAUL|JOHN|MARK)|MT\.?\s+|[EWNS]\.?\s+|M\.\s*L\.\s*|MC\s+)?"
        km = re.match(r"\s*(\d+)[A-Z]?(?:-(\d+))?\s+" + _pre + r"([A-Z0-9]+)", _n(k))
        am = re.match(r"\s*(\d+)[A-Z]?(?:-(\d+))?\s+" + _pre + r"([A-Z0-9]+)", _n(addr))
        if not km or not am: return False
        lo, hi = int(am.group(1)), int(am.group(2) or am.group(1))
        if hi < lo: hi = lo + 20
        return lo - 2 <= int(km.group(1)) <= hi + 2 and (km.group(3)[:4] == am.group(3)[:4])
    # Unit tax records: billing address per condo unit (lot records with a qualifier)
    _UNITS = collections.defaultdict(list); _KLOTS = collections.defaultdict(set)
    for _r in csv.DictReader(open(MAIL, encoding="utf-8")):
        if _r["qualifier"] and _r["mailing_key_full"]:
            _UNITS[_r["lot_id"]].append(_r["mailing_key_full"]); _KLOTS[_r["mailing_key_full"]].add(_r["lot_id"])
    _SVC = {k for k, v in _KLOTS.items() if len(v) > 3}            # bills units in 4+ buildings: tax service, bank or manager
    for _r in csv.DictReader(open(MAIL, encoding="utf-8")):
        if _r["qualifier"] and SERVICE_WORDS.search(_r["raw_street"] or ""): _SVC.add(_r["mailing_key_full"])
    _TQL = {_fold(_r["lot_id"]) for _r in csv.DictReader(open("tenant_question_status.csv", encoding="utf-8"))} if os.path.exists("tenant_question_status.csv") else set()
    for _l, _L in lots.items():
        _why = _is_condo(_l, _L)
        if not _why: continue
        if (_L.get("public_housing") or "").strip() or "HOUSING AUTHORITY" in (_L.get("owner") or ""): continue
        try: _u = int(float(_L.get("units") or 0))
        except Exception: _u = 0
        if _u < 5 or _NB.search(str(_L.get("building") or "")): continue
        _rc = RC.get(_l)
        if _rc and (_rc.get("rent_control_city_list") or "").startswith("on city list"): continue
        if _l in NOT_APTS: continue
        if _rc and (str(_rc.get("rent_control_reason") or "").startswith("City Bureau") or _KEEP.search(_rc.get("rent_control_exemption") or "")
                    or (_rc.get("rent_control_confidence") == "high" and _rc.get("rent_controlled_now") in ("yes", "no"))):
            AUD["condo kept (city reply or documented exemption)"] += 1; continue
        
        _was = (_rc or {}).get("rent_controlled_now") or "not checked"
        _earl = (f" Earlier status: {_was}. " + (str((_rc or {}).get('rent_control_reason') or ''))[:300]) if _was != "not checked" else ""
        _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end="", rent_control_filing=""))
        # Who holds the units: Chapter 260 covers a "dwelling" (a building with housing spaces rented to
        # tenants) and exempts dwellings of four or fewer housing spaces (260-1A(1)); the city's Bureau replies treat
        # individually owned condominium units as not subject, while Portside Towers, a condominium on paper whose units one
        # company rents out, was ruled subject (Rent Leveling Board, 2023). The tax list bills each unit separately: units
        # billed to many different addresses are individually owned; 5+ units billed to one address (not a tax service,
        # bank or manager that bills units in other buildings too) point to one owner renting them out.
        _us = _UNITS.get(_l, [])
        _own = lambda k: _same_addr(k.split("|")[0], _L.get("address") or "")
        _top = collections.Counter(k for k in _us if k and k not in _SVC and not _own(k)).most_common(1)
        _k, _kc = _top[0] if _top else ("", 0)
        if len(_us) < max(5, int(0.8 * _u)):
            # condos marked unclear are shown as likely not covered (low confidence)
            _rc.update(rent_controlled_now="no", rent_control_confidence="low", rent_control_exemption="condominium (likely individually owned units, 260-1A(1))", rent_control_exemption_end="",
                       rent_control_reason=(f"Likely not covered (condominium or co-op): {_why}. Not on the city's list. The tax list has unit records "
                                            f"for {len(_us)} of {_u} homes, so who holds the units cannot be confirmed; individually owned condo units "
                                            "are exempt (city Bureau replies), but an owner of 5+ units here would be covered." + _earl)[:900])
            AUD["condo -> unclear (unit owners not on file)"] += 1
        elif _kc >= 5 and _kc >= 0.5 * len(_us):              # one address holds most units
            _rc.update(rent_controlled_now="no", rent_control_confidence="low", rent_control_exemption="condominium (likely individually owned units, 260-1A(1))", rent_control_exemption_end="",
                       rent_control_reason=(f"Likely not covered (condominium; possible rental condominium): {_why}, but {_kc} of its {len(_us)} units are billed to one "
                                            f"address ({_k.split('|')[0].title()}), which points to one owner renting units out, as at Portside "
                                            "Towers (a condominium on paper, ruled subject to rent control in 2023). Check who owns those units. "
                                            "Not on the city's list." + _earl)[:900])
            AUD["condo -> possible rental condo (unclear)"] += 1
        else:
            _rc.update(rent_controlled_now="no", rent_control_confidence="medium", rent_control_exemption="individually owned condominium units (260-1A(1))",
                       rent_control_exemption_end="",
                       rent_control_reason=(f"Not covered (individually owned condominium): {_why}; its {len(_us)} units are billed to "
                                            f"{len(set(_us))} different addresses and most belong to separate owners. Each owner's rented unit is a dwelling of four or fewer housing spaces, exempt under "
                                            "Chapter 260-1A(1), as the city's Bureau replies say for individually owned condos. An owner who "
                                            "rents out 5 or more units here would be covered"
                                            + (f": {_kc} units are billed to one address ({_k.split('|')[0].title()}), so that owner's units may be"
                                               if _kc >= 5 else "") + ". Not on the city's list." + _earl)[:900])
            AUD["condo -> individually owned (no)"] += 1
            if _l in _TQL: AUD["individually owned condo kept on the tab (a tenant asked)"] += 1; continue
            del RC[_l]; AUD["individually owned condo taken off the tab"] += 1   # off the Rent control tab
    print("Dec 1 audit fixes:", dict(AUD))
    # all public housing is not covered, even where the city's list carries it (rents are set by HUD and the
    # housing authority). Runs last so no earlier rule can change it. Lots of under 5 homes are left off, as everywhere else.
    PH = 0
    for _l, _L in lots.items():
        if not (_L.get("public_housing") or "").strip() or int(float(_L.get("units") or 0)) < 5:
            if _l in RC and (_L.get("public_housing") or "").strip() and not (RC[_l].get("rent_control_city_list") or "").startswith("on city list"):
                del RC[_l]                                   # under 5 homes: off the tab, like every other small building
            continue
        _rc = RC.setdefault(_l, dict(rent_control_city_list="not on city list", rent_control_exemption_end="", rent_control_filing=""))
        _was = _rc.get("rent_controlled_now") or "not checked"
        _rc.update(rent_controlled_now="no", rent_control_confidence="high", rent_control_exemption="public housing (rents set by HUD / housing authority)",
                   rent_control_exemption_end="",
                   rent_control_reason=("Public housing: " + _L["public_housing"][:170] + ". Not covered: rents are set by HUD and the housing authority."
                                        + (" The city's list also carries this lot." if (_rc.get("rent_control_city_list") or "").startswith("on city list") else "")
                                        + (f" Earlier status: {_was}." if _was not in ("no", "not checked") else ""))[:300])
        PH += 1
    print("public housing lots marked not covered:", PH)


# ---------------------------------------------------------------- managers (who runs the building; separate from ownership)
def _manager_of(L):
    if L.get("mailing_key") in manager_office:
        return manager_office[L["mailing_key"]][0], "management office on the tax bill"
    for r in BHI_O.get(L["lot_id"], []):
        a_ = (r["agent_name"] or "").strip()
        if a_ and MGR_WORDS.search(a_.upper()) and _bn(a_) != _bn(r["owner_name"]) and _bn(a_) != _bn(L["owner"]):
            return a_.upper(), "BHI authorized agent"
    if L.get("care_of") and MGR_WORDS.search(L["care_of"].upper()):
        return L["care_of"].upper(), "care-of on the tax bill"
    return "", ""


mg = collections.defaultdict(list)
for L in lots.values():
    m, src = _manager_of(L)
    L["manager"], L["manager_source"] = m, src
    if m:
        mg[re.sub(r"[^A-Z0-9 ]", "", m).strip()].append(L)
mrows = []
for m, Ls in mg.items():
    if len(Ls) < 2:
        continue
    u = sum(int(L["units"] or 0) for L in Ls)
    reps = sum(rep[L["lot_id"]]["reports"] for L in Ls)
    mrows.append(dict(manager=m, lots=len(Ls), units=u, owners=len({L["owner"] for L in Ls}),
                      portfolios=len({pid_of.get(L["lot_id"], "") for L in Ls}),
                      wards="".join(sorted({L.get("ward") or "" for L in Ls})), reports=reps,
                      unresolved=sum(rep[L["lot_id"]]["unresolved"] for L in Ls),
                      reports_per_100_units=round(100 * reps / u, 2) if u else "",
                      sources="; ".join(f"{k} {v}" for k, v in collections.Counter(L["manager_source"] for L in Ls).most_common()),
                      sample_addresses="; ".join(L["address"] for L in Ls[:5])))
mrows.sort(key=lambda r: -r["units"])
with open("jc_managers.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(mrows[0])); w.writeheader(); w.writerows(mrows)
_rows = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
with open("jc_lot_portfolios.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(_rows[0]) + ["manager", "manager_source", "bhi_owner_portfolio"] + DCA_COLS + CITY_COLS
                       + SUB_COLS + RC_COLS); w.writeheader()
    for r in _rows:
        L = lots[r["lot_id"]]; r["manager"], r["manager_source"] = L["manager"], L["manager_source"]
        r["bhi_owner_portfolio"] = L.get("bhi_owner_portfolio", "")
        for D_ in (DCA, CITY, SUB, RC):
            r.update(D_.get(r["lot_id"], {}))
        w.writerow(r)
print(f"management offices: {len(manager_office)} ({sum(1 for v in manager_office.values() if v[1] == 'rule')} by rule) | "
      f"lots with a manager: {sum(1 for L in lots.values() if L['manager'])} | managers (2+ lots): {len(mrows)}")
