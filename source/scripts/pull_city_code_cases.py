"""
Pull Jersey City code-enforcement records (housing and Health Department complaints, construction and zoning code
cases) from the city's public permit portal (EnerGov self-service) for a SHORT, targeted list of buildings, using the
same address search the public website uses.

Ground rules built in (same as the DCA pull):
  - targeted lists only (city_targets_1.csv: buildings with tenant complaints; city_targets_2.csv: buildings in the
    state-inspection pulls); one request every PAUSE seconds; an honest User-Agent
  - writes energov_pull/<targets>_done.csv: every building searched (with 0 records too), so the rest can be listed
  - every response cached in energov_cache/ so nothing is fetched twice; re-running resumes
  - each building is searched by address AND by parcel number (0906_block_lot), results merged (Dec 12)
  - stops at the FIRST error, block or slowdown - no retries, no workarounds
  - results stay internal (case descriptions can name complainants and apartments)

Usage:   python pull_city_code_cases.py city_targets_1.csv [--limit 5]
Output:  energov_pull/<targets name>_records.csv   every record found at each building's address (all types)
Needs:   Python 3 only.  Search format from the rent-control chat's energov_lookup.py (2026-11-13).
"""
import csv, json, os, re, sys, time, urllib.request

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US",
        "User-Agent": "JC tenant research - targeted code-case lookups (small list, one request every 2.5 s)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 2.5
MAX_PAGES = 15
CACHE = "energov_cache"

PAGING = {"PageNumber": 0, "PageSize": 0, "SortBy": None, "SortAscending": False}
def mk(keys, arrays=True, extra=None):
    d = {}
    for k in keys:
        if k in ("TypeId", "WorkClassIds", "ExcludeCases", "ExcludeFilterModules"): d[k] = [] if arrays else None
        elif k in ("SearchMainAddress", "ExactMatch", "DisplayCodeInspections", "EnableDescriptionSearch"): d[k] = False
        else: d[k] = None
    d.update(PAGING); d.update(extra or {}); return d

PLAN = "PlanNumber PlanTypeId PlanWorkclassId PlanStatusId ProjectName ApplyDateFrom ApplyDateTo ExpireDateFrom ExpireDateTo CompleteDateFrom CompleteDateTo Address Description SearchMainAddress ContactId ParcelNumber TypeId WorkClassIds ExcludeCases EnableDescriptionSearch".split()
PERMIT = "PermitNumber PermitTypeId PermitWorkclassId PermitStatusId ProjectName IssueDateFrom IssueDateTo Address Description ExpireDateFrom ExpireDateTo FinalDateFrom FinalDateTo ApplyDateFrom ApplyDateTo SearchMainAddress ContactId TypeId WorkClassIds ParcelNumber ExcludeCases EnableDescriptionSearch".split()
INSP = "Keyword ExactMatch Complete InspectionNumber InspectionTypeId InspectionStatusId RequestDateFrom RequestDateTo ScheduleDateFrom ScheduleDateTo Address SearchMainAddress ContactId TypeId WorkClassIds ParcelNumber DisplayCodeInspections ExcludeCases ExcludeFilterModules HiddenInspectionTypeIDs".split()
CODE = "Keyword ExactMatch CodeCaseNumber CodeCaseTypeId CodeCaseStatusId ProjectName OpenedDateFrom OpenedDateTo ClosedDateFrom ClosedDateTo Address ParcelNumber Description SearchMainAddress RequestId ExcludeCases ContactId".split()
REQ = "Keyword ExactMatch SearchModule FilterModule RequestNumber RequestTypeId RequestStatusId ProjectName EnteredDateFrom EnteredDateTo DeadlineDateFrom DeadlineDateTo CompleteDateFrom CompleteDateTo Address ParcelNumber SearchMainAddress".split()
BL = "LicenseNumber LicenseTypeId LicenseClassId LicenseStatusId BusinessStatusId LicenseYear ApplicationDateFrom ApplicationDateTo IssueDateFrom IssueDateTo ExpirationDateFrom ExpirationDateTo SearchMainAddress CompanyTypeId CompanyName BusinessTypeId Description CompanyOpenedDateFrom CompanyOpenedDateTo CompanyClosedDateFrom CompanyClosedDateTo LastAuditDateFrom LastAuditDateTo ParcelNumber Address TaxID DBA ExcludeCases TypeId WorkClassIds ContactId".split()
PL = "LicenseNumber HolderFirstName HolderMiddleName HolderLastName HolderCompanyName LicenseTypeId LicenseClassId LicenseStatusId IssueDateFrom IssueDateTo ExpirationDateFrom ExpirationDateTo ApplicationDateFrom ApplicationDateTo Address MainParcel SearchMainAddress ExcludeCases TypeId WorkClassIds ContactId".split()
LIC = BL + "HolderFirstName HolderMiddleName HolderLastName MainParcel".split()
PROJ = "ProjectNumber ProjectName Address ParcelNumber StartDateFrom StartDateTo ExpectedEndDateFrom ExpectedEndDateTo CompleteDateFrom CompleteDate Description SearchMainAddress ContactId TypeId ExcludeCases".split()

