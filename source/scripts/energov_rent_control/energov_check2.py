#!/usr/bin/env python3
"""Second check of the Jersey City EnerGov search. The tenant settings are right, so the 500 comes from the
search body. This tries several body formats and reports which one the server accepts.
Run:  python3 energov_check2.py      (Windows: py energov_check2.py)
It makes about 25 requests (under a minute) and writes energov_check2.txt. Upload that file to the chat."""
import json, time, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research check)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
LOG = open("energov_check2.txt", "w", encoding="utf-8")
def out(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()

def post(b):
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e: return e.code, e.read().decode("utf-8", "replace")
    except Exception as e: return "ERR", repr(e)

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

def summary(st, txt):
    try:
        res = json.loads(txt).get("Result") or {}
        ents = res.get("EntityResults") or []
        counts = {k: v for k, v in res.items() if k.endswith("Found")}
        return "%s counts=%s first=%s" % (st, counts, [(e.get("CaseNumber"), e.get("CaseType"), e.get("AddressDisplay")) for e in ents[:3]])
    except Exception:
        return "%s %s" % (st, txt[:300].replace("\n", " "))

variants = [
    ("A full criteria, arrays [], sort relevance", dict()),
    ("B full criteria, nulls instead of []", dict(arrays=False)),
    ("C full criteria, sort null", dict(sortby=None)),
    ("D full criteria, exact match", dict(exact=True)),
]
good = None
for name, kw in variants:
    out("\n==", name, "==")
    for mod in (1, 2, 3, 4):
        st, txt = post(body(mod, "Z2025", **kw)); out(" module", mod, "keyword Z2025 ->", summary(st, txt)); time.sleep(0.6)
        if st == 200 and good is None: good = (name, kw)
    if good: break

if good:
    out("\nWorking format:", good[0])
    name, kw = good
    # find modules by searching a known address, and try a date-range permit search
    for mod in range(0, 10):
        st, txt = post(body(mod, "323 Pine", **kw)); out(" module", mod, "keyword '323 Pine' ->", summary(st, txt)); time.sleep(0.6)
    rng = {"ApplyDateFrom": "2026-10-01T00:00:00", "ApplyDateTo": "2026-10-07T23:59:59"}
    for mod in range(0, 10):
        st, txt = post(body(mod, "", permit_extra=rng, plan_extra=rng, **kw)); out(" module", mod, "date range Oct 1-7 2026 ->", summary(st, txt)); time.sleep(0.6)
else:
    out("\nNo format worked. Next step: copy the request your browser sends (see the chat for how).")
out("\nDone. Upload energov_check2.txt.")
