"""
EnerGov coverage test (Dec 12, 2026): does our city pull miss code cases, and are recent records crowded out?

Why: news reports city citations at 35 Kensington Ave (no heat, winter 2024-25), but our pull has no 2024-25 code cases
there. Two possible causes, tested here for a short list of buildings (city_targets_22_coverage.csv):
  1. address form: cases filed as "35 Kensington Avenue", "35-37 Kensington", "35 KENSINGTON AVE APT 2" etc. may not
     come back for our keyword ("35 KENSINGTON", exact match);
  2. page cap / sort order: the portal sorts by relevance and our pull reads at most 15 pages of 100; for big buildings
     newer records could fall past the cap. The server ignores date filters, so this asks for date-sorted results too.

For each building it runs these searches (all record types, as the portal's own search page does):
  exact      "<number> <street>" exact match           (what the regular pull does)
  loose      "<number> <street>" not exact
  avenue     "<number> <street> Avenue/Street/..." spelled out, not exact
  range      "<number>-<number+2> <street>", not exact  (buildings filed under a range)
  parcel     "0906_<block>_<lot>", exact
  newest     "<number> <street>" not exact, sorted by date, newest first (2 sort field names are tried)
Pages: up to 15 x 100 per search (same cap as the regular pull), fewer when the results run out.

Ground rules (same as the other pulls): one request every 2.5 s, honest User-Agent, stops at the first error, block or
slowdown; every response cached in energov_cache_coverage/ (a NEW folder, so nothing comes from earlier pulls);
re-running resumes (pages already fetched are reused). Paging stops at the first page with no records for the
building, and non-exact searches read at most 5 pages (Dec 12 fix: the first version paged through whole streets and
took about 4 minutes a building). Expect roughly 1 minute a building, 30-45 minutes in all.

Usage:   python test_energov_coverage.py city_targets_22_coverage.csv [--limit 3]
Output:  energov_pull/coverage_test_records.csv   every record found, with the search that found it
         energov_pull/coverage_test_summary.csv   per building and search: records, code cases, newest code case
Send both files back. Needs: Python 3 only.
"""
import csv, json, os, re, sys, time, urllib.request

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US",
        "User-Agent": "JC tenant research - targeted code-case coverage test (small list, one request every 2.5 s)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 2.5
MAX_PAGES = 15
CACHE = "energov_cache_coverage"

PAGING = {"PageNumber": 0, "PageSize": 0, "SortBy": None, "SortAscending": False}
def mk(keys, extra=None):
    d = {}
    for k in keys:
        if k in ("TypeId", "WorkClassIds", "ExcludeCases", "ExcludeFilterModules"): d[k] = []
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

def body(keyword, exact, sortby="relevance", ascending=True, page=1, size=100):
    return {"Keyword": keyword, "ExactMatch": exact, "SearchModule": 1, "FilterModule": 1, "SearchMainAddress": False,
            "PlanCriteria": mk(PLAN), "PermitCriteria": mk(PERMIT), "InspectionCriteria": mk(INSP),
            "CodeCaseCriteria": mk(CODE), "RequestCriteria": mk(REQ), "BusinessLicenseCriteria": mk(BL),
            "ProfessionalLicenseCriteria": mk(PL), "LicenseCriteria": mk(LIC), "ProjectCriteria": mk(PROJ),
            "ExcludeCases": None, "HiddenInspectionTypeIDs": None, "PageNumber": page, "PageSize": size,
            "SortBy": sortby, "SortAscending": ascending}

class Stop(Exception):
    pass

last = [0.0]
def post(b, key):
    p = os.path.join(CACHE, key)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    wait = PAUSE - (time.time() - last[0])
    if wait > 0: time.sleep(wait)
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, txt = r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        raise Stop(f"request failed: {e}")
    finally:
        last[0] = time.time()
    if status != 200: raise Stop(f"HTTP {status}")
    if re.search(r"captcha|access denied|too many requests", txt[:3000], re.I): raise Stop("challenge / block page")
    if time.time() - t0 > 30: raise Stop("the site is responding slowly; stopping to avoid adding load")
    j = json.loads(txt)
    json.dump(j, open(p, "w", encoding="utf-8"))
    return j

SUFFIX = {"AVE": "Avenue", "ST": "Street", "BLVD": "Boulevard", "PL": "Place", "DR": "Drive", "RD": "Road", "CT": "Court",
          "TER": "Terrace", "PKWY": "Parkway", "PLZ": "Plaza", "LN": "Lane", "SQ": "Square", "WAY": "Way"}

