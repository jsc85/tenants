"""Builds the copy of the source files that can go in a public repository. Nothing is copied unless it is listed here.
Companies and public bodies are named; private people are not. Documents that can only name people (scans, OCR text, contact
lists, resident reports' wording, working notes, link evidence) are left out. Usage: python make_public_source.py OUTDIR"""
import collections, csv, glob, os, re, shutil, sys
PARTNER_WORD = open(".partner_word").read().strip()      # a project name kept out of shared copies
csv.field_size_limit(10**9)
OUT = sys.argv[1]; S = "out/source_data_2026-11-25/"; H = "out/handover/"
rd = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")))
PRIV = "private individual"
CO = re.compile(r"\b(L\.?\s?L\.?\s?C|INC|CORP|CORPORATION|INCORPORATED|LP|LLP|L\.?\s?T\.?\s?D|COMPANY|REALTY|REALITY|HOLDINGS?|ASSOC\w*|PROPERT\w+|PROPS?|EQUIT\w+|PARTNERS\w*|PTNRS|GRP|MANAGEMENT|MGMT|"
                r"DEVELOP\w*|REDEVELOP\w*|URBAN RENEWAL|INVEST\w*|FUND|FUNDING|FUNDS|BANKING|BANCORP|FSB|MORTGAGE\w*|FINANC\w+|LENDING|LOANS?|AUTHORITY|CITY OF|JERSEY CITY|COUNTY|STATE OF|TOWNSHIP|BOARD OF|"
                r"DEPARTMENT|DEPT|AGENCY|CATHEDRAL|MOSQUE|CONGREGATION|MINISTR\w+|DIOCESE|ARCHDIOCESE|UNIVERSITY|HOSPITAL|FOUNDATION|CONDO|CONDOS|CONDOMINIUMS?|COOPERATIVE|"
                r"CO-?OP|HOUSING|APARTMENTS?|APTS?|ENTERPRISES?|VENTURES?|INDUSTR\w+|INSURANCE|SAVINGS|USA|UNITED STATES|RAIL\w*|TRANSIT|UTILIT\w+|ELECTRIC|REAL ESTATE)\b", re.I)
WEAK = re.compile(r"\b(BANK|CHURCH|TEMPLE|PARISH|HOMES|SCHOOL|TOWERS?|CENTER|PLAZA|GAS|NATIONAL|FEDERAL|SERVICES?|TITLE|ACADEMY|COLLEGE|SOCIETY|MEDICAL|CAPITAL|CREDIT|GROUP|CONSTRUCTION|BUILDERS|ESTATES|UR|AUTH|L P|TRUST)\b", re.I)
PERSONAL = re.compile(r"\b(ESTATE OF|EST OF|EXR|EXRX|EXTRX?|ADMR?|ADMX|ADMRX|GDN|DEC'?D|LIVING TRUST|FAMILY TRUST|FAM TR|REV\w* TR\w*|IRREV\w*|ETAL|ET AL|ET UX|H/W|HUSB\w*|WIFE|TRUSTEE OF|MR|MRS|JR|SR|HEIRS|UNKNOWN|JOHN DOE|JANE DOE|DBA|AKA|FKA|T/A|FBO|IRA|CUSTODIAN|SHERIFF|SEP PROP|GST)\b", re.I)
CARE = re.compile(r"\s*(?:C[/\\]O|%|ATTN:?|\bBY:?\s).*$", re.I)


LEGAL = re.compile(r"\b(L\.?\s?L\.?\s?C|INC|CORP|CORPORATION|LP|LLP|L\.?\s?T\.?\s?D|COMPANY|LIABILITY)\b", re.I)
SURE = re.compile(r"CONDOM|CONDO\.? ?ASS|ASSOC|REALTY|PROPERT|MANAGEMENT|HOLDING|PARTNERS|URBAN RENEWAL|DEVELOP|AUTHORITY|DEPT|DEPARTMENT|UNIVERSITY|COLLEGE|CITY OF|JERSEY|STATE|CHURCH|AGENCY|INVEST|MORTGAGE|BANK (&|OF)", re.I)
FIRST_SET = set()
NAMED = set(); FIRST = collections.Counter()


