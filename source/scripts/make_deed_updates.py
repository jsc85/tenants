"""New owners from county deeds recorded after the tax list's owner date (Oct 1 2025).
Reads every county price-search export (county_consideration_*.csv, from pull_county_index.py --price or the site's
"Export to CSV") and writes
  deed_owner_updates.csv   lots whose newest whole-property deed names a new owner; build_portfolios.py applies it
  deed_owner_review.csv    deeds on our lots that were NOT applied, with the reason
A deed is applied only when it is for the whole lot, the lot number is ours, and either the seller is the owner we show
or the address on the deed is the lot's address."""
import csv, glob, re, collections, difflib
csv.field_size_limit(10**9)
P = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
OV = {r["lot_id"]: r for r in csv.DictReader(open("owner_overrides.csv", encoding="utf-8"))}
# owner before any earlier run of this file: the tax list's, or the researched one
# deeds under $100,000 that were added by hand after review stay in the list (they are not in the price search)
HAND = [r for r in csv.DictReader(open("deed_owner_updates.csv", encoding="utf-8")) if "approved" in r["basis"]]
def owner_now(l): return (OV.get(l, {}).get("owner_override") or "").strip() or P[l]["owner_raw"].split("%")[0]
ABBR = {"AVENUE": "AVE", "STREET": "ST", "BOULEVARD": "BLVD", "PLACE": "PL", "DRIVE": "DR", "ROAD": "RD", "TERRACE": "TER", "COURT": "CT",
        "FIRST": "1ST", "SECOND": "2ND", "THIRD": "3RD", "FOURTH": "4TH", "FIFTH": "5TH", "SIXTH": "6TH", "SEVENTH": "7TH", "EIGHTH": "8TH",
        "NINTH": "9TH", "TENTH": "10TH", "ELEVENTH": "11TH", "MARTIN": "ML", "LUTHER": ""}
SUF = re.compile(r"\b(LLC|L L C|INC|CORP|CORPORATION|LP|L P|LLP|LTD|LIMITED LIABILITY COMPANY|LIMITED PARTNERSHIP|URBAN RENEWAL|UR|U R|CO|COMPANY|TR|TRUST|EXR|ADM|ETAL|ET AL|JR|SR|THE)\b")
def norm(s): return re.sub(r"\s+", " ", SUF.sub(" ", re.sub(r"[^A-Z0-9& ]", " ", re.sub(r"[.']", "", (s or "").upper())))).strip()
def toks(s): return {t for t in re.split(r"[ &]+", norm(s)) if len(t) > 1}
def same(a, b):
    x, y = norm(a).replace(" ", ""), norm(b).replace(" ", "")
    if not x or not y: return False
    if x == y or (min(len(x), len(y)) >= 8 and (x.startswith(y) or y.startswith(x))): return True
    if difflib.SequenceMatcher(None, x, y).ratio() >= .88: return True
    num = lambda s: set(re.findall(r"\d+", s))
    A, B = toks(a), toks(b)
    if num(norm(a)) or num(norm(b)): return False                       # '92 WOODLAWN' and '94 WOODLAWN' are not the same
    return len(A & B) >= 2                                               # people: surname + first name
def shares(a, b):
    """any word of 4+ letters in common, small spelling differences allowed (not street words, not LLC)"""
    st = {"AVENUE", "STREET", "REALTY", "HOLDINGS", "PROPERTIES", "GROUP", "HOUSE", "HOMES", "JERSEY", "CITY", "INVESTMENTS", "MANAGEMENT"}
    A = [t for t in toks(a) if len(t) >= 4 and t not in st]; B = [t for t in toks(b) if len(t) >= 4 and t not in st]
    return any(x == y or difflib.SequenceMatcher(None, x, y).ratio() >= .84 or (min(len(x), len(y)) >= 5 and (x in y or y in x)) for x in A for y in B)
def addr(a):
    a = re.sub(r"^\s*(\d+)(?:[ ,&]+\d+)+(?= [A-Z])", lambda m: f"{m.group(1)}-{re.findall(r'[0-9]+', m.group(0))[-1]}", (a or "").upper())  # '17 19 23 & 25 X'
    w = [ABBR.get(t, t) for t in re.sub(r"[^A-Z0-9 -]", " ", (a or "").upper()).split()]; w = [t for t in w if t]
    m = re.match(r"(\d+)(?:-(\d+))?", w[0]) if w else None
    if not m or len(w) < 2: return None
    st = w[2] if w[1] in ("WEST", "EAST", "W", "E", "N", "S", "ST") and len(w) > 2 else w[1]
    lo = int(m.group(1)); hi = int(m.group(2) or lo)
    if hi < lo: hi = int(str(lo)[:len(str(lo)) - len(str(hi))] + str(hi))
    return lo, hi, st
def same_addr(a, b):
    x, y = addr(a), addr(b)
    return bool(x and y and x[2] == y[2] and x[0] <= y[1] + 2 and y[0] <= x[1] + 2)
def lots_of(L):
    m = re.search(r"Lot:\s*(.*?)\s*Blk:\s*(.*?)\s*(?:Municipality|Address|Qualifier|$)", L)
    if not m: return []
    ls = re.findall(r"\d+(?:\.\d+)?", re.sub(r"\bAND\b|&", ",", m.group(1))); bs = re.findall(r"\d+(?:\.\d+)?", m.group(2))
    return [f"{b}-{l}" for b in bs for l in ls]
