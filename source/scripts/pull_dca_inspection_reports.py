"""
Download the state's itemized inspection reports (PDF, "Inspection Report and Orders of the Commissioner") for a
short list of buildings, from the same public DCA Property Search pages as pull_dca_property_pages.py (Dec 13).

The property page itself carries the report links: a script on the page fills "inspectionLinkHashmap" with
inspection id -> PDF address on the state's file store (dcaultra.blob.core.windows.net, bhi-printfile/... or
blob-container/...). Only inspections whose report has been issued get a link (seen on Portside's page, Dec 13).

  python pull_dca_inspection_reports.py --probe 0906024276
        Portside, as a known case: lists every report link on its property page and downloads the latest cyclical.
  python pull_dca_inspection_reports.py dca_report_targets.csv [--all] [--limit 5]
        For each registration in the file (column bhi_registration): the latest cyclical inspection only, or every
        inspection with violations with --all. PDFs saved to dca_inspection_reports/<reg>_<type>_<date>.pdf.
  Then:  python parse_dca_inspection_reports.py      (turns every PDF there into one items table)

Ground rules as the other pull scripts: one request every DELAY seconds, honest User-Agent, everything cached
(dca_portal_cache_reports/), stops at the first error, block, CAPTCHA or slowdown with no retries; reports are
internal (they name owners' agents and inspectors).
Needs: Python 3 only.
"""
import collections, functools, base64, csv, html, http.cookiejar, json, os, re, sys, time, urllib.parse, urllib.request

print = functools.partial(print, flush=True)
BASE = "https://njdcaportal.dynamics365portals.us"
SEARCH = BASE + "/ultra-bhi-home/ultra-bhi-propertysearch/"
PAGE = SEARCH + "ultra-bhi-propertyinterest/?pid={pid}"
DELAY = 4.0
UA = "JC tenant research - targeted BHI inspection report lookups (small list, one request every 4 s)"
CACHE, OUT = "dca_portal_cache_reports", "dca_inspection_reports"
for d in (CACHE, OUT):
    os.makedirs(d, exist_ok=True)

args, a, LIMIT, PROBE, ALL = [], sys.argv[1:], None, None, False
while a:
    x = a.pop(0)
    if x == "--probe" and a: PROBE = a.pop(0).strip()
    elif x == "--limit" and a: LIMIT = int(a.pop(0))
    elif x == "--all": ALL = True
    elif not x.startswith("--"): args.append(x)

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
last = [0.0]


class Stop(Exception):
    pass


def fetch(url, data=None, headers=None, key=None, binary=False):
    p = os.path.join(CACHE, key) if key else None
    if p and os.path.exists(p):
        return open(p, "rb").read() if binary else open(p, encoding="utf-8").read()
    w = DELAY - (time.time() - last[0])
    if w > 0: time.sleep(w)
    h = {"User-Agent": UA, "Accept": "*/*"}; h.update(headers or {})
    print(f"   fetching {(key or url.split('?')[0])[:70]} ...", flush=True)   # progress, so a quiet run is visible
    t0 = time.time()
    try:
        with opener.open(urllib.request.Request(url, data=data, headers=h, method="POST" if data else "GET"), timeout=60) as r:
            raw, status, ctype = r.read(), r.status, r.headers.get("Content-Type", "")
    except Exception as e:
        raise Stop(f"request failed: {e}  ({url[:100]})")
    finally:
        last[0] = time.time()
    if status != 200: raise Stop(f"HTTP {status} at {url[:100]}")
    if time.time() - t0 > 30: raise Stop("the site is responding slowly; stopping to avoid adding load")
    if binary:
        if p: open(p, "wb").write(raw)
        return raw, ctype
    body = raw.decode("utf-8", "replace")
    if re.search(r"captcha|access denied|too many requests|unusual traffic", body[:5000], re.I):
        raise Stop("the site returned a challenge / block page")
    if p: open(p, "w", encoding="utf-8").write(body)
    return body


def jget(url, key):
    return json.loads(fetch(url, headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "Referer": SEARCH}, key=key))


def find_pid(reg):
    flt = urllib.parse.quote(f"substringof('{reg}',ultra_bhibuildingregistrationnum)")
    for v in jget(f"{BASE}/_odata/bhibuildings?$inlinecount=allpages&$filter={flt}", f"search_{reg}.json").get("value", []):
        pi = v.get("ultra_propertyinterest") or {}
        if isinstance(pi, dict) and pi.get("Id"): return pi["Id"]
    return ""


def strings(o):
    if isinstance(o, dict):
        for v in o.values(): yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)
    elif isinstance(o, str):
        yield o


# the inspection lists come from our earlier state pulls (dca_inspections_index.csv: record ids, dates,
# counts) and the page id from the targets file, so each building needs only its property page and the PDF; the
# portal's inspection-grid service timed out. Without the index the script falls back to the grids.
IDX = collections.defaultdict(list)
if os.path.exists("dca_inspections_index.csv"):
    for _r in csv.DictReader(open("dca_inspections_index.csv", encoding="utf-8")):
        IDX[_r["bhi_registration"]].append(dict(_r, id=_r["record_id"]))


