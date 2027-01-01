"""
Pull DCA Bureau of Housing Inspection property records for a SHORT, targeted list of buildings, the same way the
public Property Search page loads them in a browser: contacts (owner / registered agent / officer), inspections
(with number of violations), bills and penalties, docketed judgments, and buildings.

Ground rules built in (see the project notes):
  - targeted lists only: dca_portal_targets.csv (buildings with complaints), then one tier file per night
    (dca_portal_targets_tier2.csv largest / low-review portfolios, tier3 20+ units, tier4 random sample)
  - one request every DELAY seconds, an honest User-Agent
  - every response cached in dca_portal_cache/ so nothing is fetched twice; re-running resumes
  - stops at the FIRST error, block, CAPTCHA or slowdown - no retries, no workarounds
  - results stay internal (they include people's names)

Usage:   python pull_dca_property_pages.py [dca_portal_targets.csv] [--limit 5]
         python pull_dca_property_pages.py dca_portal_targets_tier2.csv      (one tier per night; re-run to resume)
         python pull_dca_property_pages.py dca_portal_targets_refresh1.csv   (a "refresh" list uses its own cache
                                                                             folder, so pages pulled before are fetched again)
         python pull_dca_property_pages.py --address "32 BEACON"                (Dec 12: look a building up by
                  street address in Jersey City; prints every registration whose address contains that text, then
                  pulls their pages into dca_lookup_<address>_*.csv. Nothing found = no registration under that address.)
         python pull_dca_property_pages.py LIST.csv --contacts-only   (Dec 23: owner / agent / officer names only, faster)
         Start with --limit 5 and send the output so the format can be checked before the full list.
Needs:   Python 3 only.
Output:  dca_contacts.csv, dca_inspections.csv, dca_bills.csv, dca_judgments.csv, dca_buildings.csv
         (for a tier file: dca_tier2_contacts.csv etc., so earlier outputs are not overwritten)
"""
import base64, csv, html, http.cookiejar, json, os, re, sys, time, urllib.parse, urllib.request

BASE = "https://njdcaportal.dynamics365portals.us"
PAGE = BASE + "/ultra-bhi-home/ultra-bhi-propertysearch/ultra-bhi-propertyinterest/?pid={pid}"
SEARCH = BASE + "/ultra-bhi-home/ultra-bhi-propertysearch/"
DELAY = 4.0                    # seconds between requests
MAX_PAGES = 20                 # per section (10 rows each)
UA = "JC tenant research - targeted BHI property lookups (small list, one request every 4 s)"
CACHE = "dca_portal_cache"
SECTIONS = {"ultra_bhipropertycontacts": "contacts", "ultra_bhiinspection": "inspections",
            "ultra_elsabill": "bills", "ultra_judgement": "judgments", "ultra_building": "buildings"}

LIMIT, args, _a, ADDRESS, ONLY = None, [], sys.argv[1:], None, None
while _a:
    x = _a.pop(0)
    if x == "--address" and _a:
        ADDRESS = _a.pop(0).strip().upper()
    elif x == "--limit" and _a:
        LIMIT = int(_a.pop(0))
    elif x.startswith("--limit="):
        LIMIT = int(x.split("=", 1)[1])
    elif x == "--contacts-only":      # Dec 23: owner, agent and officer names only (2-3 requests a building instead of 7-8)
        ONLY = {"contacts"}
    elif not x.startswith("--"):
        args.append(x)
TARGETS = "dca_portal_targets_lookup.csv" if ADDRESS else (args[0] if args else "dca_portal_targets.csv")
_stem = os.path.splitext(os.path.basename(TARGETS))[0]
PREFIX = "dca_" + (_stem.replace("dca_portal_targets_", "") + "_" if _stem.startswith("dca_portal_targets_") else "")
if "refresh" in _stem:   # refresh lists re-read pages already pulled once, so they get a cache of their own (Dec 12)
    CACHE = "dca_portal_cache_" + _stem.replace("dca_portal_targets_", "")
if ADDRESS:              # address lookups get their own cache, so a building pulled before is fetched fresh
    CACHE = "dca_portal_cache_lookup"
os.makedirs(CACHE, exist_ok=True)

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
last = [0.0]


class Stop(Exception):
    pass


def fetch(url, data=None, headers=None, cache_key=None):
    """One polite request. Cached by key; any non-200 or unexpected page stops the run."""
    if cache_key:
        p = os.path.join(CACHE, cache_key)
        if os.path.exists(p):
            return open(p, encoding="utf-8").read()
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data else "GET")
    t0 = time.time()
    try:
        with opener.open(req, timeout=60) as r:
            body = r.read().decode("utf-8", "replace")
            status = r.status
    except Exception as e:
        raise Stop(f"request failed: {e}  ({url[:90]})")
    finally:
        last[0] = time.time()
    if status != 200:
        raise Stop(f"HTTP {status} at {url[:90]}")
    if re.search(r"captcha|access denied|too many requests|unusual traffic", body[:5000], re.I):
        raise Stop("the site returned a challenge / block page")
    if time.time() - t0 > 30:
        raise Stop("the site is responding slowly; stopping to avoid adding load")
    if cache_key:
        open(os.path.join(CACHE, cache_key), "w", encoding="utf-8").write(body)
    return body


def find_pid(reg):
    """Look a registration up through the portal's own search feed (the one the search page uses)."""
    flt = f"substringof('{reg}',ultra_bhibuildingregistrationnum)"
    url = BASE + "/_odata/bhibuildings?$inlinecount=allpages&$filter=" + urllib.parse.quote(flt)
    j = json.loads(fetch(url, headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                                        "Referer": SEARCH}, cache_key=f"search_{reg}.json"))
    for v in j.get("value", []):
        pi = v.get("ultra_propertyinterest") or {}
        if isinstance(pi, dict) and pi.get("Id"):
            return pi["Id"]
    return ""