def company(s):
    s = CARE.sub("", (s or "")).strip(" ,;&")
    if not s or PERSONAL.search(s): return ""
    if re.match(r"[A-Z'. -]+, ?[A-Z]", s, re.I) and not LEGAL.search(s) and not SURE.search(s): return ""     # tax list style: SURNAME, GIVEN
    if re.search(r"\b(LOAN|CONDO|BANK)\b", s, re.I) and not SURE.search(s) and not re.search(r"\d|CONDO(S| ASS| A|$)|BANK OF|LOAN TRUST|HOME|MORTGAGE|SAVINGS|FEDERAL|NATIONAL|TRUST|LOAN (ASS|CO|SER)|[A-Z]+ BANK( |$)", s, re.I): return ""
    if re.search(r"\bTR(UST)?\b", s, re.I) and not LEGAL.search(s) and not re.search(r"\b(BANK|MORTGAGE|FUND\w*|CAPITAL|SERIES|MASTER|NATIONAL|LOAN|ASSET|CONDO\w*)\b", s, re.I): return ""   # usually a family trust
    if NAMED and not LEGAL.search(s) and not re.match(r"(ST|SAINT|JOHN HANCOCK)\b", s, re.I) and not re.search(r"CONDO|CHURCH|ROMAN", s, re.I) and (has_person(s) or len(FIRST_SET & set(re.findall(r"[A-Z]{3,}", s.upper()))) and not re.search(r"\d", s)): return ""
    if CO.search(s):                                # "SMITH JOHN & ABC LLC" names a person too
        seg = [x for x in re.split(r"[&/,]", s) if x.strip()]
        if NAMED and len(seg) > 1 and any(not CO.search(x) and has_person(x) for x in seg): return ""
        return s
    # words that are also surnames or initials count only when nothing else looks like a person
    if WEAK.search(s) and not any(FIRST[w] >= 5 for w in re.findall(r"[A-Z]{3,}", s.upper())): return s
    return ""


def name(s):                                      # one or more names separated by semicolons
    parts = [p.strip() for p in (s or "").split(";") if p.strip()]
    return "; ".join(dict.fromkeys(company(p) or PRIV for p in parts))


# ---- everyone who must not be named: individual owners, officers and county parties


def learn(s):
    if not s or CO.search(s) or WEAK.search(s): return
    t = re.findall(r"[A-Z]{3,}", s.upper())
    if 2 <= len(t) <= 5: NAMED.update({(t[0], t[1]), (t[1], t[0])}); FIRST[t[1]] += 1


for r in rd("jc_lot_portfolios.csv"): learn(r["owner"]); learn(r.get("owner_raw"))
for r in rd("dca_officers.csv"): learn(r["name"])
for r in rd(S + "state_registry/bhi_owners_jc.csv"): learn(r["owner_name"]); learn(r["agent_name"])
for r in rd(S + "county_register/county_records.csv"): learn(r["from_name"]); learn(r["to_name"])
FIRST_SET |= {f for f, n in FIRST.items() if n >= 150 and len(f) >= 4} - set("PARK NEWPORT JOURNAL SQUARE REALTY BANK TRUST UNION".split())
WORDS = set("THE AND FOR STREET AVENUE AVE PLACE ROAD DRIVE COURT TERRACE PARK BLVD BOULEVARD KENNEDY JERSEY CITY NORTH SOUTH EAST WEST NEW OLD UNIT LOT BLOCK HOUSE HOMES BUILDING FAMILY LAND GRAND OCEAN BERGEN MONTGOMERY WASHINGTON NEWARK GARDEN COMMUNIPAW JACKSON MARTIN LUTHER KING SUMMIT CENTRAL PALISADE TONNELLE MANHATTAN HUDSON RIVER".split())
NAMED = {p for p in NAMED if not (p[0] in WORDS or p[1] in WORDS)}


