#!/usr/bin/env python3
"""Look up Jersey City permit and certificate-of-occupancy records for 70 rental buildings with 5+ homes built 1997 or later
outside redevelopment plan areas (candidates for the 30-year new-construction exemption) in the city's EnerGov portal.
Run:  python3 energov_lookup3.py      (Windows: py energov_lookup3.py)
Takes roughly 5-10 minutes. Writes energov_lookup3.jsonl (raw records) and energov_lookup3.csv (table).
If interrupted, run it again: it skips buildings already done. When it says Done, upload energov_lookup3.csv
(and energov_lookup3.jsonl if it is under 30 MB)."""
import json, os, re, time, csv, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6
BUILDINGS = [["16202-21.01", "186 KENSINGTON AVE.", "186 KENSINGTON"], ["23203-50", "30 & 50 BOSTWICK AVE.", "30 & 50 BOSTWICK"], ["26404-13", "99 RUTGERS AVE.", "99 RUTGERS"], ["29502-8.01", "224 GARFIELD AVE.", "224 GARFIELD"], ["6301-1", "271 VAN WAGENEN AVE.", "271 VAN WAGENEN"], ["11903-1.01", "311 SIP AVE.", "311 SIP"], ["11905-1", "271 SIP AVE.", "271 SIP"], ["16501-19.01", "293 FAIRMOUNT AVE.", "293 FAIRMOUNT"], ["16502-28", "669 BERGEN AVE.", "669 BERGEN"], ["10503-28", "80 ROMAINE AVE.", "80 ROMAINE"], ["6401-7.02", "244 ST. PAULS AVE.", "244 PAULS"], ["13502-24", "646 MONTGOMERY ST.", "646 MONTGOMERY"], ["6901-3", "76 PALISADE AVE.", "76 PALISADE"], ["6001-35", "39 NEW YORK AVENUE", "39 NEW YORK"], ["6001-36", "3 NEW YORK AVE.", "3 NEW YORK"], ["6001-10.01", "110 HOBOKEN AVE.", "110 HOBOKEN"], ["9301-1", "845 NEWARK AVE.", "845 NEWARK"], ["10901-106", "461 NEWARK AVE.", "461 NEWARK"], ["10901-127", "361 NEWARK AVE.", "361 NEWARK"], ["18206-8.01", "857 COMMUNIPAW AVE.", "857 COMMUNIPAW"], ["18206-5.01", "873 COMMUNIPAW AVE.", "873 COMMUNIPAW"], ["15003-18.01", "99 STORMS AVE.", "99 STORMS"], ["15003-2.01", "280 FAIRMOUNT AVE.", "280 FAIRMOUNT"], ["7807-22", "25 SENATE PL.", "25 SENATE"], ["17206-12", "475 COMMUNIPAW AVE.", "475 COMMUNIPAW"], ["17205-5.01", "660 GRAND ST.", "660 GRAND"], ["17204-12.01", "680 GRAND ST.", "680 GRAND"], ["20503-90.01", "132 MALLORY AVE.", "132 MALLORY"], ["18406-20.01", "668 COMMUNIPAW AVE.", "668 COMMUNIPAW"], ["17003-8.01", "506 COMMUNIPAW AVE.", "506 COMMUNIPAW"], ["12202-34", "75 JORDAN AVE.", "75 JORDAN"], ["12202-29.01", "89 JORDAN AVE.", "89 JORDAN"], ["6603-2.01", "167 ST PAULS AVE.", "167 PAULS"], ["5501-1.01", "242 BEACON AVE.", "242 BEACON"], ["4603-8.01", "125 LAKE ST.", "125 LAKE"], ["2602-20.01", "3443 KENNEDY BLVD.", "3443 KENNEDY"], ["4701-36.01", "3226 KENNEDY BLVD.", "3226 KENNEDY"], ["11302-30", "212 THIRD ST.", "212 THIRD"], ["14301-15.01", "120 YORK STREET", "120 YORK"], ["14301-13", "102 YORK ST.", "102 YORK"], ["20803-37", "407 WEST SIDE AVE.", "407 WEST SIDE"], ["1703-50", "620 PALISADE AVE.", "620 PALISADE"], ["14705-1", "819 WEST SIDE AVE", "819 WEST SIDE"], ["17903-2.01", "100 SACKETT ST.", "100 SACKETT"], ["15201-40", "27 ORCHARD ST.", "27 ORCHARD"], ["19302-1.01", "546 WEST SIDE AVE.", "546 WEST SIDE"], ["18505-30", "444 BERGEN AVE.", "444 BERGEN"], ["11004-27.01", "128 BRUNSWICK ST.", "128 BRUNSWICK"], ["11009-10", "129 BRUNSWICK ST.", "129 BRUNSWICK"], ["11005-34", "110 BRUNSWICK ST.", "110 BRUNSWICK"], ["3701-48.01", "80 MANHATTAN AVE.", "80 MANHATTAN"], ["18704-16", "747 GRAND ST.", "747 GRAND"], ["18703-1.01", "424 ARLINGTON AVENUE", "424 ARLINGTON"], ["11402-23", "222 FIRST ST.", "222 FIRST"], ["11404-6", "225 BAY ST.", "225 BAY"], ["3903-25.01", "430 PALISADE AVE.", "430 PALISADE"], ["2801-26", "335 CENTRAL AVE.", "335 CENTRAL"], ["3001-45", "268 NEW YORK AVE", "268 NEW YORK"], ["21403-2.01", "201 RANDOLPH AVE.", "201 RANDOLPH"], ["6801-21", "76 ST. PAULS AVE.", "76 PAULS"], ["1505-55", "54 GRAHAM ST.", "54 GRAHAM"], ["3406-17.01", "143 ZABRISKIE ST.", "143 ZABRISKIE"], ["4404-7", "260 CENTRAL AVE.", "260 CENTRAL"], ["5901-1", "146 OAKLAND AVE.", "146 OAKLAND"], ["22402-19", "2132 KENNEDY BLVD.", "2132 KENNEDY"], ["3802-23", "52 CAMBRIDGE AVE.", "52 CAMBRIDGE"], ["4001-1", "100 PATERSON PLANK RD.", "100 PATERSON PLANK"], ["9902-25.01", "340 THIRD STREET", "340 THIRD"], ["9901-5", "375 FIFTH ST.", "375 FIFTH"], ["14602-24.01", "276 DUNCAN AVE.", "276 DUNCAN"]]

