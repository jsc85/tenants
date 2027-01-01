#!/usr/bin/env python3
"""Look up Jersey City permit, inspection and certificate-of-occupancy records for the population model:
78 buildings -- every project the model counts as under construction or on fixed dates, plus large buildings (50+ homes)
finished 2023-2026 -- in the city's EnerGov portal.
Run:  python3 energov_pipeline.py      (Windows: py energov_pipeline.py)
Takes roughly 15-30 minutes. Searches each address and each tax parcel. If interrupted, run it again: it skips
buildings already done.
At the end it writes energov_pipeline_upload.zip, which holds energov_pipeline.jsonl (all raw records, needed) and
energov_pipeline.csv. Upload the zip."""
import json, os, re, time, csv, zipfile, urllib.request, urllib.error

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US", "User-Agent": "Mozilla/5.0 (personal research download)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6
# [block_lot, name, group, homes, address keywords, tax parcels]
BUILDINGS = [["8001-16", "8-16 Lott Street & 625-639 Newark Avenue", "pipeline", 1049, ["8 LOTT", "625 NEWARK", "629 NEWARK"], ["0906_8001_16", "0906_8001_17", "0906_8001_18", "0906_8001_19"]], ["14505-1", "55 Hudson Street", "pipeline", 1017, ["55 HUDSON"], ["0906_14505_1"]], ["14502-13", "50 HUDSON ST.", "pipeline", 924, ["50 HUDSON"], ["0906_14502_13"]], ["15802-3", "Liberty State Park station park-and-ride (NJ Trans", "pipeline", 900, ["281 JOHNSTON"], ["0906_15802_3", "0906_15802_4", "0906_15802_6", "0906_15802_22"]], ["7905-10", "547-559 Summit Avenue, 594 Pavonia Avenue, 9-11 Va", "pipeline", 863, ["555 SUMMIT", "547 SUMMIT", "594 PAVONIA"], ["0906_7905_10", "0906_7905_11", "0906_7905_5", "0906_7905_6"]], ["10601-43", "2859-2873 Kennedy Blvd", "pipeline", 840, ["2861 KENNEDY", "2859 KENNEDY", "2873 KENNEDY"], ["0906_10601_43", "0906_10601_44", "0906_10601_45", "0906_10601_46"]], ["11603-3.02", "400-420 Marin Boulevard", "pipeline", 802, ["99 PROVOST", "420 MARIN", "400 MARIN"], ["0906_11603_3.02", "0906_11603_3.03", "0906_11603_47.02", "0906_11603_47.03"]], ["11603-29", "20 COLUMBUS DR.", "pipeline", 800, ["20 COLUMBUS"], ["0906_11603_29"]], ["7904-1.03", "25 VAN REIPEN AVE.", "pipeline", 696, ["25 VAN REIPEN"], ["0906_7904_1.03"]], ["6003-1.01", "290 COLES ST.", "pipeline", 682, ["290 COLES"], ["0906_6003_1.01", "0906_6003_2.03"]], ["10704-38.01", "11, 17, 19, 21, 23, 25-29 Cottage Street Review Pl", "pipeline", 622, ["25 COTTAGE", "11 COTTAGE"], ["0906_10704_38.01", "0906_7903_20.01"]], ["7903-17.01", "35-43 Cottage Street", "pipeline", 576, ["35 COTTAGE", "43 COTTAGE"], ["0906_7903_17.01"]], ["7302-3.21", "20 LONG SLIP", "pipeline", 528, ["20 LONG SLIP"], ["0906_7302_3.21"]], ["21504-4.04", "189 PHILLIP ST.", "pipeline", 500, ["189 PHILLIP"], ["0906_21504_4.04"]], ["9301-30.01", "1075 WEST SIDE AVE.", "pipeline", 477, ["1075 WEST SIDE"], ["0906_9301_30.01"]], ["21701-13.01", "Westview (80 Water St / 39 Mallory Ave, Bushburg),", "pipeline", 473, ["80 WATER", "39 MALLORY"], ["0906_21701_13.01", "0906_21701_1"]], ["7904-14.02", "8 HOMESTEAD PL.", "pipeline", 432, ["8 HOMESTEAD"], ["0906_7904_14.02"]], ["21901.01-4.01", "Bayfront Phase 2, Cove Point (BRP Cove Point)", "pipeline", 380, ["COVE POINT"], ["0906_21901.01_4.01"]], ["6304-4.01", "3089 KENNEDY BLVD.", "pipeline", 373, ["3089 KENNEDY", "3085 KENNEDY"], ["0906_6304_4.01", "0906_6304_4.02"]], ["21701-18", "212-230 Culver Ave (TAY Investments)", "pipeline", 365, ["212 CULVER", "230 CULVER"], ["0906_21701_18", "0906_21701_19.01"]], ["6903-2.01", "325 FIFTEENTH ST.", "pipeline", 338, ["325 FIFTEENTH"], ["0906_6903_2.01"]], ["21501.02-1.01", "Canal Crossing Phase 1 (900 Garfield Ave, Boraie)", "pipeline", 293, ["900 GARFIELD"], ["0906_21501.02_1.01", "0906_21501_20.01", "0906_21501_19.01"]], ["21501-18.01", "Canal Crossing Phase 2 (Garfield Ave, Boraie)", "pipeline", 215, ["880 GARFIELD"], ["0906_21501_18.01"]], ["9405-11.01", "96-110 Tonnele Avenue", "pipeline", 197, ["96 TONNELE", "110 TONNELE"], ["0906_9405_11.01"]], ["15201-64.01", "201 SUMMIT AVE.", "pipeline", 86, ["201 SUMMIT"], ["0906_15201_64.01"]], ["7902-33.01", "685 NEWARK AVE.", "pipeline", 49, ["685 NEWARK"], ["0906_7902_33.01"]], ["12203-57.01", "72-76 Vroom Street", "pipeline", 42, ["72 VROOM"], ["0906_12203_57.01"]], ["5705-26.01", "121 OAKLAND AVE.", "pipeline", 18, ["121 OAKLAND"], ["0906_5705_26.01"]], ["15003-20", "250 Fairmount Ave", "pipeline", 16, ["250 FAIRMOUNT"], ["0906_15003_20"]], ["11614-1", "310 Washington St, phase 1 (Greene & Pearl)", "pipeline", 625, ["310 WASHINGTON"], ["0906_11614_1"]], ["7903-1.02", "2966 Kennedy Blvd (56-story tower by the PATH)", "pipeline", 542, ["2966 KENNEDY"], ["0906_7903_1.02"]], ["7905-5", "547 Summit Ave (Homestead Market phase 2)", "pipeline", 654, ["547 SUMMIT"], ["0906_7905_5"]], ["10704-2.01", "425 SUMMIT AVE.", "built 2024", 390, ["425 SUMMIT"], ["0906_10704_2.01"]], ["10704-7.01", "411 SUMMIT AVE.", "built 2023", 148, ["411 SUMMIT"], ["0906_10704_7.01"]], ["10802-11.01", "39 HIGH ST.", "built 2023", 83, ["39 HIGH"], ["0906_10802_11.01"]], ["11502-6", "43 PROVOST ST.", "built 2023", 84, ["43 PROVOST"], ["0906_11502_6"]], ["11506-2.01", "155 BAY STREET", "built 2024", 258, ["155 BAY"], ["0906_11506_2.01"]], ["11507-6.01", "180 MORGAN ST.", "built 2023", 482, ["180 MORGAN"], ["0906_11507_6.01"]], ["11905-1", "271 SIP AVE.", "built 2023", 60, ["271 SIP"], ["0906_11905_1"]], ["12107-25.01", "857 BERGEN AVE", "built 2025", 51, ["857 BERGEN"], ["0906_12107_25.01"]], ["12308-11.01", "179 ACADEMY ST.", "built 2025", 50, ["179 ACADEMY"], ["0906_12308_11.01"]], ["12901-1.05", "139 COLUMBUS DR.", "built 2025", 50, ["139 COLUMBUS"], ["0906_12901_1.05"]], ["13601-12", "201 CORNELISON AVE.", "built 2024", 62, ["201 CORNELISON"], ["0906_13601_12"]], ["13803-1.01", "26 BROOK ST.", "built 2025", 80, ["26 BROOK"], ["0906_13803_1.01"]], ["15003-18.01", "99 STORMS AVE.", "built 2024", 50, ["99 STORMS"], ["0906_15003_18.01"]], ["15004-15.01", "55 ORCHARD ST.", "built 2024", 285, ["55 ORCHARD"], ["0906_15004_15.01"]], ["15305-6.03", "144 SUMMIT AVE.", "built 2023", 99, ["144 SUMMIT"], ["0906_15305_6.03"]], ["15801-49.01", "270 JOHNSTON AVE.", "built 2024", 169, ["270 JOHNSTON"], ["0906_15801_49.01"]], ["15906-1", "215 GROVE ST.", "built 2024", 193, ["215 GROVE"], ["0906_15906_1"]], ["16703-8.03", "43 FAIRVIEW AVE.", "built 2024", 92, ["43 FAIRVIEW"], ["0906_16703_8.03"]], ["17003-8.01", "506 COMMUNIPAW AVE.", "built 2025", 71, ["506 COMMUNIPAW"], ["0906_17003_8.01"]], ["17504-20.02", "130 MONITOR ST.", "built 2025", 140, ["130 MONITOR"], ["0906_17504_20.02"]], ["17505-10", "307 PINE ST.", "built 2023", 51, ["307 PINE"], ["0906_17505_10"]], ["17505-17.01", "412 WHITON ST.", "built 2024", 56, ["412 WHITON"], ["0906_17505_17.01"]], ["17506-11", "342 JOHNSTON AVE.", "built 2026", 55, ["342 JOHNSTON"], ["0906_17506_11"]], ["18206-5.01", "873 COMMUNIPAW AVE.", "built 2025", 65, ["873 COMMUNIPAW"], ["0906_18206_5.01"]], ["18206-8.01", "857 COMMUNIPAW AVE.", "built 2025", 90, ["857 COMMUNIPAW"], ["0906_18206_8.01"]], ["20403-1.01", "674 ROUTE 440", "built 2025", 218, ["674 ROUTE 440"], ["0906_20403_1.01"]], ["22102-8.01", "187 CULVER AVE.", "built 2025", 60, ["187 CULVER"], ["0906_22102_8.01"]], ["22103-1", "49 FISK ST.", "built 2024", 337, ["49 FISK"], ["0906_22103_1"]], ["22202-3.01", "340 WEST SIDE AVE.", "built 2023", 60, ["340 WEST SIDE"], ["0906_22202_3.01"]], ["2602-20.01", "3443 KENNEDY BLVD.", "built 2024", 60, ["3443 KENNEDY"], ["0906_2602_20.01"]], ["27503-16.01", "190 CHAPEL AVE. EAST", "built 2025", 401, ["190 CHAPEL AVE EAST"], ["0906_27503_16.01"]], ["6001-36", "3 NEW YORK AVE.", "built 2024", 336, ["3 NEW YORK"], ["0906_6001_36"]], ["6701-21.01", "626 SUMMIT AVE.", "built 2026", 202, ["626 SUMMIT"], ["0906_6701_21.01"]], ["6903-3.04", "316 FIFTEENTH ST.", "built 2026", 140, ["316 FIFTEENTH"], ["0906_6903_3.04"]], ["7302-3.13", "30 PARK LANE NORTH", "built 2024", 385, ["30 PARK LANE NORTH"], ["0906_7302_3.13"]], ["7902-43.01", "28 COTTAGE ST.", "built 2024", 166, ["28 COTTAGE"], ["0906_7902_43.01"]], ["7903-38.01", "26 VAN REIPEN AVE.", "built 2023", 235, ["26 VAN REIPEN"], ["0906_7903_38.01"]], ["7905-20.01", "9 HOMESTEAD PL", "built 2023", 432, ["9 HOMESTEAD"], ["0906_7905_20.01"]], ["8101-28.01", "632 NEWARK AVE.", "built 2025", 576, ["632 NEWARK"], ["0906_8101_28.01"]], ["8203-1.01", "32 OAKLAND AVE.", "built 2023", 297, ["32 OAKLAND"], ["0906_8203_1.01"]], ["8203-11", "345 BALDWIN AVE.", "built 2024", 116, ["345 BALDWIN"], ["0906_8203_11"]], ["9301-18", "161 VAN WAGENEN AVE.", "built 2024", 124, ["161 VAN WAGENEN"], ["0906_9301_18"]], ["9501-18", "505 SUMMIT AVE.", "built 2026", 607, ["505 SUMMIT"], ["0906_9501_18"]], ["9501-23", "2-38 JOURNAL SQ", "built 2026", 1723, ["30 JOURNAL", "2 JOURNAL", "38 JOURNAL"], ["0906_9501_23"]], ["9501-4.01", "MAGNOLIA & PAVONIA AVE", "built 2024", 598, ["615 PAVONIA", "605 PAVONIA", "595 PAVONIA"], ["0906_9501_4.01"]], ["9606-29.01", "532 SUMMIT AVE.", "built 2024", 317, ["532 SUMMIT"], ["0906_9606_29.01"]]]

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