def variants(lid, address, keyword):
    num, street = keyword.strip().split(" ", 1)
    words = re.sub(r"[.,]", " ", address.upper()).split()
    suf = next((SUFFIX[w] for w in words[2:] if w in SUFFIX), "")
    n = re.match(r"\d+", num)
    v = [("exact", keyword, True, "relevance", True),
         ("loose", keyword, False, "relevance", True)]
    if suf: v.append(("avenue", f"{num} {street.title()} {suf}", False, "relevance", True))
    if n: v.append(("range", f"{int(n.group())}-{int(n.group()) + 2} {street}", False, "relevance", True))
    v.append(("parcel", "0906_" + lid.replace("-", "_"), True, "relevance", True))
    v.append(("newest_a", keyword, False, "ApplyDate", False))
    v.append(("newest_b", keyword, False, "OpenedDate", False))
    return num, street, v

def same_building(addr, num, street):
    a = (addr or "").upper().replace(".", "")
    m = re.match(r"\s*(\d+)(?:\s*-\s*(\d+))?", a)
    if not m or street.split()[0] not in a: return False
    lo = int(m.group(1)); hi = int(m.group(2) or lo); n = int(re.match(r"\d+", num).group()) if re.match(r"\d+", num) else -1
    return lo <= n <= hi

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    targets = args[0] if args else "city_targets_22_coverage.csv"
    os.makedirs(CACHE, exist_ok=True); os.makedirs("energov_pull", exist_ok=True)
    rows = list(csv.DictReader(open(targets, encoding="utf-8")))[:limit]
    cols = ["_block_lot", "_address", "_search", "_keyword", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus",
            "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate", "FinalDate", "AddressDisplay", "MainParcel",
            "ProjectName", "Description", "CaseId"]
    recs, summ = [], []
    print(f"{len(rows)} buildings")
    try:
        for i, t in enumerate(rows, 1):
            lid, kw = t["lot_id"], t["keyword"]
            num, street, vs = variants(lid, t["address"], kw)
            for tag, k, exact, sortby, asc in vs:
                hits, pages, total = [], 0, None
                for page in range(1, MAX_PAGES + 1):
                    key = re.sub(r"[^A-Za-z0-9.-]", "_", f"{lid}_{tag}_{page}") + ".json"
                    res = (post(body(k, exact, sortby, asc, page), key) or {}).get("Result") or {}
                    ents = res.get("EntityResults") or []; pages = page; total = res.get("TotalPages")
                    if tag == "parcel": keep = [e for e in ents if (e.get("MainParcel") or "").replace(" ", "") == k]
                    else: keep = [e for e in ents if same_building(e.get("AddressDisplay"), num, street)]
                    hits += keep
                    if not ents or page >= (total or 1): break
                    if tag.startswith("newest") and page >= 2: break      # sort test: the first 200 are enough
                    # Dec 12 fix: loose searches match the whole street; results are relevance-sorted, so stop at the
                    # first page with nothing for this building, and read at most 5 pages for the non-exact searches
                    if not keep and page >= 1: break
                    if not exact and page >= 5: break
                code = [e for e in hits if re.match(r"^(HPCODE|HECODE|CPT|AC|VPCODE|ZCODE|CCODE|BCODE|FCODE|[A-Z]+CODE)", e.get("CaseNumber") or "")]
                newest = max([e.get("ApplyDate") or "" for e in code] or [""])
                summ.append(dict(lot_id=lid, address=t["address"], search=tag, keyword=k, pages_read=pages,
                                 pages_available=total, records=len(hits), code_cases=len(code), newest_code_case=newest[:10]))
                for e in hits:
                    recs.append([lid, t["address"], tag, k] + [e.get(c) for c in cols[4:]])
            print(f"[{i}/{len(rows)}] {lid} {t['address']}", flush=True)
    except Stop as e:
        print(f"STOPPED: {e}\nEverything fetched so far is cached; re-run later to continue, or send what there is.")
    with open("energov_pull/coverage_test_records.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols); w.writerows(recs)
    with open("energov_pull/coverage_test_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0].keys()) if summ else ["lot_id"]); w.writeheader(); w.writerows(summ)
    print(f"wrote energov_pull/coverage_test_records.csv ({len(recs)} rows) and coverage_test_summary.csv ({len(summ)} rows)")

if __name__ == "__main__":
    main()
