"""
Pull Jersey City code cases by STATUS (summonses issued, notices of violation) from the city's public permit portal
(EnerGov self-service), citywide, by replaying the exact search the portal's own page sends.

Why a browser capture first: the status filter uses the portal's internal ID for each status, which is not published.
Rather than guess, you run the search once on the portal in your browser, save the network log (HAR), and this script
reads the search from it. Only the request body is read from the HAR; cookies and other headers are ignored, and the HAR
never needs to leave your computer.

Steps
  1. Capture (in your browser, once per status):
       https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice#/search
       - search type: Code Case (Code Enforcement); open the advanced / more-options filters
       - Status: "Summonses Issued"  -> Search
       - repeat for "DOAH - Summonses Issued", "NOV Sent", "NOV - VACANT" (or pick several if the page allows)
       - DevTools (F12) > Network > right-click > "Save all as HAR"  -> e.g. summons_search.har
  2. Read the searches out of the HAR:
       python pull_city_summonses.py --from-har summons_search.har
     prints each captured search (module, status filter, total results) and saves them to summons_queries.json
  3. Check the size (page 1 of each search only, a few requests):
       python pull_city_summonses.py --probe
  4. Pull:
       python pull_city_summonses.py
     -> energov_pull/city_summonses_records_<date>.csv (send this one) + city_summonses_records.csv (latest copy)
     Run it on any later day to refresh: each day gets a fresh cache, so statuses are asked again. A second run on the
     same day resumes from that day's cache and fetches nothing twice.

Ground rules (same as the other pulls)
  - one request every PAUSE seconds, honest User-Agent, every response cached in energov_cache/summons_<date>/
    (re-running the same day resumes and fetches nothing twice)
  - stops at the FIRST error, block or slowdown - no retries, no workarounds
  - refuses to run a search with more than MAX_RESULTS results: these statuses should be a few hundred cases; a much
    larger total means the filter did not apply (e.g. it returned every case), and that would be a bulk copy
  - results stay internal (descriptions can name complainants)
Needs: Python 3 only.
"""
import csv, hashlib, json, os, re, sys, time, urllib.request

URL = "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice/api/energov/search/search"
HEAD = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*",
        "tenantid": "1", "tenantname": "JerseyCityNJProd", "tyler-tenanturl": "JerseyCityNJProd",
        "tyler-tenant-culture": "en-US",
        "User-Agent": "JC tenant research - code cases by status (summonses / notices; small list, one request every 2.5 s)",
        "Origin": "https://jerseycitynj-energovpub.tylerhost.net",
        "Referer": "https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice"}
PAUSE = 2.5
PAGE_SIZE = 100
MAX_RESULTS = 5000
# the cache is per day, so a run on a new day asks the city again (statuses change) while a re-run the
# same day still resumes without refetching. Earlier runs used energov_cache/summons/ (left alone).
import datetime as _dt
RUN_DATE = _dt.date.today().isoformat()
CACHE = os.path.join("energov_cache", "summons_" + RUN_DATE)
QUERIES = "summons_queries.json"
OUT = os.path.join("energov_pull", "city_summonses_records.csv")
OUT_DATED = os.path.join("energov_pull", f"city_summonses_records_{RUN_DATE}.csv")   # dated copy, never overwritten by a later day
COLS = ["_block_lot", "_address", "_query", "CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate",
        "IssueDate", "ExpireDate", "CompleteDate", "FinalDate", "AddressDisplay", "MainParcel", "ProjectName",
        "Description", "CaseId"]


class Stop(Exception):
    pass


last = [0.0]


