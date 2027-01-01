#!/usr/bin/env python3
"""Targeted name searches on the Hudson County Register's public index (acclaim.hcnj.us, Acclaim).

Runs on your own computer, and since Dec 31 2026 also worked from the project's workspace:
    python pull_county_index.py county_targets_1.csv [--priority 1] [--from 01/01/1990] [--out FILE]
    python pull_county_index.py --name "SMITH JANE" [--out smith.csv]      (one name, no targets file)
    --out FILE  writes only the names searched in THIS run to FILE (default: every cached search, to
                county_index_results.csv as before)
    --cache DIR keeps this run's answers in their own folder (Dec 22). Use it with --from: otherwise names searched
                before are skipped, and short-range answers would later pass for full ones

    --deeds-only  name searches return only documents filed in the deed books (Dec 22)

    Price searches, no names needed (Dec 22; the site's "Consideration" page):
    python pull_county_index.py --price 100000 --from 07/01/2026 [--to 12/31/2026] [--out FILE]
        every deed in the county with a recorded price of at least 100000 (or --price 100000-5000000), one month at a
        time. Same columns as the site's own "Export to CSV". The site filters by price but does not show it.
    python pull_county_index.py --block 7903,7904 [--lot 40] [--from 01/01/2019] [--out FILE]
        every document recorded against a tax block in Jersey City (new block numbers are in the index from about 2016)
    python pull_county_index.py --doc-type 120 --from 01/01/2000 [--to ...] [--out FILE]
        every document of one type (120 = DEED BY MUNICIPALITY, where the city's affordable housing agreements are filed)
    python pull_county_index.py --find-prices --price 100000 --from 07/01/2026 [--within 5] [--town 0906] [--only FILE] [--out FILE]
        works out what each deed sold for, by narrowing the price range until it is within 5 percent. Adds price_low and
        price_high. --town 0906 = Jersey City only (default); --only FILE = just the deeds in that CSV (InstrumentNumber
        or instrument column). Stopping and running it again picks up where it left off.

What it does, politely:
  - accepts the site's public disclaimer once per session (the same click a person makes);
  - for each name in the targets file's `search_names` column (several names split by ";"),
    runs one name search and reads the results grid (500 rows a page), exactly as the web page does;
  - pauses 4-7 seconds between requests, caches every answer (a re-run skips names already done),
    and stops at the first error or unexpected page;
  - only the index (party, cross-party, document type, book/page, date, instrument #, legal description).
    No document images: open those by hand for the rows worth reading.
Writes:
  county_index_cache/<name>.json   raw answer per name
  county_index_results.csv         one row per index line, with the search name and target purpose
"""
import csv, json, os, random, re, sys, time, datetime
import requests

BASE = "https://acclaim.hcnj.us/AcclaimWeb"
UA = "JerseyCityHousingResearch/1.0 (tenant nonprofit research; targeted name lookups; contact via project lead)"
CACHE = "county_index_cache"
OUT = "county_index_results.csv"


def pause():
    time.sleep(random.uniform(4, 7))


def fail(msg):
    print("STOP:", msg)
    sys.exit(1)


def session():
    s = requests.Session()
    s.headers["User-Agent"] = UA
    r = s.get(f"{BASE}/Search/Disclaimer?st=/AcclaimWeb/search/SearchTypeName", timeout=60)
    if r.status_code != 200:
        fail(f"disclaimer page {r.status_code}")
    pause()
    r = s.post(f"{BASE}/Search/Disclaimer?st=/AcclaimWeb/search/SearchTypeName", data={"disclaimer": "true"}, timeout=60)
    if r.status_code != 200 or "SearchOnName" not in r.text:
        fail(f"could not accept the disclaimer ({r.status_code})")
    return s


def grid(s, referer, what):
    """All rows of the search just posted, 500 a page."""
    hx = {"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/search/{referer}"}
    rows, page = [], 1
    while True:
        pause()
        r = s.post(f"{BASE}/Search/GridResults", data={"page": page, "size": 500}, headers=hx, timeout=120)
        if r.status_code != 200 or "json" not in r.headers.get("Content-Type", ""):
            fail(f"results for {what} page {page}: {r.status_code} {r.headers.get('Content-Type')}")
        d = r.json(); got = d.get("data") or []; rows += got
        if len(got) < 500 or len(rows) >= (d.get("total") or 10**9):
            if d.get("total") is not None and len(rows) != d["total"]:
                fail(f"{what}: the site says {d['total']} rows but sent {len(rows)}")
            return rows
        page += 1