def token():
    t = fetch(BASE + f"/_layout/tokenhtml?_={int(time.time() * 1000)}")
    m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', t)
    if not m:
        raise Stop("could not read the page token")
    return m.group(1)


def rows_of(records):
    out = []
    for rec in records:
        d = {"record_id": rec.get("Id", "")}
        for a in rec.get("Attributes", []):
            v = a.get("DisplayValue")
            if v in (None, ""):
                v = a.get("Value")
            if isinstance(v, dict):
                v = v.get("Name") or v.get("Value") or ""
            d[a["Name"].split(".")[-1]] = v
        out.append(d)
    return out


def find_by_address(addr):
    """Registrations in Jersey City (registration numbers start 0906) whose address contains the text (Dec 12)."""
    flt = (f"substringof('{addr.replace(chr(39), chr(39) * 2)}',ultra_addressline1) and "
           f"substringof('0906',ultra_bhibuildingregistrationnum)")
    url = BASE + "/_odata/bhibuildings?$inlinecount=allpages&$filter=" + urllib.parse.quote(flt)
    j = json.loads(fetch(url, headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                                        "Referer": SEARCH}, cache_key="addr_" + re.sub(r"[^A-Z0-9]+", "_", addr) + ".json"))
    out = []
    for v in j.get("value", []):
        pi = v.get("ultra_propertyinterest") or {}
        reg = str(v.get("ultra_bhibuildingregistrationnum") or "")[:10]
        out.append(dict(bhi_registration=reg, pid=pi.get("Id", "") if isinstance(pi, dict) else "",
                        address=v.get("ultra_addressline1") or v.get("ultra_name") or "",
                        block=v.get("ultra_block") or "", lot=v.get("ultra_lot") or "",
                        units=v.get("ultra_unitcount") or ""))
    return out


results = {k: [] for k in SECTIONS.values()}
if ADDRESS:
    try:
        found = find_by_address(ADDRESS)
    except Stop as e:
        sys.exit(f"STOPPED: {e}")
    if not found:
        sys.exit(f'No Jersey City registration with "{ADDRESS}" in its address. Try a shorter form (e.g. the street '
                 f'name alone), or the building is not registered under that address.')
    seen = {}
    for r in found:
        print(f'  {r["bhi_registration"]}  {r["address"]}  block {r["block"]} lot {r["lot"]}  units {r["units"]}')
        seen.setdefault(r["bhi_registration"], r)
    targets = list(seen.values())[:LIMIT]
    PREFIX = "dca_lookup_" + re.sub(r"[^A-Z0-9]+", "_", ADDRESS).strip("_") + "_"   # one set of files per address
else:
    targets = list(csv.DictReader(open(TARGETS, encoding="utf-8")))[:LIMIT]
print(f"{len(targets)} registrations to look up (cached ones are skipped)")
tok = None
try:
    for n, t in enumerate(targets, 1):
        reg = t["bhi_registration"].strip()
        pid = (t.get("pid") or "").strip() or find_pid(reg)
        if not pid:
            print(f"[{n}] {reg}: not found in the portal search")
            continue
        page = fetch(PAGE.format(pid=pid), headers={"Accept": "text/html", "Referer": SEARCH}, cache_key=f"page_{pid}.html")
        grid = re.search(r'data-get-url="(/_services/entity-subgrid-data\.json/[^"]+)"', page)
        layouts = []
        for m in re.finditer(r'data-view-layouts="([^"]+)"', page):
            try:
                layouts += json.loads(base64.b64decode(html.unescape(m.group(1))))
            except Exception:
                pass
        if not grid or not layouts:
            raise Stop(f"property page for {reg} did not have the expected layout (site may have changed)")
        if not ONLY: tok = None        # one page token serves a contacts-only run
        for i, lay in enumerate(layouts):
            ent = (lay.get("Configuration") or {}).get("EntityName") or ""
            sec = SECTIONS.get(ent)
            if not sec or (ONLY and sec not in ONLY):
                continue
            for pg in range(1, MAX_PAGES + 1):
                key = f"grid_{pid}_{i}_{pg}.json"
                if not os.path.exists(os.path.join(CACHE, key)) and tok is None:
                    tok = token()
                body = json.dumps({"base64SecureConfiguration": lay["Base64SecureConfiguration"],
                                   "sortExpression": lay.get("SortExpression") or "", "search": None, "page": pg,
                                   "pageSize": 10, "pagingCookie": "", "filter": None, "metaFilter": None,
                                   "nlSearchFilter": None, "timezoneOffset": 300, "customParameters": [],
                                   "entityName": "ultra_propertyinterest", "entityId": pid}).encode()
                j = json.loads(fetch(BASE + grid.group(1), data=body, cache_key=key,
                                     headers={"Content-Type": "application/json; charset=UTF-8",
                                              "Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                                              "__RequestVerificationToken": tok or "", "Referer": PAGE.format(pid=pid)}))
                for row in rows_of(j.get("Records") or []):
                    row.update(bhi_registration=reg, pid=pid)
                    results[sec].append(row)
                if not j.get("MoreRecords"):
                    break
        print(f"[{n}/{len(targets)}] {reg} {t.get('address', '')}: done")
except Stop as e:
    print(f"STOPPED: {e}\nEverything fetched so far is cached; nothing else will be requested. Send the outputs as they are.")

for sec, rows in results.items():
    if not rows:
        continue
    cols = ["bhi_registration", "pid"] + sorted({k for r in rows for k in r} - {"bhi_registration", "pid"})
    with open(f"{PREFIX}{sec}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print(f"{PREFIX}{sec}.csv: {len(rows)} rows")
