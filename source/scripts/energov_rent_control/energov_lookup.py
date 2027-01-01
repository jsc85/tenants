#!/usr/bin/env python3
"""Look up Jersey City permit and certificate-of-occupancy records for 175 buildings
(the rent-control list plus two test buildings) in the city's EnerGov portal.
Run:  python3 energov_lookup.py      (Windows: py energov_lookup.py)
Takes roughly 10-20 minutes. Writes energov_lookup.jsonl (raw records) and energov_lookup.csv (table).
If interrupted, run it again: it skips buildings already done. When it says Done, upload energov_lookup.csv
(and energov_lookup.jsonl if it is under 30 MB)."""
import json, os, re, time, csv, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6
BUILDINGS = [["13002-8", "144 STEUBEN ST.", "144 STEUBEN"], ["2401-9", "520 PALISADE AVE", "520 PALISADE"], ["12803-5", "95 WAYNE ST.", "95 WAYNE"], ["6304-14", "55 SKILLMAN AVE.", "55 SKILLMAN"], ["14301-3", "95 MONTGOMERY ST.", "95 MONTGOMERY"], ["12703-4", "190 COLUMBUS DR.", "190 COLUMBUS"], ["11404-1", "154-158 NEWARK AVE.", "154 NEWARK"], ["11403-20", "353 GROVE ST.", "353 GROVE"], ["18803-11", "380-390 ARLINGTON AVE.", "380 ARLINGTON"], ["18602-4", "568 COMMUNIPAW AVE.", "568 COMMUNIPAW"], ["14206-18", "174 GRAND ST.", "174 GRAND"], ["21001-28", "144 VIRGINIA AVE.", "144 VIRGINIA"], ["7701-6", "201 TONNELE AVENUE", "201 TONNELE"], ["12301-1", "364-366 SUMMIT AVE.", "364 SUMMIT"], ["12906-30", "46 MERCER ST", "46 MERCER"], ["15002-8.01", "712 BERGEN AVE.", "712 BERGEN"], ["14305-10", "108 SUSSEX ST.", "108 SUSSEX"], ["11404-3", "150 NEWARK AVE.", "150 NEWARK"], ["17101-24", "65 SUMMIT AVE.", "65 SUMMIT"], ["2804-27", "401-03 CENTRAL AVE.", "401 CENTRAL"], ["19301-40", "70 LEXINGTON AVE.", "70 LEXINGTON"], ["704-43", "204 NORTH ST.", "204 NORTH"], ["10704-9", "403-405 SUMMIT AVE.", "403 SUMMIT"], ["17801-45", "40 GIFFORD AVE.", "40 GIFFORD"], ["11113-24", "547 JERSEY AVE.", "547 JERSEY"], ["1508-18", "437 CENTRAL AVE.", "437 CENTRAL"], ["12705-1", "518 JERSEY AVE.", "518 JERSEY"], ["11405-12", "139 NEWARK AVE.", "139 NEWARK"], ["12906-41", "292 BARROW ST.", "292 BARROW"], ["10501-23", "252-254 SIP AVE.", "252 SIP"], ["13303-23", "22 GLENWOOD AVENUE", "22 GLENWOOD"], ["11107-10.01", "336 SECOND ST.", "336 SECOND"], ["5903-19", "7 LAIDLAW AVE.", "7 LAIDLAW"], ["12906-42", "294 BARROW ST.", "294 BARROW"], ["24901-2", "6 BERGEN AVE.", "6 BERGEN"], ["12308-1", "203 ACADEMY STREET", "203 ACADEMY"], ["2801-28", "329-331 CENTRAL AVE", "329 CENTRAL"], ["2201-17.01", "410 CENTRAL AVE.", "410 CENTRAL"], ["17003-7", "18-20 PARK ST.", "18 PARK"], ["5802-23", "241 PALISADE AVE.", "241 PALISADE"], ["9305-16", "122 CORBIN AVE.", "122 CORBIN"], ["5903-20", "5 LAIDLAW AVE.", "5 LAIDLAW"], ["17101-6", "64 PARK ST.", "64 PARK"], ["10503-5", "851 PAVONIA AVE.", "851 PAVONIA"], ["2802-30", "341 CENTRAL AVE.", "341 CENTRAL"], ["12203-41", "347-349 SUMMIT AVE.", "347 SUMMIT"], ["12906-44", "298 BARROW ST.", "298 BARROW"], ["12906-43", "296 BARROW ST.", "296 BARROW"], ["11401-3", "190 NEWARK AVE.", "190 NEWARK"], ["18702-14", "517 COMMUNIPAW AVE.", "517 COMMUNIPAW"], ["12301-9", "170 ACADEMY ST", "170 ACADEMY"], ["12703-14", "192 COLUMBUS DR.", "192 COLUMBUS"], ["3804-31", "100 SHERMAN AVE", "100 SHERMAN"], ["11004-8", "281 NEWARK AVE.", "281 NEWARK"], ["26801-5", "377 DANFORTH AVE", "377 DANFORTH"], ["4904-9", "141 BOORAEM AVE.", "141 BOORAEM"], ["4202-1", "260 LIBERTY AVE.", "260 LIBERTY"], ["23501-4", "85 BOSTWICK AVE.", "85 BOSTWICK"], ["12306-1", "15 VROOM ST.", "15 VROOM"], ["7804-1", "12-16 LIBERTY AVENUE", "12 LIBERTY"], ["13903-20", "52 BRIGHT ST.", "52 BRIGHT"], ["5401-16", "3199 KENNEDY BLVD.", "3199 KENNEDY"], ["19201-2", "93 ROOSEVELT AVE.", "93 ROOSEVELT"], ["2304-26", "565 PALISADE AVE.", "565 PALISADE"], ["12804-11", "289 BARROW ST.", "289 BARROW"], ["10704-10", "401 SUMMIT AVE.", "401 SUMMIT"], ["25901-18", "491-5 GARFIELD AVE.", "491 GARFIELD"], ["20503-51", "457-9 WEST SIDE AVE.", "457 WEST SIDE"], ["5603-1", "692-694 SUMMIT AVE", "692 SUMMIT"], ["23801-73", "404 STEGMAN PKWY.", "404 STEGMAN PKWY"], ["28802-44", "200 OCEAN AVE.", "200 OCEAN"], ["2605-33", "100 LINCOLN ST.", "100 LINCOLN"], ["12704-4.01", "191-193 NEWARK AVE.", "191 NEWARK"], ["12307-1", "41 VROOM ST.", "41 VROOM"], ["2801-29", "325 CENTRAL AVE.", "325 CENTRAL"], ["3903-8", "384 PALISADE AVE.", "384 PALISADE"], ["30106-1", "170 GARFIELD AVE.", "170 GARFIELD"], ["5101-1", "364-366 PALISADE AVE.", "364 PALISADE"], ["7903-47", "46 VAN REIPEN AVE.", "46 VAN REIPEN"], ["11305-10", "118 ERIE ST.", "118 ERIE"], ["7806-11", "159 TONNELE AVE.", "159 TONNELE"], ["12706-11", "517 JERSEY AVE.", "517 JERSEY"], ["3904-13", "228 OGDEN AVE.", "228 OGDEN"], ["23001-30", "161 BERGEN AVE.", "161 BERGEN"], ["16301-59", "142 DUNCAN AVE.", "142 DUNCAN"], ["16301-58", "140 DUNCAN AVE.", "140 DUNCAN"], ["26406-1", "1846-1854 KENNEDY BLVD.", "1846 KENNEDY"], ["12201-1", "524-526 MERCER ST.", "524 MERCER"], ["11206-21", "593 JERSEY AVE.", "593 JERSEY"], ["3902-39", "409 PALISADE AVE.", "409 PALISADE"], ["20003-28", "232 VAN HORNE ST.", "232 VAN HORNE"], ["20601-2", "325 UNION ST.", "325 UNION"], ["16701-26", "141 MONTICELLO AVE.", "141 MONTICELLO"], ["15203-27", "33-35 STORMS AVE.", "33 STORMS"], ["23501-45", "557 OCEAN AVE.", "557 OCEAN"], ["12203-40", "351-353 SUMMIT AVE.", "351 SUMMIT"], ["7808-14", "17 LIBERTY AVE.", "17 LIBERTY"], ["6808-16", "35 CONCORD ST.", "35 CONCORD"], ["6808-17", "33 CONCORD ST.", "33 CONCORD"], ["9405-14", "116 TONNELE AVE.", "116 TONNELE"], ["23403-25", "207 BAYVIEW AVE.", "207 BAYVIEW"], ["9405-15", "118 TONNELE AVE.", "118 TONNELE"], ["23501-10", "71 BOSTWICK AVE.", "71 BOSTWICK"], ["1504-27", "491 CENTRAL AVE.", "491 CENTRAL"], ["13501-17", "294 SUMMIT AVE.", "294 SUMMIT"], ["12705-9", "155 COLUMBUS DR.", "155 COLUMBUS"], ["15305-7", "45 CLIFTON PL.", "45 CLIFTON"], ["5906-22", "75 LAIDLAW AVE.", "75 LAIDLAW"], ["9301-23.03", "42 BROADWAY", "42 BROADWAY"], ["12107-17", "875 BERGEN AVE.", "875 BERGEN"], ["9405-13", "112 TONNELE AVE.", "112 TONNELE"], ["12107-18", "873 BERGEN AVE.", "873 BERGEN"], ["3001-42", "260 NEW YORK AVENUE", "260 NEW YORK"], ["1601-21", "482 CENTRAL AVE.", "482 CENTRAL"], ["15103-4", "37 BALDWIN AVE.", "37 BALDWIN"], ["6001-7", "212 PALISADE AVE.", "212 PALISADE"], ["23302-28", "103-107 ARLINGTON AVE.", "103 ARLINGTON"], ["2005-10", "3513 KENNEDY BLVD.", "3513 KENNEDY"], ["9603-2", "103 MAGNOLIA AVE.", "103 MAGNOLIA"], ["5403-13", "3163 KENNEDY BLVD.", "3163 KENNEDY"], ["3902-20", "236 NEW YORK AVE.", "236 NEW YORK"], ["24801-14", "79 BERGEN AVE.", "79 BERGEN"], ["2203-41", "86 SOUTH STREET", "86 SOUTH"], ["5803-30", "20 JEFFERSON AVE.", "20 JEFFERSON"], ["24801-15", "77 BERGEN AVE.", "77 BERGEN"], ["1506-3", "155 CONGRESS ST.", "155 CONGRESS"], ["5801-39", "6 WEBSTER AVE.", "6 WEBSTER"], ["27002-9", "3 PARNELL PL.", "3 PARNELL"], ["20601-31.01", "2275 KENNEDY BLVD.", "2275 KENNEDY"], ["23405-8", "141-145 BOSTWICK AVE.", "141 BOSTWICK"], ["3601-45", "933 SUMMIT AVE.", "933 SUMMIT"], ["2904-10", "213 WEBSTER AVE.", "213 WEBSTER"], ["23903-13", "91 BERGEN AVE.", "91 BERGEN"], ["28502-23", "1611 KENNEDY BLVD.", "1611 KENNEDY"], ["4701-19", "3188 KENNEDY BLVD.", "3188 KENNEDY"], ["23501-8", "77 BOSTWICK AVE.", "77 BOSTWICK"], ["12307-13", "111 BALDWIN AVE.", "111 BALDWIN"], ["13402-6", "860 BERGEN AVE.", "860 BERGEN"], ["20803-4", "75 CLARKE AVE.", "75 CLARKE"], ["24901-5", "16 BERGEN AVE.", "16 BERGEN"], ["2301-35", "271 WEBSTER AVE.", "271 WEBSTER"], ["16803-67", "70 BELMONT AVE.", "70 BELMONT"], ["18503-28", "10 SIEDLER ST.", "10 SIEDLER"], ["22202-12", "289 GRANT AVE.", "289 GRANT"], ["802-43", "42 POPLAR ST.", "42 POPLAR"], ["12001-32", "116 STUYVESANT AVE.", "116 STUYVESANT"], ["23001-12", "2034 KENNEDY BLVD.", "2034 KENNEDY"], ["23703-2", "12 RANDOLPH AVE.", "12 RANDOLPH"], ["4905-17", "88 RESERVOIR AVE.", "88 RESERVOIR"], ["2003-21", "441 LIBERTY AVE.", "441 LIBERTY"], ["3901-22", "395 PALISADE AVE.", "395 PALISADE"], ["504-22", "585 CENTRAL AVE.", "585 CENTRAL"], ["19503-33", "61 OAK ST.", "61 OAK"], ["15802-33", "54 MONITOR ST.", "54 MONITOR"], ["15203-21", "41-43 STORMS AVE.", "41 STORMS"], ["10404-18", "1031 WEST SIDE AVE.", "1031 WEST SIDE"], ["5906-2", "47 LAIDLAW AVE.", "47 LAIDLAW"], ["15201-41", "19 ORCHARD ST.", "19 ORCHARD"], ["23502-18", "145 WILKINSON AVE.", "145 WILKINSON"], ["23103-14", "191 MYRTLE AVE.", "191 MYRTLE"], ["21201-5", "711 OCEAN AVE.", "711 OCEAN"], ["21201-4", "713 OCEAN AVE.", "713 OCEAN"], ["20002-7", "229 VAN HORNE ST.", "229 VAN HORNE"], ["27205-31", "42 RUTGERS AVE.", "42 RUTGERS"], ["25802-38", "90 ARMSTRONG AVE.", "90 ARMSTRONG"], ["1402-22", "1103 SUMMIT AVE.", "1103 SUMMIT"], ["18103-48", "236 LEXINGTON AVE.", "236 LEXINGTON"], ["27103-38", "7 RUTGERS AVE.", "7 RUTGERS"], ["5906-31", "57 LAIDLAW AVE.", "57 LAIDLAW"], ["506-6", "1195 SUMMIT AVE.", "1195 SUMMIT"], ["503-22", "591 CENTRAL AVE.", "591 CENTRAL"], ["15203-37", "21 STORMS AVE.", "21 STORMS"], ["3002-13", "454 PALISADE AVE.", "454 PALISADE"], ["17505-4.01", "323 PINE ST.", "323 PINE"], ["26801-6.01", "373 DANFORTH AVE.", "373 DANFORTH"]]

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
    jl, done_p = "energov_lookup.jsonl", "energov_lookup_done.txt"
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
    with open("energov_lookup.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in seen.values(): w.writerow([e.get(c) for c in cols])
    print("\nDone:", len(seen), "records. Upload energov_lookup.csv.")

if __name__ == "__main__":
    main()
