#!/usr/bin/env python3
"""Look up rent control exemption cases RCE-000001 ... RCE-005600 one number at a time, showing each lookup.
Run:  python3 energov_rce_numbers.py      (Windows: py energov_rce_numbers.py)
Stop any time with Ctrl-C; running it again continues where it stopped.
Writes rce_numbers.jsonl as it goes and rent_control_exemptions_all.csv at the end (or when stopped). Upload the csv."""
import csv, json, os, sys, time, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
JL, DONE, CSV = "rce_numbers.jsonl", "rce_numbers_done.txt", "rent_control_exemptions_all.csv"
LAST = int(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else 5600

def post(b):
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=45) as r: return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        print("     (", type(e).__name__, str(e)[:80], ")"); return None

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


found = {}
if os.path.exists(JL):
    for line in open(JL, encoding="utf-8"):
        e = json.loads(line); found[e["CaseNumber"]] = e
done = set(open(DONE).read().split()) if os.path.exists(DONE) else set()
jl = open(JL, "a", encoding="utf-8"); dn = open(DONE, "a")

def lookup(keyword, exact):
    b = body(1, keyword, exact=exact, size=10)
    t = time.time(); j = post(b); dt = time.time() - t
    ents = ((j or {}).get("Result") or {}).get("EntityResults") or []
    return [e for e in ents if str(e.get("CaseNumber") or "").upper().startswith(keyword.upper())], dt, j is not None

def save_csv():
    cols = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate",
            "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for k in sorted(found): w.writerow([found[k].get(c) for c in cols])

print("Starting. One line per case number; a lookup should take about 1 second.")
try:
    for n in range(1, LAST + 1):
        key = "RCE-%06d" % n
        if key in done: continue
        hits, dt, ok = lookup(key, True)
        tries = "exact"
        if ok and not hits:
            for y in (2023, 2024, 2025, 2026):
                h2, d2, ok2 = lookup("%s-%d" % (key, y), True); dt += d2
                if h2: hits = h2; tries = "with year"; break
        for e in hits:
            if e["CaseNumber"] not in found:
                found[e["CaseNumber"]] = e; jl.write(json.dumps(e) + "\n")
        jl.flush()
        if ok: dn.write(key + "\n"); dn.flush()
        desc = "; ".join("%s %s %s" % (e.get("CaseNumber"), (e.get("CaseStatus") or "").strip(), (e.get("AddressDisplay") or "")[:40]) for e in hits)
        print("%s  %4.1fs  %s" % (key, dt, desc or ("none" if ok else "ERROR, will retry next run")))
        time.sleep(0.2)
except KeyboardInterrupt:
    print("\nStopped. Run again to continue.")
save_csv()
print("\n%d exemption records saved to %s. Upload it." % (len(found), CSV))
