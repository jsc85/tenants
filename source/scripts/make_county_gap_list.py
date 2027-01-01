"""County coverage gaps: owners of lots in the landlord table's groups and in private groups holding 2+
vacant lots whose names no county search has covered yet (no searched name equals the cleaned owner name or is the start
of it; the county search matches the start of a name). One clean search name per row, pull-script format.
Also every owner in a land assemblage (find_assemblages.py: the assembler and the owners of gap lots), people included.
Priority 1: companies in landlord-table groups, and all assemblage owners; 2: companies in vacant-lot groups only; 3: people (either kind).
Banks, public bodies and utilities are left out.
Usage: python3 make_county_gap_list.py <county results.csv>  -> county_targets_21_new.csv (names not already on lists 16-20)"""
import csv, json, collections, re, sys
import pull_county_index as p
csv.field_size_limit(10 ** 9)
# spelling variants (county_search_cleanup_notes.md): reuse the recheck list's rules without running its list
_src = open("make_county_recheck.py", encoding="utf-8").read()
_g = {"__name__": "rules", "sys": sys}
_argv, sys.argv = sys.argv, [sys.argv[0], sys.argv[1]]
exec(_src.split("# names to process")[0], _g)
sys.argv = _argv
forms = _g["forms"]
nk = lambda s: " ".join(re.sub(r"[^A-Z0-9 &]", " ", (s or "").upper()).replace("&", " & ").split())
S = {nk(r["search_name"]) for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
def covered(v):
    k = nk(v)
    return any(k[:i] in S for i in range(len(k), 3, -1))
s = open("jc_housing_map.html").read(); i = s.find('"dash":'); dash, _ = json.JSONDecoder().raw_decode(s[i + 7:])
LAND = {x["id"] for x in dash}
VAC = {g["id"] for g in json.load(open("out/vacant_map_internal/groups.json")) if (g.get("vl") or 0) >= 2 and g.get("t") in ("co", "ind")}
#: close out groups with 10+ lots or a top-10% incident rate, and 40+ homes (about 100 residents); target_groups_2026-12-12.csv
import os as _os
TGT = {r["portfolio_id"] for r in csv.DictReader(open("target_groups_2026-12-12.csv", encoding="utf-8"))} if _os.path.exists("target_groups_2026-12-12.csv") else set()
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
CO = re.compile(r"\b(RLTY|APTS|MGT|LLC|L L C|INC|CORP|CO|COMPANY|LP|L P|LTD|ASSOC|ASSOCIATES|REALTY|HOLDINGS?|PROPERTIES|TRUST|PARTNERS|GROUP|"
                r"URBAN RENEWAL|MANAGEMENT|ENTERPRISES?|ENTERP|DEVELOPMENT|OWNER|INVESTMENTS?|VENTURES?)\b")
SKIP = re.compile(r"BANK|SAVINGS|MORTGAGE|CITY OF|JERSEY CITY (REDEV|HOUSING|INCINERATOR|MUNICIPAL)|COUNTY|STATE OF|BOARD OF ED|"
                  r"HOUSING AUTH|TRANSIT|PORT AUTH|PSE&G|PUBLIC SERVICE|CONRAIL|RAILROAD|RAILWAY|TURNPIKE|VERIZON|UNITED STATES|"
                  r"SUEZ|UNITED WATER|SECRETARY OF|CONDO|CONDOMINIUM|HOMEOWNERS|OWNERS ASS|OWNER S ASS", re.I)
def names(owner):
    o = re.sub(r"\bRALTY\b", "REALTY", owner.upper())
    o = re.sub(r"\s+LTD\s+PRTNRSHP.*$", "", o)
    parts = [o]
    if CO.search(o) and " & " in o:                       # "WEST SIDE DG LLC & MOJO WEST SIDE LLC": two companies
        parts = [x for x in re.split(r"(?:(?<=LLC)|(?<=INC)|(?<=CORP))\s*&\s*", o)]
    out = []
    for x in parts:
        if not CO.search(x):                              # people: "SMITH JANE M & JONES ANNA R", "SAMPLE JOHN E & CLARA A"
            sur = x.split()[0] if x.split() else ""
            for j, y in enumerate(x.split(" & ")):
                w = [t for t in y.split() if t not in ("TRUSTEE", "TR", "ETAL", "ET", "AL", "JR", "SR", "EST", "ESTATE", "OF")]
                if not w: continue
                if j and len(w) == 1:                     # "... & SAMIRA": second person shares the surname
                    w = [sur] + w
                elif j and len(w) == 2 and len(w[1]) == 1:  # "& CLARA A" (shared surname) or "& SAMPLE S" (own surname)
                    out.append(f"{sur} {w[0]}")           # both kept; the check column says so
                out.append(" ".join(w[:2]))
        else:
            ws = re.sub(r"[^A-Z0-9 &]", " ", x).replace("&", " & ").split()
            if ws and ws[0] == "THE": ws = ws[1:]
            fixed = [typo_fix(w) for w in ws]
            raw_vs = []
            for cand in ([ws, fixed] if fixed != ws else [ws]):
                st = stem([w for w in cand if w != "&"])
                st_amp = cand[:len(st) + cand[:len(st) + 1].count("&")]
                if "&" in st_amp:                                 # the index keeps "&": GRAND & JERSEY LLC
                    while st_amp and st_amp[-1] == "&": st_amp = st_amp[:-1]
                    vs = [" ".join(st_amp), " ".join("AND" if w == "&" else w for w in st_amp)]
                else:
                    vs = [v for v, _why in forms(" ".join(st))
                          if not (_why.startswith("reversed") and st[0] not in _STREET)] or [" ".join(st)]   # every spelling the notes call for
                out += vs
                if cand is ws: raw_vs = vs
                else: TYPO_OF.update({v: True for v in vs if v not in raw_vs})
    out = [re.sub(r"^THE\s+", "", re.sub(r"\s+\b(LLC|L L C|INC|CORP)\b.*$", "", n)).strip() for n in out]   # "... LLC THE"
    return [n for n in dict.fromkeys(out) if n and len(n.split()[0]) > 1]

# --- more searchable names: shortest distinctive start of a company name, and tax-list typos fixed ---
_FREQ = collections.Counter()
for _r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
    for _t in set(re.sub(r"[^A-Z0-9 ]", " ", _r["owner"].upper()).split()): _FREQ[_t] += 1
_STREET = set()
for _r in csv.DictReader(open("jc_street_names.csv", encoding="utf-8")):
    _STREET |= set(_r["canonical_street"].split())
GENERIC = set("""LLC L C INC CORP CO COMPANY LP LTD LLP PC THE OF AND ASSOC ASSO ASSOCIATES ASSOCIATION REALTY RLTY PROPERTY PROPERTIES
HOLDING HOLDINGS GROUP MANAGEMENT MGT MGMT DEVELOPMENT DEV OWNER OWNERS INVESTMENTS INVESTMENT INVESTORS CAPITAL EQUITIES EQUITY
PARTNERS PARTNERSHIP VENTURE VENTURES ENTERPRISE ENTERPRISES ENTERP TIC NOC URBAN RENEWAL UR U R LAND PHASE PROPCO OPCO TRUST FUND
APARTMENTS APTS APT HOMES HOME HOUSE HOUSING TOWER TOWERS PLAZA PARK GARDENS GARDEN CENTER SQUARE SQ HARBOR POINT VIEW TERRACE
NORTH SOUTH EAST WEST NEW OLD FIRST SECOND THIRD JERSEY CITY JC NJ HUDSON STREET ST AVENUE AVE AV BLVD ROAD RD PLACE PL DRIVE DR
REAL ESTATE RESIDENTIAL RESIDENCES RESIDENCE COMMERCIAL I II III IV V VI VII VIII IX X LOFTS LOFT ONE TWO THREE""".split())
_VOCAB = {w for w, n in _FREQ.items() if n >= 10 and w.isalpha() and len(w) >= 4} | {w for w in _STREET if w.isalpha() and len(w) >= 4} \
         | {w for w in GENERIC if len(w) >= 4} | {"PORTFOLIO", "QUALITY", "STREET", "REALTY", "GRAND"}
def _d1(a, b):
    """True when a and b differ by one letter added, dropped, changed or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1: return False
    # a = the tax-list word, b = the common word. Only two neighbours swapped (GARND, QUALTIY) or one letter dropped
    # (STEET, PRTFOLIO, RALTY) count: an extra letter is usually a real name (LANDO, MARYANNS), not a typo.
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]]
    return len(a) == len(b) - 1 and any(b[:i] + b[i + 1:] == a for i in range(len(b)))
def typo_fix(w):
    """A rare word one keystroke away from a common one (GARND -> GRAND, STEET -> STREET, PRTFOLIO -> PORTFOLIO)."""
    if not w.isalpha() or len(w) < 4 or w in _VOCAB or _FREQ[w] > 2: return w
    hits = [v for v in _VOCAB if _d1(w, v)]
    return max(hits, key=lambda v: _FREQ[v]) if hits else w
def distinctive(ws):
    """Is this start of a name specific enough for a prefix search?"""
    if not ws: return False
    if len(ws) == 1:
        w = ws[0]
        return w.isalpha() and len(w) >= 5 and w not in GENERIC and w not in _STREET and _FREQ[w] <= 5
    if ws[0][0].isdigit():                                                    # "450 GRAND", "546 JERSEY"; not "373 375"
        return any(w.isalpha() and w not in (GENERIC - _STREET) for w in ws[1:])
    if len(ws) == 2 and set(ws) <= {"JERSEY", "CITY", "JC", "NJ", "NEW", "THE", "OF", "NORTH", "SOUTH", "EAST", "WEST", "HUDSON", "FIRST"}:
        return False                                                          # "JERSEY CITY", "NEW JERSEY"
    if len(ws) == 2 and ws[0] in GENERIC and ws[1] in GENERIC and ws[0] not in _STREET: return False
    if len(ws) == 2 and ws[1] in ("ST", "STREET", "AVE", "AVENUE", "BLVD", "PL", "PLACE", "DR", "DRIVE", "RD", "ROAD"): return False
    return True
def stem(words):
    """Shortest distinctive start of a company name: LEFRAK NOC I LAND OWNERS -> LEFRAK; LIBERTY TOWERS TIC I -> LIBERTY TOWERS;
    TOWN COVE JC U R -> TOWN COVE. Words after the stem only narrow a prefix search, so they are dropped."""
    for k in range(1, len(words) + 1):
        if distinctive(words[:k]): return words[:k]
    return words
TYPO_OF = {}
rows, seen = [], set()
lots = collections.defaultdict(list)
# land assemblages (find_assemblages.py): the assembler's lots and the gaps between them, whoever owns them
ASM = {}
if __import__("os").path.exists("assemblages.csv"):
    for a in csv.DictReader(open("assemblages.csv", encoding="utf-8")):
        ASM[a["lot_id"]] = f"{a['assemblage']} {a['role']}" + ("" if a["role"] == "owned" else f" in {a['assembler'][:40]}'s run")
for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
    g = r["portfolio_id"]
    if g in LAND or g in VAC or g in TGT or r["lot_id"] in ASM: lots[(g, r["owner"])].append(r)
for (g, owner), ls in lots.items():
    if SKIP.search(owner) or covered(owner): continue
    company = bool(CO.search(owner.upper()))
    asm = sorted({ASM[l["lot_id"]] for l in ls if l["lot_id"] in ASM})
    pr = 1 if (company and (g in LAND or g in TGT)) or asm else 2 if company else 3
    for n in names(owner):
        if n in seen or covered(n): continue
        seen.add(n)
        w = n.split(); chk = []
        if len(w) == 1: chk.append("one word: check the result count")
        if n in TYPO_OF: chk.append("the tax list has a typo here; this is the corrected spelling (the tax-list spelling is listed too)")
        if not company and len(w) == 2 and len(w[1]) == 1: chk.append("surname and one initial: broad, check the result count")
        if not company and " & " in owner and n.split()[0] == owner.split()[0] and n not in owner:
            chk.append("second owner read as sharing the first owner's surname; the other reading is also listed, keep the one that fits")
        if len(w) <= 2 and w[0] in ("FIRST", "NEW", "JC", "JERSEY", "NORTH", "SOUTH", "EAST", "WEST", "THE"): chk.append("starts with a common word: broad")
        P_ = P.get(g, {})
        why_ = [x for x in ("landlord table group" if g in LAND else "", "holds 2+ vacant lots" if g in VAC else "", "large or high-incident group (Dec 12)" if g in TGT else "",
                             ("land assemblage " + ", ".join(asm))[:120] if asm else "") if x]
        rows.append(dict(priority=pr, purpose=" / ".join(why_) + ": never searched in the county index",
                         search_names=n, address="; ".join(sorted({l["address"] for l in ls}))[:120],
                         group=f"{g} {P_.get('portfolio_name', '')[:40]}", lots=len(ls), homes=int(sum(float(l["units"] or 0) for l in ls)),
                         what_to_pull="mortgages, liens, lis pendens, deeds, links to other companies", cleaned_from=owner,
                         tax_list_name=owner, check="; ".join(chk)))
rows.sort(key=lambda r: (r["priority"], -int(P.get(r["group"][:6], {}).get("units") or 0), r["group"], r["search_names"]))
F = ["priority", "purpose", "search_names", "address", "group", "lots", "homes", "what_to_pull", "cleaned_from", "tax_list_name", "check"]
# names added by hand (county_extra_names.csv: principals and groups picked by hand), first, unless already searched
if __import__("os").path.exists("county_extra_names.csv"):
    rows = [x for x in csv.DictReader(open("county_extra_names.csv", encoding="utf-8")) if not covered(x["search_names"])] + rows
# county_targets_16_gaps.csv (1,261 names) has been run and is no longer rewritten. Names not on it go to county_targets_17_new.csv.
done16 = {x["search_names"] for x in csv.DictReader(open("county_targets_16_gaps.csv", encoding="utf-8"))}
# list 17 was run Dec 3 (results in county_index_results_2026-12-03b.csv) and is frozen too: new names go to list 18
done16 |= {x["search_names"] for x in csv.DictReader(open("county_targets_17_new.csv", encoding="utf-8"))}
# list 18 was run Dec 3 (county_index_results_2026-12-03c.csv) and is frozen: new names go to list 19
done16 |= {x["search_names"] for x in csv.DictReader(open("county_targets_18_new.csv", encoding="utf-8"))}
# list 19 was run Dec 12 (county_index_results_2026-12-12.csv) and is frozen: new names go to list 20
done16 |= {x["search_names"] for x in csv.DictReader(open("county_targets_19_new.csv", encoding="utf-8"))}
# list 20 was run Dec 12 (county_index_results_2026-12-12b.csv) and is frozen: new names go to list 21
done16 |= {x["search_names"] for x in csv.DictReader(open("county_targets_20_new.csv", encoding="utf-8"))}
# list 21 was run Dec 12 (county_index_results_2026-12-12c.csv) and is frozen: new names go to list 22
done16 |= {x["search_names"] for x in csv.DictReader(open("county_targets_21_new.csv", encoding="utf-8"))}
_FX = {"410SUMMITAVE": "410 SUMMIT", "GENESIS": "GENESIS JC"}
rows = [x for x in rows if _FX.get(x["search_names"], x["search_names"]) not in done16]
hand = [x["search_names"] for x in rows if "user request" in x["purpose"]]       # a hand-added name covers names it starts
rows = [x for x in rows if "user request" in x["purpose"] or not any(x["search_names"] == h or x["search_names"].startswith(h + " ") or
        x["search_names"].startswith(h) and h.split()[-1] != x["search_names"].split()[len(h.split()) - 1] for h in hand)]
# hand fixes (Dec 12): a run-together tax-list name, a duplicate of a hand-added name, a one-word name too broad to search
FIX = {"410SUMMITAVE": "410 SUMMIT", "GENESIS": "GENESIS JC"}
rows = [x for x in rows if x["search_names"] != "HS 8"]
for x in rows: x["search_names"] = FIX.get(x["search_names"], x["search_names"])
w = csv.DictWriter(open("county_targets_22_new.csv", "w", newline="", encoding="utf-8"), fieldnames=F); w.writeheader(); w.writerows(rows)
print(len(rows), collections.Counter(r["priority"] for r in rows), "flagged", sum(bool(r["check"]) for r in rows),
      "groups", len({r["group"][:6] for r in rows}))