def body(module, keyword, arrays=True, sortby="relevance", exact=False, size=10, permit_extra=None, plan_extra=None):
    return {"Keyword": keyword, "ExactMatch": exact, "SearchModule": module, "FilterModule": 1, "SearchMainAddress": False,
            "PlanCriteria": mk(PLAN, arrays, plan_extra), "PermitCriteria": mk(PERMIT, arrays, permit_extra),
            "InspectionCriteria": mk(INSP, arrays), "CodeCaseCriteria": mk(CODE, arrays), "RequestCriteria": mk(REQ, arrays),
            "BusinessLicenseCriteria": mk(BL, arrays), "ProfessionalLicenseCriteria": mk(PL, arrays),
            "LicenseCriteria": mk(LIC, arrays), "ProjectCriteria": mk(PROJ, arrays),
            "ExcludeCases": None, "HiddenInspectionTypeIDs": None, "PageNumber": 1, "PageSize": size,
            "SortBy": sortby, "SortAscending": True}




class Stop(Exception):
    pass


last = [0.0]


def post(b, key):
    p = os.path.join(CACHE, key)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    wait = PAUSE - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, txt = r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        raise Stop(f"request failed: {e}")
    finally:
        last[0] = time.time()
    if status != 200:
        raise Stop(f"HTTP {status}")
    if re.search(r"captcha|access denied|too many requests", txt[:3000], re.I):
        raise Stop("the site returned a challenge / block page")
    if time.time() - t0 > 30:
        raise Stop("the site is responding slowly; stopping to avoid adding load")
    j = json.loads(txt)
    json.dump(j, open(p, "w", encoding="utf-8"))
    return j


def matches(addr, num, street):
    a = (addr or "").upper().replace(".", "")
    m = re.match(r"\s*(\d+)", a)
    return bool(m) and m.group(1) == num and street.split()[0] in a


def search(lid, kw, num, street, tag):
    hits = []
    for page in range(1, MAX_PAGES + 1):
        b = body(1, kw, exact=True, size=100); b["PageNumber"] = page
        key = re.sub(r"[^A-Za-z0-9.-]", "_", f"{lid}_{tag}_{page}") + ".json"
        res = (post(b, key) or {}).get("Result") or {}
        ents = res.get("EntityResults") or []
        if num is None:                                    # parcel search: keep records on that parcel only
            hits += [e for e in ents if (e.get("MainParcel") or "").replace(" ", "") == kw]
        else:
            hits += [e for e in ents if matches(e.get("AddressDisplay"), num, street)]
        if not ents or page >= (res.get("TotalPages") or 1):
            break
    return hits


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    targets = args[0] if args else "city_targets_1.csv"
    os.makedirs(CACHE, exist_ok=True); os.makedirs("energov_pull", exist_ok=True)
    rows = list(csv.DictReader(open(targets, encoding="utf-8")))[:limit]
    out_p = os.path.join("energov_pull", os.path.splitext(os.path.basename(targets))[0] + "_records.csv")
    cols = ["_block_lot", "_address", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate",
            "ExpireDate", "CompleteDate", "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
    found, done = {}, []
    print(f"{len(rows)} buildings (cached ones are skipped)")
    try:
        for i, t in enumerate(rows, 1):
            lid, kw = t["lot_id"], t["keyword"]
            if " " in kw.strip():
                num, street = kw.strip().split(" ", 1)
                hits = search(lid, kw, num, street, "addr")
            else:                                          # no street word in the keyword: parcel search only
                print(f"  {lid}: keyword {kw!r} has no street name; searching by parcel number")
                hits = []
            # parcel number search for every building (Dec 12: the coverage test found cases filed under a corner lot's
            # second address, e.g. 9 Gifford Ave on 569 Bergen's lot, that only the parcel search returns); merged
            # with the address results, duplicates dropped below by case id
            hits = hits + search(lid, "0906_" + lid.replace("-", "_"), None, None, "parcel")
            for e in hits:
                e["_block_lot"], e["_address"] = lid, t["address"]
                found[(lid, e.get("CaseId") or e.get("CaseNumber"))] = e
            print(f"[{i}/{len(rows)}] {lid} {t['address']}: {len(hits)} records")
            done.append(dict(lot_id=lid, address=t["address"], records=len(hits)))
    except Stop as e:
        print(f"STOPPED: {e}\nEverything fetched so far is cached; send the output as it is and re-run later.")
    with open(out_p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in found.values():
            w.writerow([e.get(c) for c in cols])
    done_p = out_p.replace("_records.csv", "_done.csv")         # every building searched, including ones with 0 records
    with open(done_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["lot_id", "address", "records"]); w.writeheader(); w.writerows(done)
    print(f"{out_p}: {len(found)} records; {done_p}: {len(done)} of {len(rows)} buildings searched")


if __name__ == "__main__":
    main()