def inspections(reg, pid=""):
    """The inspection rows and the report links the property page carries."""
    pid = pid or find_pid(reg)
    if not pid: return None, [], {}
    page = fetch(PAGE.format(pid=pid), headers={"Accept": "text/html", "Referer": SEARCH}, key=f"page_{pid}.html")
    if IDX.get(reg):
        links = {m.group(1).lower(): m.group(2) for m in
                 re.finditer(r"inspectionLinkHashmap\.set\('([0-9a-f\-]{36})',\s*'(https://[^']+)'\)", page)}
        return pid, IDX[reg], links
    grid = re.search(r'data-get-url="(/_services/entity-subgrid-data\.json/[^"]+)"', page)
    lays = []
    for m in re.finditer(r'data-view-layouts="([^"]+)"', page):
        try: lays += json.loads(base64.b64decode(html.unescape(m.group(1))))
        except Exception: pass
    # two inspection grids: current inspections and previous ones (Dec 13: the first alone held only 2 rows)
    ilays = [l for l in lays if (l.get("Configuration") or {}).get("EntityName") == "ultra_bhiinspection"]
    if not grid or not ilays: raise Stop(f"property page for {reg} did not have the expected inspections grid")
    links = {m.group(1).lower(): m.group(2) for m in
             re.finditer(r"inspectionLinkHashmap\.set\('([0-9a-f\-]{36})',\s*'(https://[^']+)'\)", page)}
    rows, tok = [], None
    for li, lay in enumerate(ilays):
     for pg in range(1, 11):
        k = f"grid_{pid}_insp_{pg}.json" if li == 0 else f"grid_{pid}_insp{li}_{pg}.json"
        if not os.path.exists(os.path.join(CACHE, k)) and tok is None:
            t = fetch(BASE + f"/_layout/tokenhtml?_={int(time.time() * 1000)}")
            tok = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', t).group(1)
        body = json.dumps({"base64SecureConfiguration": lay["Base64SecureConfiguration"], "sortExpression": lay.get("SortExpression") or "",
                           "search": None, "page": pg, "pageSize": 10, "pagingCookie": "", "filter": None, "metaFilter": None,
                           "nlSearchFilter": None, "timezoneOffset": 300, "customParameters": [],
                           "entityName": "ultra_propertyinterest", "entityId": pid}).encode()
        j = json.loads(fetch(BASE + grid.group(1), data=body, key=k, headers={"Content-Type": "application/json; charset=UTF-8",
                             "Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                             "__RequestVerificationToken": tok or "", "Referer": PAGE.format(pid=pid)}))
        for rec in j.get("Records") or []:
            d = {"id": rec.get("Id", "")}
            for at in rec.get("Attributes", []):
                v = at.get("DisplayValue") if at.get("DisplayValue") not in (None, "") else at.get("Value")
                d[at["Name"].split(".")[-1]] = v.get("Name") if isinstance(v, dict) else v
            rows.append(d)
        if not j.get("MoreRecords"): break
    return pid, rows, links


def get_pdf(links, name):
    for u in links:
        raw, ctype = fetch(u, headers={"Referer": SEARCH}, key=None, binary=True)
        if raw[:4] == b"%PDF" or "pdf" in ctype.lower():
            open(os.path.join(OUT, name), "wb").write(raw)
            return u
    return ""


def label(r):
    t = (r.get("ultra_bhiinspectiontype") or "").replace("Conv BHI Periodic Inspection", "Cyclical")
    d = r.get("ultra_startdate") or ""
    m = re.match(r"(\d+)/(\d+)/(\d{4})", d)
    return f"{'CY' if 'Cyclical' in t else re.sub(r'[^A-Za-z]', '', t)[:6]}_{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else ""


try:
    T = [] if PROBE else list(csv.DictReader(open(args[0] if args else "dca_report_targets.csv", encoding="utf-8")))[:LIMIT]
    PIDS = {r["bhi_registration"].strip(): (r.get("pid") or "").strip() for r in T}
    regs = [PROBE] if PROBE else [r["bhi_registration"].strip() for r in T]
    log = []
    for n, reg in enumerate(regs, 1):
        pid, rows, links = inspections(reg, PIDS.get(reg, "") if not PROBE else "")
        if not pid:
            print(f"[{n}] {reg}: not found"); continue
        byid = {r["id"].lower(): r for r in rows}
        if PROBE:
            print(f"{len(links)} report links on the property page ({len(rows)} inspections listed):")
            for i, u in links.items():
                r = byid.get(i, {}); print(f"   {r.get('ultra_name', i)}  {r.get('ultra_noofviolations', '')} violations\n      {u}")
        have = [r for r in rows if r["id"].lower() in links and r.get("ultra_startdate")]
        key = lambda r: time.strptime(r["ultra_startdate"], "%m/%d/%Y")
        cy = [r for r in have if re.search(r"Cyclical|Periodic", r.get("ultra_bhiinspectiontype") or "")]
        pick = [r for r in have if str(r.get("ultra_noofviolations") or "0") not in ("0", "")] if ALL and not PROBE \
            else sorted(cy, key=key)[-1:]
        if not pick:
            print(f"[{n}/{len(regs)}] {reg}: no report link for {'any inspection with violations' if ALL else 'a cyclical inspection'}")
        for r in pick:
            name = f"{reg}_{label(r)}.pdf"
            if os.path.exists(os.path.join(OUT, name)):
                print(f"[{n}/{len(regs)}] {reg} {name}: already have it"); continue
            u = links[r["id"].lower()]
            got = get_pdf([urllib.parse.quote(u, safe=":/%")], name)
            print(f"[{n}/{len(regs)}] {reg} {r.get('ultra_name')}: " + (f"saved {OUT}/{name}" if got else "the link did not return a PDF"))
            log.append(dict(bhi_registration=reg, inspection=r.get("ultra_name"), violations=r.get("ultra_noofviolations"),
                            file=name if got else "", source_url=u))
except Stop as e:
    print(f"STOPPED: {e}\nEverything fetched so far is cached. Send the output as it is.")
    log = locals().get("log", [])
if log:
    f = "dca_inspection_reports_log.csv"; new = not os.path.exists(f)
    with open(f, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(log[0]))
        if new: w.writeheader()
        w.writerows(log)