def post(b, key):
    p = os.path.join(CACHE, key)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    wait = PAUSE - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(URL, data=json.dumps(b).encode(), headers=HEAD, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, txt = r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        raise Stop(f"request failed: {e}")
    finally:
        last[0] = time.time()
    if status != 200:
        raise Stop(f"HTTP {status}")
    if re.search(r"captcha|access denied|too many requests", txt[:3000], re.I):
        raise Stop("the site returned a challenge / block page")
    if time.time() - t0 > 30:
        raise Stop("the site is responding slowly; stopping to avoid adding load")
    j = json.loads(txt)
    json.dump(j, open(p, "w", encoding="utf-8"))
    return j


def _filters(body):
    """The non-empty filters in a captured search body (to show what the portal actually sent)."""
    out = {}
    for k, v in body.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                if v2 not in (None, False, [], "", 0) and k2 not in ("PageNumber", "PageSize", "SortBy", "SortAscending"):
                    out[f"{k}.{k2}"] = v2
        elif v not in (None, False, [], "") and k not in ("PageNumber", "PageSize", "SortBy", "SortAscending"):
            out[k] = v
    return out


def from_har(path):
    har = json.load(open(path, encoding="utf-8"))
    queries, statuses = [], {}
    for e in har.get("log", {}).get("entries", []):
        rq, rs = e.get("request", {}), e.get("response", {})
        text = (rs.get("content") or {}).get("text") or ""
        if re.search(r"status", rq.get("url", ""), re.I) and text[:1] in "[{":      # status lookups, if the page loaded them
            try:
                for m in re.finditer(r'"(?:Id|ID|id)"\s*:\s*"([0-9a-f-]{36})"[^{}]*?"(?:Name|name|Description)"\s*:\s*"([^"]+)"', text):
                    statuses[m.group(1)] = m.group(2)
            except Exception:
                pass
        if rq.get("method") != "POST" or "/search/search" not in rq.get("url", ""):
            continue
        try:
            body = json.loads((rq.get("postData") or {}).get("text") or "{}")
        except ValueError:
            continue
        f = _filters(body)
        if not any(re.search(r"Status", k) for k in f):
            continue                                        # a search without a status filter: not one of ours
        total = None
        try:
            _r = (json.loads(text).get("Result") or {}) if text else {}
            total = _r.get("TotalFound") or _r.get("CodeCasesFound") or _r.get("TotalCount")
            _st = sorted({x.get("CaseStatus") for x in _r.get("EntityResults") or [] if x.get("CaseStatus")})
            if _st:
                for v in [f[k] for k in f if re.search(r"StatusId", k)]:
                    statuses.setdefault(v, " / ".join(_st))
        except ValueError:
            pass
        label = "; ".join(f"{statuses.get(v, v)}" for k, v in f.items() if re.search(r"Status", k)
                          for v in (v if isinstance(v, list) else [v]))
        if any(q["body"] == body for q in queries):
            continue
        queries.append(dict(label=label, total_seen_in_browser=total, filters=f, body=body))
    if not queries:
        sys.exit("No searches with a status filter found in the HAR. Check that the status was selected before Search, "
                 "and that the Network tab was recording.")
    json.dump(queries, open(QUERIES, "w", encoding="utf-8"), indent=1)
    for i, q in enumerate(queries, 1):
        sf = {k: v for k, v in q["filters"].items() if k in ("SearchModule",) or "Status" in k or "TypeId" in k}
        print(f"[{i}] {q['label']}  | results shown in browser: {q['total_seen_in_browser']}  | {sf}")
    print(f"saved {len(queries)} searches to {QUERIES}. Next: python pull_city_summonses.py --probe")


def run(probe=False):
    if not os.path.exists(QUERIES):
        sys.exit(f"{QUERIES} not found: run with --from-har first")
    queries = json.load(open(QUERIES, encoding="utf-8"))
    os.makedirs(CACHE, exist_ok=True); os.makedirs("energov_pull", exist_ok=True)
    found = {}
    try:
        for qi, q in enumerate(queries, 1):
            page, pages = 1, 1
            while page <= pages:
                b = dict(q["body"]); b["PageNumber"], b["PageSize"] = page, PAGE_SIZE
                for v in b.values():                       # keep nested criteria paging in step with the outer paging
                    if isinstance(v, dict) and "PageNumber" in v:
                        v["PageNumber"], v["PageSize"] = page, PAGE_SIZE
                qid = hashlib.sha1(json.dumps(q["body"], sort_keys=True).encode()).hexdigest()[:12]
                res = (post(b, f"{qid}_p{page}.json") or {}).get("Result") or {}
                pages = res.get("TotalPages") or 1
                total = res.get("TotalFound") or res.get("CodeCasesFound") or res.get("TotalCount") or pages * PAGE_SIZE
                if page == 1:
                    print(f"[{qi}] {q['label']}: {total} results, {pages} pages")
                    if total > MAX_RESULTS:
                        raise Stop(f"{total} results is far more than these statuses should have: the status filter "
                                   f"probably did not apply. Not pulling. Send me the --from-har output.")
                    if probe:
                        break
                for e in res.get("EntityResults") or []:
                    m = re.match(r"0906_([\d.]+)_([\d.]+)", e.get("MainParcel") or "")
                    e["_block_lot"] = f"{m.group(1)}-{m.group(2)}" if m else ""
                    e["_address"], e["_query"] = e.get("AddressDisplay") or "", q["label"]
                    found[e.get("CaseId") or e.get("CaseNumber")] = e
                page += 1
    except Stop as e:
        print(f"STOPPED: {e}\nEverything fetched so far is cached; send the output as it is and re-run later.")
    if probe:
        print("probe only: nothing written. If the totals look right (hundreds, not tens of thousands), run without --probe.")
        return
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(COLS)
        for e in found.values():
            w.writerow([e.get(c) for c in COLS])
    import shutil; shutil.copyfile(OUT, OUT_DATED)
    no_lot = sum(1 for e in found.values() if not e["_block_lot"])
    print(f"{OUT} (and {OUT_DATED}): {len(found)} cases ({no_lot} without a parcel number; placed later by address)")


if __name__ == "__main__":
    if "--from-har" in sys.argv:
        from_har(sys.argv[sys.argv.index("--from-har") + 1])
    else:
        run(probe="--probe" in sys.argv)
