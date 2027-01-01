#!/usr/bin/env python3
"""Rent control exemptions, second try. The keyword search only finds exemptions whose description happens to
match, so this one asks the portal for exemption cases by record type instead.
Run:  python3 energov_exemptions2.py      (Windows: py energov_exemptions2.py)
It first tests a few search settings (about a minute), then downloads every exemption case it can reach.
Writes energov_exemptions2_log.txt and rent_control_exemptions_all.csv. Upload both."""
import csv, json, time, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6
LOG = open("energov_exemptions2_log.txt", "w", encoding="utf-8")
def out(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()

def post(b, tries=3):
    for attempt in range(tries):
        req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r: return 200, json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 500: return 500, None
            time.sleep(4 * (attempt + 1))
        except Exception:
            time.sleep(4 * (attempt + 1))
    return "ERR", None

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
    return "rent control" in str(e.get("CaseType") or "").lower() or str(e.get("CaseNumber") or "").upper().startswith("RCE")

def show(tag, st, j):
    res = (j or {}).get("Result") or {}
    ents = res.get("EntityResults") or []
    counts = {k: v for k, v in res.items() if k.endswith("Found") and v}
    out(tag, "->", st, counts, "pages", res.get("TotalPages"), [(e.get("CaseNumber"), e.get("CaseType")) for e in ents[:3]])
    return res, ents

# 1. Learn the record-type id from a known exemption case
st, j = post(body(1, "RCE-005219-2025", exact=True, size=10))
res, ents = show("known case", st, j)
known = next((e for e in ents if is_rce(e)), None)
if known:
    out("fields on an exemption record:", json.dumps({k: v for k, v in known.items() if "Id" in k or "Type" in k or "Module" in k})[:1500])
type_id = (known or {}).get("CaseTypeId")
wc_id = (known or {}).get("CaseWorkclassId")

# 2. Try module-specific searches (search module = filter module), with and without the type id
best = None
for m in range(0, 11):
    for use_type in (False, True):
        if use_type and not type_id: continue
        b = body(m, "", size=10); b["FilterModule"] = m
        if use_type:
            for crit in ("PlanCriteria", "PermitCriteria"):
                b[crit]["TypeId"] = [type_id]; b[crit]["PlanTypeId" if crit == "PlanCriteria" else "PermitTypeId"] = type_id
                if wc_id: b[crit]["WorkClassIds"] = [wc_id]
        st, j = post(b); res, ents = show("module %d%s" % (m, " + type filter" if use_type else ""), st, j)
        time.sleep(PAUSE)
        if st == 200 and ents and all(is_rce(e) for e in ents):
            best = (m, use_type, res.get("TotalFound"), res.get("TotalPages")); break
    if best: break

# 3. Download
found = {}
def run(make, label, max_pages):
    page = 1
    while page <= max_pages:
        b = make(); b["PageNumber"] = page
        st, j = post(b)
        res = (j or {}).get("Result") or {}; ents = res.get("EntityResults") or []
        for e in ents:
            if is_rce(e): found[e.get("CaseId") or e.get("CaseNumber")] = e
        if page % 20 == 1: out("  %s page %d of %s: %d exemption records so far" % (label, page, res.get("TotalPages"), len(found)))
        time.sleep(PAUSE)
        if not ents or page >= (res.get("TotalPages") or 1): break
        page += 1

if best:
    m, use_type, total, pages = best
    out("\nFilter works: module %d%s, %s records. Downloading..." % (m, " with type filter" if use_type else "", total))
    def make():
        b = body(m, "", size=100); b["FilterModule"] = m
        if use_type:
            for crit in ("PlanCriteria", "PermitCriteria"):
                b[crit]["TypeId"] = [type_id]; b[crit]["PlanTypeId" if crit == "PlanCriteria" else "PermitTypeId"] = type_id
                if wc_id: b[crit]["WorkClassIds"] = [wc_id]
        return b
    run(make, "filtered", 2000)
elif known:
    out("\nNo filtered search worked. Falling back to case-number lookups RCE-000001 to RCE-005600 (about 1-1.5 hours; safe to leave running).")
    for n in range(1, 5601):
        pre = "RCE-%06d" % n
        st, j = post(body(1, pre, exact=False, size=20))
        for e in ((j or {}).get("Result") or {}).get("EntityResults") or []:
            if is_rce(e) and str(e.get("CaseNumber")).upper().startswith(pre + "-"):
                found[e.get("CaseId") or e.get("CaseNumber")] = e
        time.sleep(0.3)
        if n % 200 == 0: out("   number %d: %d exemption records so far" % (n, len(found)))
else:
    out("\nThe portal does not find exemption cases by case number either. Upload the log and I will try another way.")

cols = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate",
        "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
with open("rent_control_exemptions_all.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(cols)
    for e in sorted(found.values(), key=lambda e: str(e.get("CaseNumber"))): w.writerow([e.get(c) for c in cols])
out("\nDone: %d exemption records. Upload rent_control_exemptions_all.csv and energov_exemptions2_log.txt." % len(found))
