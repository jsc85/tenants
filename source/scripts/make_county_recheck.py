"""County recheck list: after the list-14 pull, every name whose search form had the problems in
county_search_cleanup_notes.md, plus list-14 names not searched yet, as one clean search name per row in the pull
script's format. A row is left out when the county's prefix search already covered it: a name already searched
equals it or is the start of it.
Variants (notes 1-8): every combination, not one swap at a time -
  REALTY/RLTY, APARTMENTS/APTS, MANAGEMENT/MGT, DEVELOPMENT/DEV, PROPERTIES/PROP, ASSOCIATES/ASSOC, AVENUE/AVE,
  STREET/ST (not at the start), SQUARE/SQ, JC/JERSEY CITY, the Martin Luther King set (MLK, M L KING, MARTIN LUTHER KING,
  MARTIN L KING, DR M L KING), ordinals; the company stem without series words after it (JC CAPITAL FUND MLK ->
  JC CAPITAL FUND); number-first form of reversed addresses (BERGEN AVE 669 -> 669 BERGEN); trailing CONDO, ELDERLY,
  series numbers dropped. Bare street names and one-word searches are flagged, not dropped.
Usage: python3 make_county_recheck.py <results.csv>  -> county_targets_15_recheck.csv"""
import csv, re, sys, itertools, collections
import pull_county_index as p
csv.field_size_limit(10 ** 9)
RES = sys.argv[1] if len(sys.argv) > 1 else "county_index_results_2026-12-02b.csv"

def nk(s): return " ".join(re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper()).split())

searched, tag = set(), {}
for r in csv.DictReader(open(RES, encoding="utf-8")):
    k = nk(r["search_name"]); searched.add(k)
    if r["group"] or r["purpose"]: tag.setdefault(r["search_name"], (r["purpose"], r["group"]))
SLIST = sorted(searched)
import bisect
def covered(v):
    """The county search matches names that start with the search text, so 'KNS PROP' covers 'KNS PROPERTIES'."""
    k = nk(v)
    if k in searched: return "searched"
    for i in range(len(k) - 1, 2, -1):
        if k[:i] in searched and (k[i - 1] != " "): return "covered by '" + k[:i] + "'"
    return ""

MLK = ["MLK", "M L KING", "MARTIN LUTHER KING", "MARTIN L KING", "DR M L KING"]
PAIRS = [("REALTY", "RLTY"), ("APARTMENTS", "APTS"), ("MANAGEMENT", "MGT"), ("DEVELOPMENT", "DEV"), ("PROPERTIES", "PROP"),
         ("ASSOCIATES", "ASSOC"), ("AVENUE", "AVE"), ("SQUARE", "SQ"), ("JERSEY CITY", "JC"), ("BOULEVARD", "BLVD"),
         ("FIRST", "1ST"), ("SECOND", "2ND"), ("THIRD", "3RD"), ("FOURTH", "4TH"), ("FIFTH", "5TH"), ("SIXTH", "6TH"),
         ("SEVENTH", "7TH"), ("EIGHTH", "8TH"), ("NINTH", "9TH"), ("TENTH", "10TH"), ("ELEVENTH", "11TH"), ("TWELFTH", "12TH")]
ALT = {}
for a, b in PAIRS:
    ALT[a] = [a, b]; ALT[b] = [a, b]
ALT["APT"] = ["APARTMENTS", "APTS"]; ALT["JFK"] = ["JFK", "KENNEDY", "JOHN F KENNEDY"]; ALT["AVNUE"] = ALT["AVEENUE"] = ALT["AVENEU"] = ["AVENUE", "AVE"]; ALT["RLYY"] = ["REALTY", "RLTY"]
DROP_TRAIL = {"CONDO", "CONDOMINIUM", "ELDERLY", "LLC", "INC", "CORP", "CO", "LP", "LTD", "OWNER", "OWNERS", "II", "III", "IV", "AIA"}
STEM = {"CAPITAL", "FUND", "EQUITIES", "EQUITY", "PARTNERS", "INVESTMENTS", "INVESTORS", "VENTURES", "HOLDINGS", "GROUP",
        "ENTERPRISES", "PROPERTIES", "REALTY", "MANAGEMENT", "DEVELOPMENT", "ASSOCIATES"}
STREETS = {"AVENUE", "AVE", "STREET", "ST", "BOULEVARD", "BLVD", "PLACE", "PL", "DRIVE", "DR", "ROAD", "RD", "COURT", "CT", "TERRACE", "TER"}

def tokens(n):
    s = " " + nk(n) + " "
    for m in MLK + ["M L K", "MARTIN LUTHER KING JR", "DR MARTIN LUTHER KING"]:
        s = s.replace(" " + m + " ", " <MLK> ")
    s = s.replace(" JERSEY CITY ", " <JC> ")
    return s.split()

def expand(tok):
    out = []
    for i, t in enumerate(tok):
        if t == "<MLK>": out.append(MLK)
        elif t == "<JC>": out.append(["JERSEY CITY", "JC"])
        elif t == "ST" and i > 0: out.append(["STREET", "ST"])
        elif t in ALT: out.append(ALT[t])
        else: out.append([t])
    combos = list(itertools.product(*out))
    return [" ".join(c) for c in combos[:40]]