def keep(e, kw, parcels):
    if str(e.get("MainParcel") or "") in parcels: return "parcel"
    a = re.sub(r"[.,]", "", (e.get("AddressDisplay") or "").upper())
    m = re.match(r"\s*(\d+)\s+(.*)", kw)
    if m:
        num, street = m.group(1), m.group(2).split()[0]
        n = re.match(r"\s*(\d+)(?:\s*-\s*(\d+))?", a)
        if n and street in a:
            lo = int(n.group(1)); hi = int(n.group(2)) if n.group(2) else lo
            if lo <= int(num) <= max(lo, hi): return "address"
        return None
    words = kw.split()
    text = " ".join(str(e.get(k) or "") for k in ("AddressDisplay", "ProjectName", "Description")).upper()
    return "name" if all(w in text for w in words) else None

def main():
    jl, done_p = "energov_pipeline.jsonl", "energov_pipeline_done.txt"
    done = set(open(done_p).read().split("\n")) if os.path.exists(done_p) else set()
    out = open(jl, "a", encoding="utf-8")
    for i, (bl, name, group, homes, kws, parcels) in enumerate(BUILDINGS, 1):
        if bl + "|" + name in done: continue
        got = {}
        print("%3d/%d %s %s ..." % (i, len(BUILDINGS), bl, name[:45]), flush=True)
        for kw in kws + parcels:
            for page in range(1, 21):
                b = body(1, kw, exact=False, size=100); b["PageNumber"] = page
                r = post(b); res = (r or {}).get("Result") or {}
                ents = res.get("EntityResults") or []
                hit = 0
                for e in ents:
                    how = keep(e, kw, parcels)
                    if how:
                        k = e.get("CaseId") or e.get("CaseNumber")
                        if k not in got:
                            e["_block_lot"], e["_name"], e["_group"], e["_homes"], e["_matched_by"] = bl, name, group, homes, how + ": " + kw
                            got[k] = e; out.write(json.dumps(e) + "\n")
                        hit += 1
                time.sleep(PAUSE)
                print("      %s page %d: %d kept (%d so far)" % (kw, page, hit, len(got)), flush=True)
                if not ents or not hit or page >= (res.get("TotalPages") or 1): break
        out.flush(); open(done_p, "a").write(bl + "|" + name + "\n")
        print("%3d/%d %-14s %-45s %d records" % (i, len(BUILDINGS), bl, name[:45], len(got)))
    out.close()
    cols = ["_block_lot", "_name", "_group", "_homes", "_matched_by", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus",
            "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate", "FinalDate", "AddressDisplay", "MainParcel", "ProjectName",
            "Description", "CaseId"]
    seen = {}
    for line in open(jl, encoding="utf-8"):
        e = json.loads(line); seen[(e["_block_lot"], e["_name"], e.get("CaseId") or e.get("CaseNumber"))] = e
    with open("energov_pipeline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in seen.values(): w.writerow([e.get(c) for c in cols])
    with zipfile.ZipFile("energov_pipeline_upload.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(jl); z.write("energov_pipeline.csv")
    print("\nDone:", len(seen), "records. Upload energov_pipeline_upload.zip (it includes the jsonl).")

if __name__ == "__main__":
    main()
