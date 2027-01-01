#!/usr/bin/env python3
"""Download Jersey City planning / zoning cases (and optionally permits) from the city's EnerGov self-service portal
(jerseycitynj-energovpub.tylerhost.net), using the same public search the website uses. Run on your own computer:

    python3 get_energov.py              # all plan cases (Zoning Board, Planning Board, etc.), 2015 to today
    python3 get_energov.py --permits    # also construction permits and certificates of occupancy (much larger)
    python3 get_energov.py --from 2019  # change the start year

Needs only Python 3 (no packages). Writes a folder "energov" next to this script:
  discovery.json      what each search module returned (for checking)
  plans.jsonl         one JSON line per plan case (number, type, status, dates, address, parcel, description)
  plans.csv           the same as a table
  permits.jsonl/.csv  with --permits
It searches month by month (week by week for permits) and pages through the results, pausing between requests.
Then zip the "energov" folder and upload it to the chat. Re-running skips months already downloaded.
"""
import csv, json, os, sys, time, datetime, urllib.request

BASE = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json", "tenantid": "1",
        "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd", "tyler-tenant-culture": "en-US",
        "User-Agent": "Mozilla/5.0 (personal research download)"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "energov")
PAUSE = 0.6

def crit(extra=None):
    c = {k: None for k in ["PlanNumber", "PlanTypeId", "PlanWorkclassId", "PlanStatusId", "ProjectName", "ApplyDateFrom", "ApplyDateTo",
                           "ExpireDateFrom", "ExpireDateTo", "CompleteDateFrom", "CompleteDateTo", "Address", "Description", "ContactId",
                           "ParcelNumber", "TypeId", "WorkClassIds", "ExcludeCases", "SortBy"]}
    c.update(SearchMainAddress=False, EnableDescriptionSearch=False, PageNumber=0, PageSize=0, SortAscending=False)
    c.update(extra or {}); return c

def pcrit(extra=None):
    c = {k: None for k in ["PermitNumber", "PermitTypeId", "PermitWorkclassId", "PermitStatusId", "ProjectName", "IssueDateFrom", "IssueDateTo",
                           "Address", "Description", "ExpireDateFrom", "ExpireDateTo", "FinalDateFrom", "FinalDateTo", "ApplyDateFrom",
                           "ApplyDateTo", "ContactId", "TypeId", "WorkClassIds", "ParcelNumber", "ExcludeCases", "SortBy"]}
    c.update(SearchMainAddress=False, EnableDescriptionSearch=False, PageNumber=0, PageSize=0, SortAscending=False)
    c.update(extra or {}); return c

def body(module, page, size=100, keyword="", plan=None, permit=None):
    return {"Keyword": keyword, "ExactMatch": False, "SearchModule": module, "FilterModule": module, "SearchMainAddress": False,
            "PlanCriteria": crit(plan), "PermitCriteria": pcrit(permit), "InspectionCriteria": {}, "CodeCaseCriteria": {},
            "RequestCriteria": {}, "BusinessLicenseCriteria": {}, "ProfessionalLicenseCriteria": {}, "LicenseCriteria": {},
            "ProjectCriteria": {}, "ExcludeCases": None, "HiddenInspectionTypeIDs": None, "PageNumber": page, "PageSize": size,
            "SortBy": None, "SortAscending": True}

def post(b):
    for attempt in range(4):
        try:
            req = urllib.request.Request(BASE, data=json.dumps(b).encode(), headers=HEAD, method="POST")
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            print("   retry", attempt + 1, "-", e); time.sleep(4 * (attempt + 1))
    return None

def discover():
    """Find which module number returns plan cases and which returns permits."""
    found = {}
    for m in range(0, 13):
        r = post(body(m, 1, 5, keyword="Z2025"))
        res = (r or {}).get("Result") or {}
        ents = res.get("EntityResults") or []
        found[m] = {"counts": {k: v for k, v in res.items() if k.endswith("Found")},
                    "first": [(e.get("CaseNumber"), e.get("CaseType")) for e in ents[:3]]}
        print("module", m, found[m]["counts"].get("PlansFound"), found[m]["first"][:2])
        time.sleep(PAUSE)
    json.dump(found, open(os.path.join(OUT, "discovery.json"), "w"), indent=1)
    plan_m = next((m for m, v in found.items() if v["first"] and all(str(c or "").upper().startswith(("Z", "P")) for c, _ in v["first"])), None)
    permit_m = next((m for m, v in found.items() if v["first"] and any("Permit" in str(t or "") for _, t in v["first"])), None)
    return plan_m, permit_m

def windows(start, step_days):
    d = datetime.date(start, 1, 1); today = datetime.date.today()
    while d <= today:
        e = min(d + datetime.timedelta(days=step_days - 1), today)
        yield d, e; d = e + datetime.timedelta(days=1)

def pull(kind, module, start, step):
    path = os.path.join(OUT, kind + ".jsonl"); done_path = os.path.join(OUT, kind + "_done.txt")
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
    out = open(path, "a", encoding="utf-8"); total = 0
    for a, b in windows(start, step):
        key = a.isoformat()
        if key in done: continue
        rng = {"ApplyDateFrom": a.isoformat() + "T00:00:00", "ApplyDateTo": b.isoformat() + "T23:59:59"}
        page, n = 1, 0
        while True:
            r = post(body(module, page, 100, plan=rng if kind == "plans" else None, permit=rng if kind == "permits" else None))
            res = (r or {}).get("Result") or {}
            ents = res.get("EntityResults") or []
            for e in ents: out.write(json.dumps(e) + "\n")
            n += len(ents); time.sleep(PAUSE)
            if not ents or page >= (res.get("TotalPages") or 1): break
            page += 1
        out.flush(); open(done_path, "a").write(key + "\n"); total += n
        print("  %s %s to %s: %d" % (kind, a, b, n))
    out.close(); print(kind, "new rows", total)
    # table
    rows = {}
    for line in open(path, encoding="utf-8"):
        e = json.loads(line); rows[e.get("CaseId") or e.get("CaseNumber")] = e
    cols = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "CompleteDate", "FinalDate",
            "AddressDisplay", "MainParcel", "ProjectName", "Description", "CaseId"]
    with open(os.path.join(OUT, kind + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in rows.values(): w.writerow([e.get(c) for c in cols])
    print(kind, "unique cases", len(rows))

def main():
    os.makedirs(OUT, exist_ok=True)
    start = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 2015
    plan_m, permit_m = discover()
    print("plan module:", plan_m, " permit module:", permit_m)
    if plan_m is None:
        print("Could not find the plan search; send discovery.json to Claude."); return
    pull("plans", plan_m, start, 31)
    if "--permits" in sys.argv:
        if permit_m is None: print("Could not find the permit search; send discovery.json to Claude."); return
        pull("permits", permit_m, start, 7)
    print("\nDone. Zip the folder %s and upload it." % OUT)

if __name__ == "__main__":
    main()