def bare(t):
    """A street name alone (CENTRAL AVE, FIFTH ST): far too broad as a search."""
    t = [x for x in t if x not in ("<JC>",)]
    return 1 <= len(t) <= 3 and t[-1] in STREETS and not any(re.search(r"\d", x) for x in t)

def forms(n):
    """(search name, why) for one name: core, stem, number-first, every spelling combination."""
    tok = tokens(n)
    full = list(tok)
    while tok and (tok[-1] in DROP_TRAIL or re.fullmatch(r"\d{1,3}|(19|20)\d\d", tok[-1]) and len(tok) > 2 and not tok[0].isdigit()
                   and not bare(tok[:-1])):
        tok = tok[:-1]                                                     # series numbers, CONDO, ELDERLY...
    bases = [(tok, "")]
    for i in range(len(tok) - 1, 0, -1):                                   # company stem: cut words after the last stem word
        if tok[i] in STEM and i < len(tok) - 1 and i >= 1:
            bases.append((tok[:i + 1], "company stem (covers the series LLCs after it)")); break
    if len(tok) >= 2 and re.fullmatch(r"\d+[A-Z]?", tok[-1]) and not tok[0].isdigit():
        street = [t for t in tok[:-1] if t not in STREETS]
        if street: bases.append(([tok[-1]] + street, "reversed address: number first"))
    out = []
    for b, why in bases:
        if bare(b) and why == "":
            b = full                                                       # keep the rest of the name with a bare street
        core = p.search_core(" ".join(b).replace("<MLK>", "MLK").replace("<JC>", "JC"))
        ct = tokens(core) if core else b
        if bare(ct): ct = b
        for v in expand(ct):
            out.append((v, why))
    return out

# names to process: everything searched so far plus list-14 names
names = collections.OrderedDict()
for r in csv.DictReader(open(RES, encoding="utf-8")):
    names.setdefault(r["search_name"], (r["purpose"], r["group"], "searched"))
T14 = list(csv.DictReader(open("county_targets_14.csv", encoding="utf-8")))
for t in T14:
    names.setdefault(t["search_names"], (t["purpose"], t["group"], "list 14, not searched yet" if not covered(t["search_names"]) else "list 14"))
t14 = {t["search_names"]: t for t in T14}

PROB = [(re.compile(r"\bRLTY\b"), "RLTY in the name"), (re.compile(r"\bAPTS?\b"), "APTS in the name"), (re.compile(r"\bAVE\b"), "AVE in the name"),
        (re.compile(r"\b(MLK|M L KING|MARTIN L(UTHER)? KING)\b"), "Martin Luther King spelling"), (re.compile(r"\b(JC|JERSEY CITY)\b"), "JC / Jersey City"),
        (re.compile(r"\b(MGT|DEV|PROP|ASSOC|SQ|BLVD)\b"), "abbreviation"), (re.compile(r"\b(CONDO|ELDERLY)\b"), "trailing CONDO / ELDERLY"),
        (re.compile(r"[A-Z] \d+[A-Z]?$"), "number at the end (series or reversed address)")]
rows, seen = [], set()
for n, (purpose, group, status) in names.items():
    k = nk(n)
    probs = [why for rx, why in PROB if rx.search(k)]
    if status == "searched" and not probs: continue                      # clean name, nothing to recheck
    for v, why in forms(n):
        if not v or v in seen: continue
        cv = covered(v)
        if cv: continue
        seen.add(v)
        w = v.split(); chk = []
        if len(w) == 1: chk.append("one-word search: check the result count")
        if len(w) == 2 and w[1] in STREETS: chk.append("bare street name: too broad alone, check before running")
        if any(len(t) >= 4 and not re.search(r"[AEIOUY]", t) and not t.isdigit() and t not in ALT for t in w): chk.append("unclear word (no vowels): look before running")
        if "SWEB" in w: chk.append("unclear word SWEB (compare SWB JC MLK 9): look before running")
        t = t14.get(n, {})
        rows.append(dict(priority=1 if status != "searched" else 2,
                         purpose="; ".join([x for x in [status if status != "searched" else "searched as '" + n + "'", why] + probs if x]),
                         search_names=v, address=t.get("address", ""), group=group or t.get("group", ""), lots=t.get("lots", ""),
                         homes=t.get("homes", ""), what_to_pull="mortgages, liens, lis pendens, deeds, links to other companies",
                         cleaned_from=n, tax_list_name=t.get("tax_list_name", ""), check="; ".join(chk)))
keep = set(r["search_names"] for r in rows)
def inlist(v):
    for i in range(len(v) - 1, 2, -1):
        if v[:i] in keep and v[i - 1] != " ": return True
    return False
rows = [r for r in rows if not inlist(r["search_names"])]
rows.sort(key=lambda r: (r["priority"], r["group"], r["search_names"]))
F = ["priority", "purpose", "search_names", "address", "group", "lots", "homes", "what_to_pull", "cleaned_from", "tax_list_name", "check"]
w = csv.DictWriter(open("county_targets_15_recheck.csv", "w", newline="", encoding="utf-8"), fieldnames=F); w.writeheader(); w.writerows(rows)
print("rows", len(rows), collections.Counter(r["priority"] for r in rows), "| flagged", sum(bool(r["check"]) for r in rows))
print("list 14 not searched:", sum(1 for t in T14 if not covered(t["search_names"])))
