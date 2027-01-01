#!/usr/bin/env python3
"""Retry the permit lookup for 17 buildings that came back with no or very few records.
Searches each nearby house number and the parcel number, and keeps records at any of those numbers on the same street
or on the same parcel.
Run:  python3 energov_retry.py      (Windows: py energov_retry.py)
Takes about 10 minutes. Writes energov_retry.csv. Upload it."""
import csv, json, re, time, urllib.request, urllib.error
URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
BUILDINGS = [["12803-5", "95 WAYNE ST.", [95], "WAYNE"], ["18803-11", "380-390 ARLINGTON AVE.", [380, 381, 382, 383, 384, 385, 386, 387, 388, 389, 390], "ARLINGTON"], ["2804-27", "401-03 CENTRAL AVE.", [401, 402, 403], "CENTRAL"], ["10501-23", "252-254 SIP AVE.", [252, 253, 254], "SIP"], ["12906-43", "296 BARROW ST.", [296], "BARROW"], ["5603-1", "692-694 SUMMIT AVE", [692, 693, 694], "SUMMIT"], ["9405-14", "116 TONNELE AVE.", [116], "TONNELE"], ["9405-15", "118 TONNELE AVE.", [118], "TONNELE"], ["5403-13", "3163 KENNEDY BLVD.", [3163], "KENNEDY"], ["3601-45", "933 SUMMIT AVE.", [933], "SUMMIT"], ["12307-13", "111 BALDWIN AVE.", [111], "BALDWIN"], ["4905-17", "88 RESERVOIR AVE.", [88], "RESERVOIR"], ["2003-21", "441 LIBERTY AVE.", [441], "LIBERTY"], ["20002-7", "229 VAN HORNE ST.", [229], "VAN HORNE"], ["16501-19.01", "293 FAIRMOUNT AVE.", [293], "FAIRMOUNT"], ["2602-20.01", "3443 KENNEDY BLVD.", [3443], "KENNEDY"], ["22402-19", "2132 KENNEDY BLVD.", [2132], "KENNEDY"]]
def post(b):
    for attempt in range(3):
        req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e: print("   ", type(e).__name__, "retry", attempt + 1); time.sleep(4 * (attempt + 1))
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


rows = {}
for i, (bl, address, numbers, street) in enumerate(BUILDINGS, 1):
    blk, lot = bl.split("-", 1)
    parcel = "0906_%s_%s" % (blk, lot)
    word = street.split()[0] if street else ""
    keys = [("%d %s" % (n, street), n) for n in numbers] + [(parcel, None)]
    got = 0
    for kw, n in keys:
        for page in range(1, 6):
            b = body(1, kw, exact=False, size=100); b["PageNumber"] = page
            r = post(b); res = (r or {}).get("Result") or {}; ents = res.get("EntityResults") or []
            hit = 0
            for e in ents:
                a = (e.get("AddressDisplay") or "").upper().replace(".", "")
                m = re.match(r"\s*(\d+)", a)
                same_parcel = str(e.get("MainParcel") or "") == parcel
                near = bool(m) and int(m.group(1)) in numbers and word in a
                if same_parcel or near:
                    e["_block_lot"], e["_address"], e["_matched_by"] = bl, address, ("parcel" if same_parcel else "address %s" % m.group(1))
                    rows[(bl, e.get("CaseId") or e.get("CaseNumber"))] = e; hit += 1
            time.sleep(0.5)
            if not ents or not hit or page >= (res.get("TotalPages") or 1): break
    got = sum(1 for k in rows if k[0] == bl)
    print("%2d/%d %-12s %-28s %d records" % (i, len(BUILDINGS), bl, address, got))
cols = ["_block_lot", "_address", "_matched_by", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate",
        "FinalDate", "AddressDisplay", "MainParcel", "Description"]
with open("energov_retry.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(cols)
    for e in rows.values(): w.writerow([e.get(c) for c in cols])
print("Done: %d records. Upload energov_retry.csv." % len(rows))
