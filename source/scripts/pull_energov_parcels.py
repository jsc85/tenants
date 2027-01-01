"""EnerGov parcel lookups for a short target list (lot_id, address columns): every record on each parcel (keyword
0906_<block>_<lot>, kept only when MainParcel matches): permits, certificates of occupancy, inspections, rent-control
exemption cases (RCE-), code cases. Same ground rules as pull_city_code_cases.py: one request every 1 s, honest
User-Agent, every response cached (energov_cache/), stops at the first error, re-running resumes.
Usage:   python pull_energov_parcels.py energov_parcel_targets_new_buildings_2026-11-26.csv [--limit 5] [--pages 5]
         (--pages N reads up to N pages of 100 records per parcel; the default 5 stops at 500, so large towers need more)
Output:  energov_pull/<targets name>_records.csv   one row per record found
         energov_pull/<targets name>_done.csv      every lot searched (including those with 0 records)
Needs:   Python 3 only. Self-contained: the EnerGov client code is included below (no other file needed)."""
import types
import json, time, urllib.request, urllib.error

BASE = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api"
HEAD = {"Accept": "application/json, text/plain, */*", "tenantid": "1", "tenantname": "JerseyCityNJProd",
        "tyler-tenanturl": "JerseyCityNJProd", "tyler-tenant-culture": "en-US",
        "User-Agent": "JerseyCityHousingResearch/1.0 (tenant nonprofit research; targeted lookups)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net", "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 0.6  # seconds between requests; the portal slows to 3-10 s per request under load and sometimes answers 401 (retry)

def _req(url, data=None, headers=None, timeout=120, raw=False):
    h = dict(HEAD); h.update(headers or {})
    if data is not None: h["Content-Type"] = "application/json;charset=UTF-8"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=h,
                                         method="POST" if data is not None else "GET")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read(); return b if raw else json.loads(b.decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            time.sleep(4 * (attempt + 1))
    return None

# The search body must carry every criteria object, even unused ones, or the server answers 500.
_PLAN = "PlanNumber PlanTypeId PlanWorkclassId PlanStatusId ProjectName ApplyDateFrom ApplyDateTo ExpireDateFrom ExpireDateTo CompleteDateFrom CompleteDateTo Address Description SearchMainAddress ContactId ParcelNumber TypeId WorkClassIds ExcludeCases EnableDescriptionSearch".split()
_PERMIT = "PermitNumber PermitTypeId PermitWorkclassId PermitStatusId ProjectName IssueDateFrom IssueDateTo Address Description ExpireDateFrom ExpireDateTo FinalDateFrom FinalDateTo ApplyDateFrom ApplyDateTo SearchMainAddress ContactId TypeId WorkClassIds ParcelNumber ExcludeCases EnableDescriptionSearch".split()
_INSP = "Keyword ExactMatch Complete InspectionNumber InspectionTypeId InspectionStatusId RequestDateFrom RequestDateTo ScheduleDateFrom ScheduleDateTo Address SearchMainAddress ContactId TypeId WorkClassIds ParcelNumber DisplayCodeInspections ExcludeCases ExcludeFilterModules HiddenInspectionTypeIDs".split()
_CODE = "Keyword ExactMatch CodeCaseNumber CodeCaseTypeId CodeCaseStatusId ProjectName OpenedDateFrom OpenedDateTo ClosedDateFrom ClosedDateTo Address ParcelNumber Description SearchMainAddress RequestId ExcludeCases ContactId".split()
_REQ = "Keyword ExactMatch SearchModule FilterModule RequestNumber RequestTypeId RequestStatusId ProjectName EnteredDateFrom EnteredDateTo DeadlineDateFrom DeadlineDateTo CompleteDateFrom CompleteDateTo Address ParcelNumber SearchMainAddress".split()
_BL = "LicenseNumber LicenseTypeId LicenseClassId LicenseStatusId BusinessStatusId LicenseYear ApplicationDateFrom ApplicationDateTo IssueDateFrom IssueDateTo ExpirationDateFrom ExpirationDateTo SearchMainAddress CompanyTypeId CompanyName BusinessTypeId Description CompanyOpenedDateFrom CompanyOpenedDateTo CompanyClosedDateFrom CompanyClosedDateTo LastAuditDateFrom LastAuditDateTo ParcelNumber Address TaxID DBA ExcludeCases TypeId WorkClassIds ContactId".split()
_PL = "LicenseNumber HolderFirstName HolderMiddleName HolderLastName HolderCompanyName LicenseTypeId LicenseClassId LicenseStatusId IssueDateFrom IssueDateTo ExpirationDateFrom ExpirationDateTo ApplicationDateFrom ApplicationDateTo Address MainParcel SearchMainAddress ExcludeCases TypeId WorkClassIds ContactId".split()
_PROJ = "ProjectNumber ProjectName Address ParcelNumber StartDateFrom StartDateTo ExpectedEndDateFrom ExpectedEndDateTo CompleteDateFrom CompleteDate Description SearchMainAddress ContactId TypeId ExcludeCases".split()

def _crit(keys):
    d = {}
    for k in keys:
        if k in ("TypeId", "WorkClassIds", "ExcludeCases", "ExcludeFilterModules"): d[k] = []
        elif k in ("SearchMainAddress", "ExactMatch", "DisplayCodeInspections", "EnableDescriptionSearch"): d[k] = False
        else: d[k] = None
    d.update({"PageNumber": 0, "PageSize": 0, "SortBy": None, "SortAscending": False}); return d

def search(keyword, exact=False, page=1, size=100):
    """Global keyword search (module 1 = all record types). Returns (records, total_pages, counts).
    Matching is fuzzy and relevance-sorted; date filters in the criteria are ignored by the server."""
    body = {"Keyword": keyword, "ExactMatch": exact, "SearchModule": 1, "FilterModule": 1, "SearchMainAddress": False,
            "PlanCriteria": _crit(_PLAN), "PermitCriteria": _crit(_PERMIT), "InspectionCriteria": _crit(_INSP),
            "CodeCaseCriteria": _crit(_CODE), "RequestCriteria": _crit(_REQ), "BusinessLicenseCriteria": _crit(_BL),
            "ProfessionalLicenseCriteria": _crit(_PL), "LicenseCriteria": _crit(_BL + "HolderFirstName HolderMiddleName HolderLastName MainParcel".split()),
            "ProjectCriteria": _crit(_PROJ), "ExcludeCases": None, "HiddenInspectionTypeIDs": None,
            "PageNumber": page, "PageSize": size, "SortBy": "relevance", "SortAscending": True}
    r = _req(BASE + "/energov/search/search", body) or {}
    res = r.get("Result") or {}
    return res.get("EntityResults") or [], res.get("TotalPages") or 0, {k: v for k, v in res.items() if k.endswith("Found")}

def get_case(case_number):
    """Exact lookup of one record by its number (e.g. CO-2025-000301, RCE-000887-2023, P2025-0067, B-26-1570)."""
    recs, _, _ = search(case_number, exact=True, size=10)
    return next((e for e in recs if e.get("CaseNumber") == case_number), None)

def list_attachments(case_id, module_id=2):
    """Files attached to a record, by its CaseId (GUID). module_id 2 worked for permits, certificates of occupancy
    and plan cases (site plans, GDAs); 4 worked for rent-control exemptions (license records)."""
    r = _req(f"{BASE}/energov/entity/attachments/search/entityattachments/{case_id}/{module_id}/true") or {}
    return ((r.get("Result") or {}).get("Attachments")) or [] if r.get("Success") else []

def download_attachment(attachment_id, path):
    """Two steps, as the web app does: metadata (gives FileToken and size), then a byte-range download."""
    h = {"FileID": attachment_id, "FileToken": "", "DownloadProvider": "attachment", "FileType": "attachment",
         "Tyler-TenantUrl": "JerseyCityNJProd", "Tyler-Tenant-Culture": "en-US", "AllowViewCorrection": "false"}
    meta = _req(BASE + "/energov/attachments/metadata/", headers=h) or {}
    res = meta.get("Result") or {}
    if not res: return None
    h["FileToken"] = res["FileToken"]; size = res["FileSize"]; data = b""
    while len(data) < size:
        h["range"] = f"bytes={len(data)}-{min(size, len(data) + 4 * 1048576) - 1}"
        chunk = _req(BASE + "//energov/attachments/rangedownload/", headers=h, raw=True)
        if not chunk: break
        data += chunk
    open(path, "wb").write(data); return res["FileName"], len(data)

eg = types.SimpleNamespace(search=search)

import csv, json, os, sys, time
src = sys.argv[1]; name = os.path.splitext(os.path.basename(src))[0]
limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
PAGES = int(sys.argv[sys.argv.index("--pages") + 1]) if "--pages" in sys.argv else 5   # 100 records a page; 5 = the first 500
FIELDS = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate",
          "FinalDate", "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
os.makedirs("energov_cache", exist_ok=True); os.makedirs("energov_pull", exist_ok=True)
rows = list(csv.DictReader(open(src, encoding="utf-8")))
done_f = f"energov_pull/{name}_done.csv"
done = {r["lot_id"] for r in csv.DictReader(open(done_f, encoding="utf-8"))} if os.path.exists(done_f) else set()
rec_f = f"energov_pull/{name}_records.csv"
new_rec = not os.path.exists(rec_f)
R = csv.writer(open(rec_f, "a", newline="", encoding="utf-8")); D = csv.writer(open(done_f, "a", newline="", encoding="utf-8"))
if new_rec: R.writerow(["_block_lot", "_address"] + FIELDS)
if not done: D.writerow(["lot_id", "address", "records"])
n = 0
for r in rows:
    lot = r["lot_id"]
    if lot in done: continue
    if limit is not None and n >= limit: break
    b, l = lot.split("-", 1); par = f"0906_{b}_{l}"; fn = f"energov_cache/parcel_{par}.json" if PAGES == 5 else f"energov_cache/parcel_{par}_p{PAGES}.json"
    if os.path.exists(fn):
        recs = json.load(open(fn))
    else:
        recs = []
        for page in range(1, PAGES + 1):
            try:
                res, tp, _ = eg.search(par, page=page)
            except Exception as e:
                print("STOP", par, e); sys.exit(1)
            if res is None: print("STOP no answer for", par); sys.exit(1)
            keep = [x for x in res if (x.get("MainParcel") or "") == par]
            recs += keep; time.sleep(1)
            if page >= (tp or 1) or not keep: break
        json.dump(recs, open(fn, "w"))
    for x in recs: R.writerow([lot, r["address"]] + [x.get(k, "") for k in FIELDS])
    D.writerow([lot, r["address"], len(recs)]); n += 1
    print(n, lot, r["address"][:28], len(recs), flush=True)
print("done:", n, "lots searched this run")