PRICE_CACHE = "county_price_cache"
_sess = None
def price_search(low, high, date_from, date_to):
    """Deeds with a recorded price from low to high (both included). Answers are cached, except ranges that include today."""
    global _sess
    os.makedirs(PRICE_CACHE, exist_ok=True)
    today = datetime.date.today().strftime("%m/%d/%Y")
    key = re.sub(r"[^0-9]+", "_", f"{low}_{high}_{date_from}_{date_to}") + (f"_run{today.replace('/', '')}" if date_to == today else "")
    fn = os.path.join(PRICE_CACHE, key + ".json")
    if os.path.exists(fn):
        return json.load(open(fn))
    if _sess is None:
        _sess = session(); pause()
        r = _sess.get(f"{BASE}/search/SearchTypeConsideration", timeout=60)
        if r.status_code != 200 or "LowerBound" not in r.text:
            fail("the price search page did not open")
    pause()
    r = _sess.post(f"{BASE}/search/SearchTypeConsideration?Length=6",
                   data={"LowerBound": low, "DateRangeList": " ", "UpperBound": high, "RecordDateFrom": date_from, "RecordDateTo": date_to,
                         "X-Requested-With": "XMLHttpRequest"},
                   headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/search/SearchTypeConsideration"}, timeout=120)
    if r.status_code != 200:
        fail(f"price search {low}-{high} returned {r.status_code}")
    rows = grid(_sess, "SearchTypeConsideration", f"price {low}-{high}, {date_from}-{date_to}")
    tmp = fn + ".tmp"; json.dump(rows, open(tmp, "w")); os.replace(tmp, fn)
    return rows


def months(date_from, date_to):
    a = datetime.datetime.strptime(date_from, "%m/%d/%Y").date(); b = datetime.datetime.strptime(date_to, "%m/%d/%Y").date()
    if a > b: fail("--from is after --to")
    while a <= b:
        n = (a.replace(day=1) + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
        yield a.strftime("%m/%d/%Y"), min(n, b).strftime("%m/%d/%Y"); a = n + datetime.timedelta(days=1)


SITE_COLS = ["InstrumentNumber", "RecordDate", "DirectName", "IndirectName", "DocTypeDescription", "BookType", "BookPage", "DocLink",
             "DocLegalDescription", "Comments"]
def write_deeds(fn, rows, prices=None):
    rows = sorted({r["InstrumentNumber"]: r for r in rows}.values(), key=lambda r: r["InstrumentNumber"])
    with open(fn, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(SITE_COLS + (["price_low", "price_high"] if prices is not None else []))
        for r in rows:
            d = ms_date(r.get("RecordDate")); y, m, dd = d.split("-") if d else ("", "", "")
            w.writerow([f"{int(m)}/{int(dd)}/{y}" if d and c == "RecordDate" else (r.get(c) or "") for c in SITE_COLS]
                       + (list(prices.get(r["InstrumentNumber"], ("", ""))) if prices is not None else []))
    print(f"wrote {fn}: {len(rows)} deeds")


def town_of(r):
    m = re.search(r"Municipality:\s*(\d+)", r.get("DocLegalDescription") or ""); return m.group(1) if m else ""


def round_mid(lo, hi):
    """A round number near the middle (by ratio) of lo..hi, so that round prices fall just inside the lower half."""
    g = (max(lo, 1) * hi) ** .5
    for step in (10 ** k * m for k in range(8, -1, -1) for m in (5, 1)):
        v = int(round(g / step) * step)
        if lo <= v < hi and abs(v / g - 1) < .12: return v
    return int((lo + hi) // 2)


def find_prices(low, high, dfrom, dto, within, wanted):
    """{instrument: (low, high)}. One search per split: the deeds not in the lower half must be in the upper half."""
    top = price_search(low, high, dfrom, dto); left = [r for r in top if wanted(r)]
    print(f"{len(top)} deeds in the county at {low:,} or more; pricing {len(left)}")
    out, stack, n = {}, [(low, high, {r["InstrumentNumber"] for r in left})], 0
    while stack:
        lo, hi, ids = stack.pop()
        if not ids: continue
        if hi <= lo or hi / max(lo, 1) - 1 <= within / 100:
            for i in ids: out[i] = (lo, hi)
            continue
        mid = round_mid(lo, hi); n += 1
        got = {r["InstrumentNumber"] for r in price_search(lo, mid, dfrom, dto)}
        stack += [(mid + 1, hi, ids - got), (lo, mid, ids & got)]
        if n % 10 == 0: print(f"  {n} searches, {len(out)} of {len(left)} deeds priced")
    return left, out


def doc_type_search(code, date_from, date_to):
    """Every document of one type (the site's number for it, e.g. 120 = DEED BY MUNICIPALITY) recorded between two dates."""
    global _sess
    os.makedirs("county_doctype_cache", exist_ok=True)
    fn = f"county_doctype_cache/{code}_{date_from.replace('/', '-')}_{date_to.replace('/', '-')}.json"
    if os.path.exists(fn): return json.load(open(fn))
    if _sess is None: _sess = session()
    pause(); _sess.get(f"{BASE}/search/SearchTypeDocType", timeout=60); pause()
    r = _sess.post(f"{BASE}/search/SearchTypeDocType?Length=6",
                   data={"DocTypes": str(code), "DocTypesDisplay-input": str(code), "DocTypesDisplay": str(code), "DateRangeList": " ",
                         "RecordDateFrom": date_from, "RecordDateTo": date_to, "X-Requested-With": "XMLHttpRequest"},
                   headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/search/SearchTypeDocType"}, timeout=120)
    if r.status_code != 200: fail(f"document type search returned {r.status_code}")
    rows = grid(_sess, "SearchTypeDocType", f"type {code}, {date_from}-{date_to}")
    if datetime.datetime.strptime(date_to, "%m/%d/%Y").date() < datetime.date.today():
        tmp = fn + ".tmp"; json.dump(rows, open(tmp, "w")); os.replace(tmp, fn)
    return rows


def legal_search(block, date_from, date_to, lot=""):
    """Every document whose legal description names this tax block (and lot), from the site's Legal search. Town is in each row."""
    global _sess
    if _sess is None: _sess = session()
    pause(); _sess.get(f"{BASE}/search/SearchTypeDocLegal", timeout=60); pause()
    r = _sess.post(f"{BASE}/search/SearchTypeDocLegal?Length=6",
                   data={"Block": block, "Lot": lot, "LotFilter": "1", "SubdivisionFilter": "0", "TownshipFilter": "0", "CondoFilter": "0", "DateRangeList": " ",
                         "RecordDateFrom": date_from, "RecordDateTo": date_to, "BookTypesDisplay": "All", "BookTypes": "All", "DocTypes": "all",
                         "DocTypesDisplay-input": "All", "DocTypesDisplay": "", "X-Requested-With": "XMLHttpRequest"},
                   headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/search/SearchTypeDocLegal"}, timeout=120)
    if r.status_code != 200: fail(f"block search returned {r.status_code}")
    return grid(_sess, "SearchTypeDocLegal", f"block {block}")


def search(s, name, date_from, date_to, deeds_only=False):
    form = {"IsParsedName": "False", "Both": "Both", "PartyType": "Both", "SearchOnName": name,
            "DateRangeList": " ", "RecordDateFrom": date_from, "RecordDateTo": date_to,
            "BookTypesDisplay": "All", "BookTypes": "All", "DocTypes": "all",
            "DocTypesDisplay-input": "All", "DocTypesDisplay": "", "X-Requested-With": "XMLHttpRequest"}
    if deeds_only: form.update(BookTypesDisplay="DEED", BookTypes="3")
    hx = {"X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}/search/SearchTypeName"}
    r = s.post(f"{BASE}/search/SearchTypeName?Length=6", data=form, headers=hx, timeout=120)
    if r.status_code != 200:
        fail(f"search '{name}' returned {r.status_code}")
    rows, page = [], 1
    while True:
        pause()
        r = s.post(f"{BASE}/Search/GridResults", data={"page": page, "size": 500}, headers=hx, timeout=120)
        if r.status_code != 200 or "json" not in r.headers.get("Content-Type", ""):
            fail(f"results for '{name}' page {page}: {r.status_code} {r.headers.get('Content-Type')}")
        d = r.json()
        got = d.get("data") or []
        rows += got
        if len(got) < 500:
            return rows
        page += 1


_SUFFIX = re.compile(r"\b(L\s*L\s*C|L\s*L\s*P|L\s*P|INC|CORP(ORATION)?|CO|LTD|PLLC|ASSOC(IATES|IATION)?|ASSO|ASSN|COMPANY|THE|TRUSTEES?|TR|ETAL|ET AL)\b\.?", re.I)
_COMPANY = re.compile(r"\b(LLC|L L C|INC|CORP|LP|LTD|ASSOC\w*|TRUST|REALTY|PROPERT\w*|HOLDING\w*|GROUP|DEVELOP\w*|"
                      r"INVEST\w*|MANAGEMENT|PARTNERS|VENTURES|ESTATES?|BUILDERS|CONSTRUCTION|URBAN|RENEWAL|UR|HOUSING|"
                      r"CONDO\w*|BANK|CHURCH|CITY|COUNTY|AUTHORITY|FUND|CAPITAL|EQUITY)\b", re.I)


_JUNK = re.compile(r"\b(C\s*/\s*O|ATTN|ATTENTION)\b.*$|\bTRUSTEES?\b|\bETALS?\b|\bEST(ATE)? OF\b.*$|\bJERSEY CITY\b|\bN\s*J\b|\bPTN\b|\bPRTNRSHP\b|\bPARTNERSHIP\b|"
                   r"\bU\s*R\b|\bUR\b|\bURBAN RENEWAL\b|\bURBAN REN\b", re.I)
_BIZ = re.compile(r"\d|\b(REALTY|RLTY|PROPERT\w*|HOLDING\w*|GROUP|ENTERPRISES|APARTMENTS|APT|MANAGEMENT|MGT|MNGT|OWNER|LESSOR|"
                  r"PLAZA|TOWERS|GATEWAY|AVENUE|AVE|STREET|ST|DEVELOP\w*|INVEST\w*|VENTURES|CAPITAL|EQUITY|ASSOC\w*|PARTNERS|"
                  r"TRUST|BANK|CHURCH|HOUSING|CONDO\w*|ESTATES?|LLC|INC|CORP|LP)\b", re.I)


_WORDS = None
def _words():
    global _WORDS
    if _WORDS is None:
        import csv as _csv
        _WORDS = set()
        if os.path.exists("jc_lot_portfolios.csv"):
            for r in _csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
                n = (r.get("owner_raw") or r.get("owner") or "").upper()
                if len(n) < 34: _WORDS.update(re.split(r"[\s.,&/%]+", n))
    return _WORDS


def search_names(raws, cut=35):
    """Final county search names for one owner group: one clean name per entry, no delimiters inside.
    Care-of / attention parts, 'JERSEY CITY', 'NJ' and urban-renewal / partnership words go; slashes and commas after
    LLC/INC split separate owners; a word cut off by the tax list's 35-character limit is dropped; people lose trailing
    middle initials (the county search is a prefix search, so 'EXAMPLE ALBERT' finds 'EXAMPLE ALBERT S A'); names left
    with one word keep 'LLC' / 'INC' only if a company, otherwise go (a lone first name finds strangers); a name another
    entry already covers as a prefix is dropped."""
    out = []
    for raw in raws:
        raw = re.sub(r"\(.*?\)|#\s*\d*|\bC\s*/\s*0\b", lambda m: " C/O " if "0" in m.group(0) and "/" in m.group(0) else " ", (raw or "").split("%")[0])
        if len(raw) >= cut and not raw.rstrip().endswith((".", ",")):           # maybe cut by the 35-character field:
            last = re.split(r"[\s.,&/]+", raw.strip().upper())[-1]                # drop the last word only if it is not a
            if last and len(last) > 1 and last not in _words() and " " in raw.strip():   # word seen in uncut owner names
                raw = raw.rsplit(" ", 1)[0]
        chunks = re.split(r"(?<!\d)\s*/\s*(?!\d)|(?<=LLC)\s*,|(?<=INC)\s*,|(?<=CORP)\s*,|;", re.sub(r"\bC\s*/\s*O\b.*$", "", raw, flags=re.I), flags=re.I)
        chunks = [y for c in chunks for y in re.split(r",(?=\s*[A-Z]*\d+\s*(?:,|$))", c)]   # 'LLC,TYLER2,TYLER3' = three owners
        for chunk in chunks:
            company = bool(re.search(r"\b(LLC|L\.?L\.?C|INC|CORP|LP)\b", chunk, re.I)) or bool(re.search(r"\d", chunk))
            for n in clean_names(_JUNK.sub(" ", chunk.upper())):
                n = re.sub(r"\s+", " ", _JUNK.sub(" ", n)).strip(" -&")
                n = re.sub(r"\s+(LL|L|IN|COR|CORPO\w*)$", "", n)                     # 'REALTY HOLDINGS LL' (cut LLC)
                n = re.sub(r"^(\d[\d-]*)\s+[A-Z]$", r"\1", n)                           # '2168 K' (street name cut off)
                if re.fullmatch(r"[\d\s-]+", n): continue
                if "&" in n and _BIZ.search(n):                                       # several companies run together:
                    n = n.split("&")[0].strip()                                       # keep the first whole one
                    if len(n.split()) < 2: continue
                w = n.split()
                person = not _BIZ.search(n)
                if person and sum(len(t) == 1 for t in w) * 2 > len(w): continue  # 'S H S', 'SUMMIT A V'
                if person:                                                        # drop trailing middle initials
                    while len(w) > 2 and len(w[-1]) == 1: w.pop()
                n = " ".join(w)
                if len(w) == 1:
                    if not company or len(n) < 3: continue
                    n += " LLC"                                                   # 'EMAAD' alone is too broad; 'EMAAD LLC'
                if n not in out: out.append(n)
    out = [n for n in out if not any(o != n and n.startswith(o + " ") for o in out)]
    # 'EXAMPLE H' when 'EXAMPLE ALBERT' is there: an initial-only person adds nothing but noise
    out = [n for n in out if not (len(n.split()) == 2 and len(n.split()[1]) == 1 and not _BIZ.search(n)
                                  and any(o.split()[0] == n.split()[0] and len(o.split()[1]) > 1 for o in out if o != n and len(o.split()) > 1))]
    return out


def clean_names(raw):
    """Turn a tax-list owner string into the shorter name(s) the county index will match.
    Drops care-of parts (%), punctuation and entity suffixes (LLC, INC, LP...); splits 'A / B';
    splits 'SMITH JOHN & JONES MARY' into two people (only when neither part looks like a company and each part
    has two or more words; 'ANNA & ALBERT' or 'OGDEN & ZABRISKIE JC' stay whole, since one word alone matches thousands).
    A name left with one short word keeps its suffix so the search doesn't return half the county."""
    out = []
    for part in re.split(r"\s+/\s+|;", raw or ""):
        _comma = [("," in x) for x in re.split(r"\s*&\s*", part.split("%")[0])]     # 'BARBER,C' = surname first: a whole person
        part = re.sub(r"\s*&\s*", " & ", re.sub(r"[.,']", " ", part.split("%")[0])).strip()   # 'BARBER,C.' -> 'BARBER C' (Dec 1)
        part = re.sub(r"\s+", " ", part)
        pieces = [part]
        if " & " in part and not _COMPANY.search(part):
            split = [x.strip() for x in part.split(" & ") if x.strip()]
            _f = split[0].split()
            _init_style = len(_f) == 2 and len(_f[1]) == 1         # 'FIRSTNAME J & C & OTHERNAME J & C': surname + initial throughout
            _given = lambda x: len(x.split()) == 1 or (not _init_style and len(x.split()) == 2 and len(x.split()[1]) == 1
                                                         and not (len(_comma) == len(split) and _comma[split.index(x)]))
            if all(len(x.split()) >= 2 for x in split) and not any(_given(x) for x in split[1:]):
                pieces = split                             # 'SMITH JOHN & JONES MARY': two people; 'ANNA & ALBERT': keep whole
            elif len(split[0].split()) >= 2:
                # 'SAMPLER ADAMO & ROSA' = SAMPLER ADAMO and SAMPLER ROSA: a lone first name takes the surname before it, never
                # searched alone
                pieces, sur = [], split[0].split()[0]
                for x in split:
                    w = x.split()
                    if x is split[0] or not _given(x): sur = w[0]; pieces.append(x)
                    else: pieces.append(f"{sur} {x}")             # 'CLARA H' after 'EXAMPLE ALBERT S A' = EXAMPLE CLARA H
        for x in pieces:
            x = re.sub(r"[.,']", " ", x.upper())
            x = re.sub(r"\bAVEENUE\b|\bAVNUE\b|\bAVENEU\b", "AVENUE", x)                   # tax-list typos
            x = re.sub(r"\bASSOCITATES\b|\bASSOCIATS\b|\bASSOCAITES\b", "ASSOCIATES", x)
            core = re.sub(r"\s+", " ", _SUFFIX.sub(" ", x)).strip()
            full = re.sub(r"\s+", " ", x).strip()
            name = core if len(core.split()) >= 2 else full
            if len(name) >= 4 and name not in out:
                out.append(name)
    return out


def ms_date(v):
    m = re.match(r"/Date\((\d+)\)/", v or "")
    return datetime.datetime.utcfromtimestamp(int(m.group(1)) / 1000).strftime("%Y-%m-%d") if m else ""


def main():
    global CACHE
    a = sys.argv[1:]
    if not a:
        fail(__doc__)
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    if "--block" in a:                                                 # Dec 22: every document on a tax block, whoever the parties are
        dfrom, dto = opt("--from", "01/01/2019"), opt("--to", datetime.date.today().strftime("%m/%d/%Y")); rows = []
        for b in opt("--block").split(","):
            got = legal_search(b, dfrom, dto, opt("--lot", "")); got = [r for r in got if town_of(r) in ("", "0906")]
            rows += got; print(f"block {b}: {len(got)} documents", flush=True)
        write_deeds(opt("--out", "county_blocks.csv"), rows); return
    if "--doc-type" in a:                                              # Dec 22: every document of one type, a year at a time
        code = opt("--doc-type", "120"); y0 = datetime.datetime.strptime(opt("--from", "01/01/2000"), "%m/%d/%Y").date()
        y1 = datetime.datetime.strptime(opt("--to", datetime.date.today().strftime("%m/%d/%Y")), "%m/%d/%Y").date(); rows = []
        for y in range(y1.year, y0.year - 1, -1):
            x, z = max(y0, datetime.date(y, 1, 1)), min(y1, datetime.date(y, 12, 31))
            got = doc_type_search(code, x.strftime("%m/%d/%Y"), z.strftime("%m/%d/%Y")); rows += got; print(f"{y}: {len(got)} documents", flush=True)
        json.dump(rows, open(opt("--out", "county_doc_type").replace(".csv", "") + ".json", "w"))
        write_deeds(opt("--out", "county_doc_type.csv"), rows); return
    if "--price" in a or "--find-prices" in a:                         # Dec 22: price searches, no names
        lo, _, hi = opt("--price", "100000").replace(",", "").replace("$", "").partition("-")
        lo, hi = int(lo), int(hi or 999999999)
        if "--from" not in a: fail("a price search needs --from MM/DD/YYYY")
        dfrom, dto = opt("--from"), opt("--to", datetime.date.today().strftime("%m/%d/%Y"))
        if "--find-prices" in a:
            town, only = opt("--town", "0906"), None
            if "--only" in a:
                only = {(r.get("InstrumentNumber") or r.get("instrument") or "").strip() for r in csv.DictReader(open(opt("--only"), encoding="utf-8-sig"))} - {""}
                if not only: fail("--only file has no InstrumentNumber or instrument column")
            rows, pr = find_prices(lo, hi, dfrom, dto, float(opt("--within", "5")),
                                   lambda r: r["InstrumentNumber"] in only if only is not None else town in ("all", town_of(r)))
            write_deeds(opt("--out", "county_deed_prices.csv"), rows, pr)
        else:
            rows = []
            for x, y in months(dfrom, dto):
                got = price_search(lo, hi, x, y); rows += got; print(f"{x} to {y}: {len(got)} deeds")
            write_deeds(opt("--out", "county_deeds_by_price.csv"), rows)
        return
    deeds = "--deeds-only" in a
    one = a[a.index("--name") + 1] if "--name" in a else None          # Dec 12: one name from the command line
    out = a[a.index("--out") + 1] if "--out" in a else None            # Dec 12: a separate file with this run's names only
    targets, prio, dfrom = (None if one else a[0]), None, "01/01/1990"
    if "--priority" in a:
        prio = a[a.index("--priority") + 1]
    if "--from" in a:
        dfrom = a[a.index("--from") + 1]
    dto = datetime.date.today().strftime("%m/%d/%Y")
    if "--cache" in a: CACHE = a[a.index("--cache") + 1]
    os.makedirs(CACHE, exist_ok=True)
    todo = []
    trows = [{"search_names": one, "purpose": "command line (--name)", "group": ""}] if one else \
        list(csv.DictReader(open(targets, encoding="utf-8")))
    for t in trows:
        if prio and t.get("priority") != prio:
            continue
        for n in clean_names(t.get("search_names")):
            if n not in [x for x, _ in todo]:
                todo.append((n, t))
    print(f"{len(todo)} name searches")
    s = None
    for i, (n, t) in enumerate(todo, 1):
        fn = os.path.join(CACHE, re.sub(r"[^A-Za-z0-9]+", "_", n)[:80] + ("__deeds" if deeds else "") + ".json")
        if os.path.exists(fn):
            continue
        s = s or session()
        rows = search(s, n, dfrom, dto, deeds)
        json.dump({"name": n, "searched": dto, "rows": rows}, open(fn, "w"))
        print(f"[{i}/{len(todo)}] {n}: {len(rows)} index rows" + ("  <- very broad, check the name" if len(rows) > 1500 else ""))
        pause()
    # combined CSV
    meta = {}
    for t in trows:
        for n in clean_names(t.get("search_names")):
            meta.setdefault(n, (t.get("purpose"), t.get("group")))
    cols = ["search_name", "purpose", "group", "party", "name", "cross_party", "book_type", "book_page", "record_date",
            "doc_type", "instrument", "legal", "transaction_item_id"]
    mine = {os.path.join(CACHE, re.sub(r"[^A-Za-z0-9]+", "_", n)[:80] + ("__deeds" if deeds else "") + ".json") for n, _ in todo}
    with open(out or OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for fn in sorted(os.listdir(CACHE)):
            if out and os.path.join(CACHE, fn) not in mine:
                continue
            d = json.load(open(os.path.join(CACHE, fn)))
            p, g = meta.get(d["name"], ("", ""))
            for r in d["rows"]:
                w.writerow([d["name"], p, g, r.get("Party"), r.get("Name"), r.get("CrossPartyName"), r.get("BookType"),
                            r.get("BookPage"), ms_date(r.get("RecordDate")), r.get("DocTypeDescription"),
                            r.get("InstrumentNumber"), (r.get("DocLegalDescription") or "").strip(), r.get("TransactionItemId")])
    print("wrote", out or OUT)


if __name__ == "__main__":
    main()


# ---- Shortest safe search form ----
# The county index search matches names that START with the search text, so trailing words like OWNER, LLC, II, AVE,
# RLTY or a year only narrow it and miss spellings the clerk used (REALTY vs RLTY, AVENUE vs AVE). search_core drops
# them from the end while the rest stays distinctive; search_variants spells out abbreviations left inside the name.
_TRAIL = set("LLC INC CORP CO LP LTD ASSOC ASSOCS ASSOCIATES ASSN OWNER OWNERS LESSOR GROUND AIA II III IV V VI VII "
             "APT APTS APARTMENTS RLYY MGT MNGT MGMT MANAGEMENT HOLDINGS HOLDING HLDGS REALTY RLTY REALITY PROPERTIES PROPERTY PROP "
             "REDEV REDEVELOPMENT DEVELOPMENT DEV UR RENEWAL URBAN PARTNERS PARTNERSHIP PTN VENTURES ENTERPRISES ENT INVESTMENTS "
             "INVESTORS GROUP AVE AVENUE AV ST STREET BLVD BOULEVARD PL PLACE DR DRIVE RD ROAD CT COURT TER TERRACE JC NJ".split())
_ABBR = {"SQ": "SQUARE", "NY": "NEW YORK", "MLK": "MARTIN LUTHER KING", "JFK": "KENNEDY", "AVE": "AVENUE", "ST": "STREET",
         "RLTY": "REALTY", "APT": "APARTMENTS", "APTS": "APARTMENTS", "MGT": "MANAGEMENT", "BLVD": "BOULEVARD", "PL": "PLACE",
         "DR": "DRIVE", "JC": "JERSEY CITY", "MT": "MOUNT", "1ST": "FIRST", "2ND": "SECOND", "3RD": "THIRD", "4TH": "FOURTH",
         "5TH": "FIFTH", "6TH": "SIXTH", "7TH": "SEVENTH", "8TH": "EIGHTH", "9TH": "NINTH", "10TH": "TENTH", "11TH": "ELEVENTH",
         "12TH": "TWELFTH", "MLK": "M L KING"}
_COMMONWORD = set("ECONOMIC GENERAL NATIONAL AMERICAN UNITED FIRST CITY URBAN METRO GOLDEN ROYAL STAR SUN GREEN NEW GRAND PARK "
                  "EMPIRE LIBERTY HUDSON JERSEY GARDEN UNIVERSAL INTERNATIONAL GLOBAL PREMIER PRIME ELITE SUMMIT CENTRAL "
                  "MONTGOMERY WASHINGTON PORT HARBOR RIVER OCEAN BAY STATE UNION HOME HOMES CAPITAL EQUITY ALLIANCE".split())
_CFIRST = None
def _county_first():
    """How often a word starts a name in the county index results we already hold (a common first word is too broad)."""
    global _CFIRST
    if _CFIRST is None:
        import csv as _csv, collections as _co, glob as _g
        _CFIRST = _co.Counter()
        fs = sorted(_g.glob("county_index_results_*.csv") + _g.glob("out/source_data_*/county_register/county_index_results_all_*.csv"), key=os.path.getsize)   # largest = the full file
        if fs:
            seen = set()
            for r in _csv.DictReader(open(fs[-1], encoding="utf-8-sig")):
                for n in (r.get("name"), r.get("cross_party")):
                    if n and n not in seen:
                        seen.add(n); t = re.split(r"[^A-Z0-9]+", n.upper())
                        if t and t[0]: _CFIRST[t[0]] += 1
    return _CFIRST
_STREETW = None
def _streetwords():
    global _STREETW
    if _STREETW is None:
        import csv as _csv
        _STREETW = set()
        if os.path.exists("jc_lot_portfolios.csv"):
            for r in _csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
                _STREETW.update(t for t in re.split(r"[^A-Z]+", (r.get("address") or "").upper()) if len(t) > 2)
    return _STREETW
_TOKFREQ = None
def _tokfreq():
    global _TOKFREQ
    if _TOKFREQ is None:
        import csv as _csv, collections as _co
        _TOKFREQ = _co.Counter()
        if os.path.exists("jc_lot_portfolios.csv"):
            for r in _csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
                _TOKFREQ.update(set(re.split(r"[^A-Z0-9]+", (r.get("owner_raw") or "").upper())))
    return _TOKFREQ


def _distinct(w):
    """Enough left to search: two words (not a number plus one common word), or one rare word (<= 3 tax-list owners)."""
    if not w: return False
    if len(w) == 1:
        t = w[0]
        return (len(t) >= 4 and not t.isdigit() and _tokfreq()[t] <= 3 and t not in _TRAIL and t not in _COMMONWORD
                and (t not in _streetwords() or re.search(r"\d", t)) and _county_first()[t] <= 3)
    if len(w) == 2 and w[0][0].isdigit() and w[1] in _TRAIL: return False
    if sum(len(t) == 1 and t.isalpha() for t in w) * 2 >= len(w): return False   # 'P M K' alone: keep 'P M K ENTERPRISES'
    return True


def search_core(n):
    w = re.sub(r"[^A-Z0-9 &-]", " ", n.upper()).split()
    while w and (w[-1] in _TRAIL or re.fullmatch(r"(19|20)\d\d", w[-1]) or w[-1] == "&"):
        if not _distinct(w[:-1]): break
        w.pop()
    return " ".join(w)


def search_variants(n):
    """The core plus spelled-out forms of abbreviations inside it (JOURNAL SQ PLAZA -> JOURNAL SQUARE PLAZA)."""
    core = search_core(n); out = [core]
    w = core.split()
    for i in range(1, len(w)):                                                  # possessive: CHAN S -> CHANS
        if w[i] == "S" and len(w[i - 1]) > 2:
            v = " ".join(w[:i - 1] + [w[i - 1] + "S"] + w[i + 1:])
            if v not in out: out.append(v)
    for i, t in enumerate(w):
        if t in _ABBR and not (t in ("W", "E", "N", "S") and i != 1) and not (t == "ST" and i == 0):
            v = " ".join(w[:i] + [_ABBR[t]] + w[i + 1:])
            if v not in out: out.append(v)
    rev = {v: k for k, v in _ABBR.items() if len(v.split()) == 1}
    for i, t in enumerate(w):
        if t in rev:
            v = " ".join(w[:i] + [rev[t]] + w[i + 1:])
            if v not in out: out.append(v)
    return out
