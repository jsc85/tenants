#!/usr/bin/env python3
"""Download Jersey City rent control exemption requests (case type "Rent Control Exemption", numbers like
RCE-005219-2025) from the city's EnerGov portal.
Run:  python3 energov_exemptions.py          (Windows: py energov_exemptions.py)
      python3 energov_exemptions.py --fill   (also looks up missing case numbers one by one; slower)
Writes rent_control_exemptions.csv and .jsonl. Re-running adds to what is already there.
Upload rent_control_exemptions.csv to the chat."""
import csv, json, os, re, sys, time, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6
JL, CSV = "rent_control_exemptions.jsonl", "rent_control_exemptions.csv"

def post(b):
    for attempt in range(4):
        req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e: print("   HTTP", e.code, "retry", attempt + 1); time.sleep(4 * (attempt + 1))
        except Exception as e: print("   ", e, "retry", attempt + 1); time.sleep(4 * (attempt + 1))
    return None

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


def is_rce(e):
    t = " ".join(str(e.get(k) or "") for k in ("CaseType", "CaseWorkclass", "Description", "ProjectName")).lower()
    return ("rent control" in t or "rent-control" in t or "rent leveling" in t or "2a:42-84" in t
            or str(e.get("CaseNumber") or "").upper().startswith("RCE"))

found = {}
if os.path.exists(JL):
    for line in open(JL, encoding="utf-8"):
        e = json.loads(line); found[e.get("CaseId") or e.get("CaseNumber")] = e
out = open(JL, "a", encoding="utf-8")

def keep(ents):
    n = 0
    for e in ents:
        if is_rce(e):
            k = e.get("CaseId") or e.get("CaseNumber")
            if k not in found:
                found[k] = e; out.write(json.dumps(e) + "\n"); n += 1
    out.flush(); return n

def sweep(keyword, exact=False, max_pages=300):
    empty, new = 0, 0
    for page in range(1, max_pages + 1):
        b = body(1, keyword, exact=exact, size=100); b["PageNumber"] = page
        r = post(b); res = (r or {}).get("Result") or {}
        ents = res.get("EntityResults") or []
        hits = sum(1 for e in ents if is_rce(e)); new += keep(ents)
        time.sleep(PAUSE)
        if page == 1: print("  '%s'%s: %s results" % (keyword, " (exact)" if exact else "", res.get("TotalFound")))
        empty = 0 if hits else empty + 1
        if not ents or empty >= 3 or page >= (res.get("TotalPages") or 1): break
    print("    pages read %d, new exemption records %d, total so far %d" % (page, new, len(found)))

keywords = ["RCE", "RCE-", "Rent Control Exemption", "Rent Control Exemption Request", "rent control", "exemption granted",
            "non-permanent dwelling", "newly constructed", "30 year", "exempt"]
keywords += ["rent leveling", "rent control board", "2A:42-84", "rent control exempt", "exempt from rent control"]
for y in range(1997, 2027): keywords += ["RCE %d" % y, "RCE-%d" % y]
for kw in keywords:
    for exact in (False, True):
        sweep(kw, exact)

def seq(e):
    m = re.match(r"RCE-0*(\d+)-(\d{4})", str(e.get("CaseNumber") or "").upper()); return (int(m.group(1)), int(m.group(2))) if m else None

nums = sorted(s for s in (seq(e) for e in found.values()) if s)
if nums:
    print("\nCase numbers seen: %d, lowest %s, highest %s" % (len(nums), nums[0], nums[-1]))
if "--fill" in sys.argv and nums:
    have = {n for n, y in nums}; years = sorted({y for n, y in nums})
    lo, hi = min(have), max(have)
    print("Looking up missing numbers %d to %d one by one..." % (lo, hi))
    for n in range(lo, hi + 1):
        if n in have: continue
        for y in years:
            b = body(1, "RCE-%06d-%d" % (n, y), exact=True, size=20)
            r = post(b); ents = ((r or {}).get("Result") or {}).get("EntityResults") or []
            if keep(ents): have.add(n); break
            time.sleep(PAUSE)
        if n % 100 == 0: print("   at", n, "- total", len(found))
out.close()

cols = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate",
        "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
with open(CSV, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(cols)
    for e in sorted(found.values(), key=lambda e: str(e.get("CaseNumber"))): w.writerow([e.get(c) for c in cols])
print("\nDone: %d exemption records in %s. Upload that file." % (len(found), CSV))