def has_person(s):
    t = re.findall(r"[A-Z]+", (s or "").upper())
    for i in range(len(t) - 1):
        if (t[i], t[i + 1]) in NAMED: return True
        if i + 2 < len(t) and len(t[i + 1]) == 1 and (t[i], t[i + 2]) in NAMED: return True
    return bool(re.search(r"[\w.+-]+@[\w-]+\.\w+|\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b", s or ""))


PLACE = re.compile(r"address|street|^loc$|^addr|neighborhood|plan|zone|^development$|project|property_name|aka|ultra_name|type|city_name|place|assembl", re.I)   # streets and sites are named after people
stats = collections.Counter()


def table(src, dst, names=(), drop=(), keep=None, rows=None, where=None):
    R = rows if rows is not None else rd(src)
    if where: R = [r for r in R if where(r)]
    if not R: return
    cols = [c for c in (keep or list(R[0])) if c and c not in drop]
    os.makedirs(os.path.dirname(f"{OUT}/{dst}"), exist_ok=True); n = 0
    with open(f"{OUT}/{dst}", "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h); w.writerow(cols)
        for r in R:
            o = []
            for c in cols:
                v = r.get(c) or ""
                if "group" in c and c in names: v = re.sub(r"\s*\([^)]*\)?", "", v)      # the brackets often name a person
                if c in names: v = name(v)
                elif c == "AddressDisplay": v = address(v)
                elif not PLACE.search(c) and re.search(r"[A-Za-z]{3}\W+\w", v) and not v.startswith("http") and has_person(re.sub(r"Address:.*", "", v)): v = "[removed]"; n += 1
                o.append(v)
            w.writerow(o)
    stats[dst] = n; print(f"{dst}: {len(R):,} rows, {os.path.getsize(f'{OUT}/{dst}')/1e6:.1f} MB, {n} text cells removed")


STREET = re.compile(r"\b(AVENUE|AVE?|STREET|ST|BOULEVARD|BLVD|BVD|DRIVE|DR|PLACE|PL|COURT|CT|ROAD|RD|LANE|LN|TERRACE|TERR?|PLAZA|PLZ|WAY|SQUARE|SQ|LOOP|HWY|PARKWAY|PKWY|PKY|WALK|BROADWAY|MALL)\b\.?", re.I)
ADDRWORDS = set(w for r in rd(S + "partner_lot_tables/lots.csv") for w in re.findall(r"[A-Z]+", r["address"].upper())) | set("""JERSEY CITY NEW APT APARTMENT UNIT SUITE STE FLOOR FLR FL ROOM RM BLDG BUILDING BLD REAR BASEMENT BSMT
AKA LOT BLOCK STORE RETAIL SPACE GROUND LOBBY LOUNGE ROOF COMMERCIAL OFFICE PENTHOUSE TOWER LEFT RIGHT FRONT BACK YARD ENTIRE VACANT HOUSE GARAGE PARKING NORTH SOUTH EAST WEST TH ND RD ST NJ USA COMMON AREA HALLWAY COLUMBUS CHRISTOPHER PARKWAY HIGH LOW RISE CONDO AND THE OF""".split())


def address(v):
    """The city's address field is typed freely and sometimes carries a tenant's or owner's name after the street: keep the street and unit only."""
    m = [x for x in STREET.finditer(v) if x.start() > 3]
    tail = v[m[-1].end():] if m else v
    if all(w in ADDRWORDS for w in re.findall(r"[A-Z]{3,}", tail.upper())): return v
    if m: return v[:m[-1].end()].strip() + " JERSEY CITY NJ"
    return (re.match(r"\s*[\d-]+\w?\s+\S+", v) or [""])[0].strip()


D = "data/"
table(S + "city_cases_energov/city_records.csv", D + "city_records.csv", drop=("Description", "ProjectName", "CaseId", "our_note", "addresses_searched"))
table(S + "city_cases_energov/city_code_cases_by_lot.csv", D + "city_code_cases_by_lot.csv")
table(S + "city_cases_energov/city_lots_searched.csv", D + "city_lots_searched.csv")
table(S + "state_inspection_pages/state_inspection_records.csv", D + "state_inspection_records.csv", where=lambda r: r["record_type"] != "contacts",
      names=("ultra_owner",), drop=("address1_composite", "ultra_bhipropertycontactsid", "ultra_contacttype", "ultra_propertycontact", "transactioncurrencyid"))
table(S + "state_registry/bhi_owners_jc.csv", D + "state_registry_owners.csv", names=("owner_name", "agent_name"), drop=("owner_address", "agent_address", "property_interest", "match"))
table(S + "state_registry/bhi_registry_jc.csv", D + "state_registry.csv", drop=("property_name", "match"))
# county: only records in which every party is a company or public body
table(S + "county_register/county_records.csv", D + "county_records_companies.csv", names=("from_name", "to_name"), drop=("comments", "names_searched", "other_searches"),
      where=lambda r: company(r["from_name"]) and company(r["to_name"]))
table(S + "partner_lot_tables/lots.csv", D + "lots.csv", names=("owner",), drop=("unbuildable_source", "rent_rel_source", "rent_source", "place_source", "approvals", "year_source", "homes_source", "status_reason", "rent_rel"))
table(S + "partner_lot_tables/sales.csv", D + "state_sales.csv", drop=("grantee", "grantor", "etc", "addl"))
table(H + "analyses/jersey_city_all_sales_2026-07-01_to_12-29.csv", D + "county_sales_2026-07-01_to_12-29.csv", names=("buyer", "seller", "landlord_group_before_sale"))
table(S + "partner_lot_tables/project_schedule.csv", D + "project_schedule.csv", drop=("basis", "source", "record"))
table(S + "partner_lot_tables/planning_cases.csv", D + "planning_cases.csv", drop=("source",))
table(S + "seeclickfix/jc_housing.csv", D + "seeclickfix_reports.csv",
      keep=["id", "status", "request_type_id", "request_type", "address", "lat", "lng", "created_at", "acknowledged_at", "closed_at", "reopened_at", "updated_at", "comment_count", "vote_count", "html_url", "classification", "confidence"])
for f in ("apra_list", "vacant_building_list", "vacant_lot_list"): table(S + f"city_lists/{f}.csv", D + f"city_lists/{f}.csv", names=("owner",))
table(S + "other_state/NJ_Construction_Permit_Data_20261111_jersey_city.csv", D + "state_construction_permits.csv")
for f in ("RBHS_Facility_List_20261111", "licensed_facilities_jc"): table(S + f"other_state/{f}.csv", D + f"state_other/{f}.csv")
table(S + "other_state/affordable_housing_jc.csv", D + "subsidy/affordable_housing_jc.csv", names=("manager",))
R = S + "rent_control_and_subsidy/"
for f in ("fha_insured_mortgages_active_jersey_city", "fha_insured_mortgages_terminated_jersey_city", "hud_sec8_contracts_jersey_city", "hud_subsidized_mortgages_maturing_thru_2032_jersey_city",
          "lihtc_projects_jersey_city", "njhmfa_regulated_properties_jersey_city"): table(R + f + ".csv", D + f"subsidy/{f}.csv")
q = rd(R + "hud_sec8_properties_jersey_city.csv")
table(None, D + "subsidy/hud_sec8_properties_jersey_city.csv", rows=q, names=("owner_organization_name", "mgmt_agent_org_name"),
      drop=[c for c in q[0] if re.search(r"individual|indv|full_name|phone|fax|email|owner_address|mgmt_agent_address", c)])
table(R + "nj_affordable_housing_guide_2022_jersey_city.csv", D + "subsidy/nj_affordable_housing_guide_2022_jersey_city.csv", names=("agent",), drop=("notes",))
table(R + "subsidized_buildings_jersey_city_combined.csv", D + "subsidy/subsidized_buildings_jersey_city_combined.csv", names=("owner",), drop=("note",))
table(R + "jcha_public_housing_lots_verified.csv", D + "subsidy/jcha_public_housing_lots_verified.csv", drop=("note", "sources"))
table(R + "rent_control_verification.csv", D + "rent_control/rent_control_verification.csv", names=("group",), drop=("note",))
table(R + "rent_control_exemption_filings_1987_2022.csv", D + "rent_control/rent_control_exemption_filings_1987_2022.csv", drop=("file_name", "what_it_says"))
table(R + "rent_control_exemption_requests_jersey_city.csv", D + "rent_control/rent_control_exemption_requests.csv", drop=("ProjectName", "Description", "source"))
table(R + "jc_tax_appeals_rent_control.csv", D + "rent_control/tax_appeals.csv", drop=("Case Title", "note"))
table(R + "city_rent_control_list/city_rent_control_list_2026-08.csv", D + "rent_control/city_rent_control_list_2026-08.csv")
table(R + "city_rent_control_list/city_rent_control_list_errors_2026-12-02.csv", D + "rent_control/city_rent_control_list_errors_2026-12-02.csv")
for f in ("jersey_city_monthly_trend_2025-01_to_2026-12", "jersey_city_sales_volume_2019-07_to_2026-12"): table(H + f"analyses/{f}.csv", D + f"{f}.csv")
table(H + "analyses/jc_lots_with_groups_and_locations_2026-12-22.csv", D + "lots_with_groups_and_locations.csv", names=("owner", "group_name"))
table(H + "analyses/jc_vacant_lots_2026-12-22.csv", D + "vacant_lots.csv", names=("owner", "owner_group"), drop=("mailing", "assembler", "assembler_key", "approvals"))
for f in ("build_decades", "city_lot_remap", "portfolio_ids", "subsidized_overrides", "high_rise_reviewed", "vacant_map_exclusions", "plan_adoption_overrides"):
    table(H + f"inputs/{f}.csv", D + f"inputs/{f}.csv", drop=("source", "basis"))
for f in ("partner_lot_tables/jc_neighborhoods.geojson", "partner_lot_tables/redev.geojson", "other_state/map_wards.json", "other_state/streets_openstreetmap/jc_streets_2026-11-25.json"):
    os.makedirs(f"{OUT}/{D}geography", exist_ok=True); shutil.copy(S + f, f"{OUT}/{D}geography/")
# scripts and method: the ones below carry research notes about particular people or court cases; example names in the rest are invented
SKIP = {"build_distress_list.py", "linking_review.py", "make_ownership_evidence.py", "build_monticello_list.py", "make_public_source.py"}
SWAP = os.path.exists("public_name_swaps.csv") and [(r["real"], r["invented"]) for r in rd("public_name_swaps.csv")] or []
for d, _, fs in os.walk(H + "scripts"):
    for f in fs:
        if "__pycache__" in d or f.endswith((".pyc", ".log")) or f in SKIP: continue
        q = f"{OUT}/scripts/" + os.path.relpath(f"{d}/{f}", H + "scripts"); os.makedirs(os.path.dirname(q), exist_ok=True); 
        x = open(f"{d}/{f}", encoding="utf-8", errors="surrogateescape").read()
        for a, b in SWAP: x = x.replace(a, b)
        open(q, "w", encoding="utf-8", errors="surrogateescape").write(x)
shutil.copy(H + "Jersey_City_Tenant_Research_How_It_Was_Built.md", OUT + "/how_it_was_built.md")

# ---- second group (Dec 31): hand corrections, rent-control decisions, city and state workbooks, our results. Mostly free text, so each
# cell is checked against every known private name; streets, plans and sites named after people are allowed
import openpyxl, zipfile
from public_text import clean
OKP = set()
for r in rd(S + "partner_lot_tables/lots.csv"):
    for c in ("address", "redevelopment_plan", "neighborhood", "zone"):
        x = re.findall(r"[A-Z]+", r[c].upper()); OKP.update(zip(x, x[1:])); OKP.update((b, a) for a, b in zip(x, x[1:]))
for r in rd(S + "partner_lot_tables/project_schedule.csv"):
    x = re.findall(r"[A-Z]+", r["project"].upper()); OKP.update(zip(x, x[1:]))
OKP |= {("LIMITED", "LIABILITY"), ("NEW", "YORK"), ("LUIS", "MUNOZ"), ("MUNOZ", "MARIN"), ("VAN", "VORST"), ("LIBERTY", "HARBOR"), ("CHRISTOPHER", "COLUMBUS"), ("CATHERINE", "TODD"), ("VILLA", "BORINQUEN"), ("PROJECT", "HOME"), ("KEARNY", "TOWN"), ("FAIR", "HAVEN"), ("VICTORIA", "GARDENS"), ("SALEM", "LAFAYETTE"), ("MAJOR", "SUBDIVISION"), ("LETS", "CELEBRATE")}
REMOVED = []


def tidy(v):
    v = clean(v)
    v = re.sub(r"(?i)\(?\b(?:per |by )?(?:the )?user\b[^;.)]*[;.)]?\s*", "", v)                       # who decided what stays internal
    v = re.sub(r"(?i)\b(?:the )?(?:rent-control|other|main|tenant)[ -](?:research )?chats?\b(?:, \w+ \d+)?", "our research", v); v = re.sub(r"(?i) after your note", "", v)
    x = re.findall(r"[A-Z]+", v.upper())
    hit = [q for q in zip(x, x[1:]) if q in NAMED and q not in OKP]
    if hit or re.search(r"[\w.+-]+@[\w-]+\.\w+|\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b", v): REMOVED.append((hit[:2], v[:150])); return "[removed]"
    return v.strip()


def extra(src, dst, names=(), drop=(), rows=None):
    R = rows if rows is not None else rd(src)
    if not R: print("empty:", dst); return
    cols = [c for c in R[0] if c and c not in drop]; os.makedirs(os.path.dirname(f"{OUT}/{dst}"), exist_ok=True); n0 = len(REMOVED)
    with open(f"{OUT}/{dst}", "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h); w.writerow(cols)
        for r in R:
            o = []
            for c in cols:
                v = str(r.get(c) or "")
                if c in names: v = name(re.sub(r"\s*\([^)]*\)?", "", v) if c not in ("owner",) else v)
                elif c in ("Address", "Project Address"): v = address(v)
                elif re.search(r"[A-Za-z]{3}\W+\w", v) and not v.startswith("http"): v = tidy(v)
                o.append(v)
            w.writerow(o)
    print(f"{dst}: {len(R):,} rows, {len(REMOVED) - n0} text cells removed")


extra("portfolio_rankings.csv", D + "landlord_rankings.csv", names=("portfolio_name",))
I = H + "inputs/"
for f in ("sales_corrections", "bhi_manual_checks", "planned_restricted_homes", "year_built_overrides", "filing_year_overrides", "planned_homes_overrides", "existing_building_overrides",
          "proposed_building_overrides", "bhi_lot_corrections", "city_lot_remap_manual"): extra(I + f + ".csv", D + f"corrections/{f}.csv")
extra(I + "report_overrides.csv", D + "corrections/report_overrides.csv", drop=("note",))
extra(S + "pilot_overrides.csv", D + "corrections/pilot_overrides.csv", drop=("source",))
shutil.copy(I + "deed_exact_prices.json", f"{OUT}/{D}corrections/")
M = []
for f in sorted(glob.glob(I + "rent_control/manual_status_*.csv")):
    for r in rd(f): M.append(dict(file_date=re.search(r"_(20[\d-]+\w?)\.csv", f)[1], **r))
extra(None, D + "rent_control/status_decisions.csv", rows=M)
for f in ("rent_control_overrides", "no_exemption_filing_found_2026-11-24", "energov_rce_cases_2026-11-24"): extra(I + f"rent_control/{f}.csv", D + f"rent_control/{f}.csv")
for f in ("property_facts_discovered", "newer_buildings_outside_plans", "exemption_filings_to_read", "rent_control_verification_no_exempt"): extra(R + f + ".csv", D + f"rent_control/{f}.csv", drop=("file_name", "files_changed"))
for f in ("our_list_updates_2026-12-02", "properties_changed_2026-11-10_to_12"): extra(R + f + ".csv", D + f"rent_control/{f}.csv", names=("group",), drop=("files_changed", "nov11_sources"))
extra(R + "city_rent_control_list/city_list_lot_corrections.csv", D + "rent_control/city_list_lot_corrections.csv")
shutil.copy(R + "city_rent_control_list/properties_2026-08-03.js", f"{OUT}/{D}rent_control/city_rent_control_map_data_2026-08-03.js")
extra(R + "energov/record_types_summary.csv", D + "city_record_types.csv")
extra(R + "city_permits_and_applications/jc_nb_permits_2010_present_full_2026-11-24.csv", D + "city_permits/new_building_permits_2010_present_2026-11-24.csv")
extra(S + "partner_lot_tables/pipeline_changes_2026-12-15.csv", D + "pipeline_changes_2026-12-15.csv", drop=("evidence_and_source",))
A = H + "analyses/"
extra(A + "assemblages.csv", D + "assemblages/assemblage_lots.csv", names=("owner", "assembler"))
extra(A + "assemblage_summary.csv", D + "assemblages/assemblage_summary.csv", names=("assembler",), drop=("gaps",))
extra(A + "city_affordability_agreements_2026-12-22.csv", D + "subsidy/city_affordability_agreements_2026-12-22.csv", names=("owner",))
for f in ("condition_score_lot_merges_2026-12-12", "condition_score_too_new_2026-12-12"): extra(A + f + ".csv", D + f"condition_score_lists/{f}.csv")


def sheets(path, dst, drop=(), hdr=0, head=None):
    for w in openpyxl.load_workbook(path, read_only=True, data_only=True):
        q = [r for r in w.iter_rows(values_only=True) if any(x not in (None, "") for x in r)]
        if not q: continue
        hd = [str(x).strip() if x not in (None, "") else f"col{i+1}" for i, x in enumerate(q[hdr])] if hdr is not None else [f"col{i+1}" for i in range(len(q[0]))]
        hd = [h if h not in hd[:i] else f"{h}_{i+1}" for i, h in enumerate(hd)]; body = q[hdr + 1:] if hdr is not None else q
        use = [i for i in range(len(hd)) if any(i < len(r) and r[i] not in (None, "") for r in body)]
        rows = [{hd[i]: (r[i] if i < len(r) else "") for i in use} for r in body]
        if rows: extra(None, D + dst + re.sub(r"\W+", "_", w.title.strip()).lower() + ".csv", rows=rows, drop=drop)


sheets(R + "city_permits_and_applications/Current_Applications_2026-11-24.xlsx", "city_permits/planning_applications_", drop=("Assigned To", "Attachments", "Timestamp"))
sheets(S + "other_state/PILOT_Database_and_Viewer_2024.xlsx", "state_other/pilot_2024_", hdr=None)
sheets(S + "other_state/nj_affordable_housing_guide_2022_hudson.xlsx", "subsidy/nj_affordable_housing_guide_2022_", hdr=None)
# state data list: the public sheet only (another sheet is marked for DCA use only and lists staff contacts)
w = openpyxl.load_workbook("research_files/DCA_Data_Hub_List_converted.xlsx", read_only=True, data_only=True)["For web"]
q = [r for r in w.iter_rows(values_only=True) if any(r)]
extra(None, D + "state_other/dca_data_hub_list.csv", rows=[{f"col{i+1}": x for i, x in enumerate(r)} for r in q])
shutil.copy(S + "other_state/ward_map.kml", f"{OUT}/{D}geography/")
shutil.copytree(S + "other_state/streets_openstreetmap/tiles", f"{OUT}/{D}geography/openstreetmap_tiles")
with zipfile.ZipFile(S + "partner_lot_tables/redevelopment_plans/jc_redevelopment_plans.zip") as z:
    for n in z.namelist():
        if not n.endswith("/"): open(f"{OUT}/{D}geography/" + ("redevelopment_plans_README.md" if n.endswith(".md") else os.path.basename(n)), "wb").write(z.read(n))
# one-off scripts; the two that write named links between owners stay internal
WORD = PARTNER_WORD
HOLD = {"apply_officer_links.py", "apply_pairs_dec23b.py", "make_changes_since_midnight.py", "make_day_changes.py", "scrub_share.py"}
os.makedirs(OUT + "/scripts/one_off", exist_ok=True)
for f in sorted(glob.glob("*.py") + glob.glob("tools/*.py")):
    b = os.path.basename(f)
    if b in HOLD | SKIP - {"make_public_source.py"} or any(b in fs for _, _, fs in os.walk(H + "scripts")): continue
    x = open(f, encoding="utf-8").read()
    for a, c in SWAP: x = x.replace(a, c)
    open(f"{OUT}/scripts/one_off/{b}", "w", encoding="utf-8").write(re.sub(WORD, "partner", x, flags=re.I)); print("   one-off script:", b)
with open("/tmp/q/removed.txt", "w") as h:
    for a, v in REMOVED: h.write(f"{a} | {v}\n")

open(OUT + "/README.md", "w").write("""# Jersey City tenant research: source files

Data and scripts behind two public maps: tenant reports, landlords and rent control, and vacant lots. `how_it_was_built.md` explains the sources and methods.

**Private people are not named.** Companies and public bodies are. Any other owner, buyer, seller, agent or landlord group reads `private individual`, and a text cell that might name a person reads `[removed]`. The filter leans toward removing, so a few businesses are hidden too.

| Folder | What it holds |
|---|---|
| `source/data/` | Lots, sales, city cases, state inspection records, company-to-company county records, rent control, subsidies, city lists and map layers |
| `source/data/landlord_rankings.csv` | Landlord groups compared on state inspection violations per 10 homes, buildings of 3 to 19 homes, against a random citywide sample (26.7 per 10). Groups with too few inspected buildings have no verdict |
| `source/data/corrections/` | Our corrections to the public records, with reasons |
| `source/scripts/` | The scripts that collect and process the data |

**Left out:** owners' mailing addresses, state contact lists, county records with a private person on either side, the wording of resident reports and city case descriptions, scanned documents, most working notes, and the evidence behind links between landlords. So the scripts cannot rebuild the maps from this folder alone.

This is a research snapshot from November and December 2026, not a legal finding. Check the original agency record before relying on any single row. Lots are joined on tax block and lot, for example `15902-1`.
""")

# ---- last check over everything written
hits = collections.Counter(); ex = {}
COMMON = {f for f, n in FIRST.items() if n >= 40 and len(f) >= 4}
for d, _, fs in os.walk(OUT):
    if "/.git" in d: continue
    for f in fs:
        p = os.path.join(d, f)
        if p.endswith(".csv"):
            for r in csv.DictReader(open(p, encoding="utf-8")):
                for c, v in r.items():
                    if re.search(r"[A-Za-z]{3}\W+\w", v) and not company(v) and not v.startswith("http") and has_person(re.sub(r"Address:.*", "", v)): hits[p + " " + c] += 1; ex.setdefault(p + " " + c, []).append(v[:70])
        elif p.endswith((".py", ".md", ".sh", ".html", ".js", ".txt")):
            for i, l in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                m = [x for x in re.findall(r"\b([A-Z][A-Za-z']{2,})(?:,? [A-Z]\.?)?,? ([A-Z][A-Za-z']{2,})\b", l) if (x[0].upper(), x[1].upper()) in NAMED]
                if m: hits[p] += len(m); ex.setdefault(p, []).append(f"{i}: {m[:4]}")
for p, n in hits.most_common(): print("CHECK", n, p.replace(OUT, ""), ex[p][:12 if p.endswith((".py", ".md", ".html", ".sh")) else 4])
print("files", sum(len(f) for d, _, f in os.walk(OUT) if "/.git" not in d))