def post(b):
    for attempt in range(4):
        req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            print("   HTTP", e.code, "retry", attempt + 1); time.sleep(4 * (attempt + 1))
        except Exception as e:
            print("   ", e, "retry", attempt + 1); time.sleep(4 * (attempt + 1))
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


def matches(addr, num, street):
    a = (addr or "").upper().replace(".", "")
    m = re.match(r"\s*(\d+)", a)
    return bool(m) and m.group(1) == num and street.split()[0] in a

def main():
    jl, done_p = "energov_lookup3.jsonl", "energov_lookup3_done.txt"
    done = set(open(done_p).read().split("\n")) if os.path.exists(done_p) else set()
    out = open(jl, "a", encoding="utf-8")
    for i, (bl, address, kw) in enumerate(BUILDINGS, 1):
        if bl in done: continue
        num, street = kw.split(" ", 1)
        kept = 0
        for exact in (True, False):
            for page in range(1, 16):
                b = body(1, kw, exact=exact, size=100); b["PageNumber"] = page
                r = post(b); res = (r or {}).get("Result") or {}
                ents = res.get("EntityResults") or []
                hit = [e for e in ents if matches(e.get("AddressDisplay"), num, street)]
                for e in hit:
                    e["_block_lot"] = bl; e["_address"] = address; out.write(json.dumps(e) + "\n")
                kept += len(hit); time.sleep(PAUSE)
                if not ents or not hit or page >= (res.get("TotalPages") or 1): break
            if kept: break
        out.flush(); open(done_p, "a").write(bl + "\n")
        print("%3d/%d %-12s %-28s %d records" % (i, len(BUILDINGS), bl, address, kept))
    out.close()
    cols = ["_block_lot", "_address", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate",
            "ExpireDate", "CompleteDate", "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
    seen = {}
    for line in open(jl, encoding="utf-8"):
        e = json.loads(line); seen[(e["_block_lot"], e.get("CaseId") or e.get("CaseNumber"))] = e
    with open("energov_lookup3.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in seen.values(): w.writerow([e.get(c) for c in cols])
    print("\nDone:", len(seen), "records. Upload energov_lookup3.csv.")

if __name__ == "__main__":
    main()