UNIT = re.compile(r"\b(UNIT|UNITS|APT|APARTMENT|QUALIFIER|PENTHOUSE|CONDO\w*|PARKING|RETAIL)\b|#|\bP/O\b|PART OF|PORTION|\bC\d{4}\b", re.I)
PUBLIC = re.compile(r"PUBLIC SERVICE ELECTRIC|\bPSE&?G\b|ENVIRONMENTAL PROTECTION|NJDEP|^JERSEY CITY CITY OF|^CITY OF JERSEY|REDEVELOPMENT AGENCY|STATE OF NEW JERSEY|TRANSIT")
D = {}
import county_records
for _ in (1,):
    for r in county_records.price_rows("price 100k+", "price search"):
        L = r["DocLegalDescription"]; m = re.search(r"Municipality:\s*(\d+)", L)
        if (m and m.group(1) != "0906") or not r["DocTypeDescription"].startswith("DEED"): continue
        mo, d, y = r["RecordDate"].split()[0].split("/"); r["date"] = f"{y}-{int(mo):02d}-{int(d):02d}"; D[r["InstrumentNumber"]] = r
by = collections.defaultdict(list)
for r in D.values():
    for l in lots_of(r["DocLegalDescription"]): by[l].append(r)
# Checked Dec 22: of priced deeds recorded Jul and Aug 2026, our owner names already show the buyer on nearly all; from the first
# days of September they show the seller. So the names are current to about this date, and older deeds are only reviewed.
NAMES_THROUGH = "2026-09-01"
ratio = lambda a, b: difflib.SequenceMatcher(None, norm(a).replace(" ", ""), norm(b).replace(" ", "")).ratio()
use, rev = [], []
for l, rs in by.items():
    rs.sort(key=lambda r: (r["date"], r["InstrumentNumber"])); r = rs[-1]; L = r["DocLegalDescription"]
    a = re.search(r"Address:\s*(.*?)(?:\s*Qualifier.*)?$", L); a = a.group(1) if a else ""
    base = dict(lot_id=l, recorded=r["date"], book_page=r["BookPage"], seller=r["DirectName"], buyer=r["IndirectName"], deed_address=a)
    if l not in P: rev.append(dict(base, our_owner="", homes="", reason="lot number not on the tax list")); continue
    p = P[l]; now = owner_now(l); base.update(our_owner=now, homes=p["units"])
    s_ok = any(same(x["DirectName"], now) for x in rs); a_ok = same_addr(a, p["address"])
    co = re.compile(r"\b(LLC|INC|CORP|LP|L P)\b")
    if not s_ok and not a_ok and shares(r["DirectName"], now) and len(lots_of(L)) > 1 and co.search(r["DirectName"].upper()): s_ok = True   # several lots, one deed
    why = ("condo unit or part of the lot" if UNIT.search(L) else
           "condo or co-op on the tax list" if re.search(r"CONDO|CO-OP|COOPERATIVE|ASSOC\.? *INC", p["owner_raw"].upper()) or (p.get("tenure") or "").lower().startswith("condo") else
           "several buyers, probably units" if len({norm(x["IndirectName"]) for x in rs}) > 2 else
           "buyer is a utility or agency (easement, not a sale)" if PUBLIC.search(r["IndirectName"].upper()) else
           "buyer and seller are the same" if norm(r["DirectName"]) == norm(r["IndirectName"]) else
           "already the owner shown" if (same(r["IndirectName"], now) or shares(r["IndirectName"], now)) and not (s_ok or shares(r["DirectName"], now)) else
           "already the owner shown" if ratio(r["IndirectName"], now) >= .85 and ratio(r["IndirectName"], now) > ratio(r["DirectName"], now) else
           "owner already researched by hand" if (OV.get(l, {}).get("owner_override") or "").strip() else
           "seller and address both differ from ours" if not (s_ok or a_ok) else
           "recorded before Sep 2026 and seller is not our owner" if r["date"] < NAMES_THROUGH and not s_ok and not shares(r["DirectName"], now) else
           "seller is not our owner on a building of 5+ homes, probably a unit" if not s_ok and not shares(r["DirectName"], now) and float(p["units"] or 0) >= 5
               and not re.search(r"\b(LLC|INC|CORP|LP)\b", r["DirectName"].upper()) else
           "seller is not our owner on a building of 5+ homes, probably a unit" if re.search(r"ASSOCIATION|ASSOC\b", now.upper()) and not s_ok else "")
    (rev if why else use).append(dict(base, reason=why) if why else dict(base, basis="seller and address match" if s_ok and a_ok else "seller matches" if s_ok else "address matches; seller spelled differently" if shares(r["DirectName"], now) else "address matches; seller not our owner"))
F = ["lot_id", "buyer", "recorded", "book_page", "seller", "our_owner", "homes", "deed_address", "basis"]
use += [r for r in HAND if r["lot_id"] not in {x["lot_id"] for x in use}]
use.sort(key=lambda r: -float(r["homes"] or 0)); rev.sort(key=lambda r: -float(r["homes"] or 0))
for fn, rows, cols in (("deed_owner_updates.csv", use, F), ("deed_owner_review.csv", rev, F[:-1] + ["reason"])):
    w = csv.DictWriter(open(fn, "w", newline="", encoding="utf-8"), fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
print("deeds in Jersey City", len(D), "| lots updated", len(use), collections.Counter(r["basis"] for r in use))
print("not applied", collections.Counter(r["reason"] for r in rev))
