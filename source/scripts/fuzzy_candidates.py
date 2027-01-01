"""
Find owner names and mailing addresses that are probably the same but spelled slightly differently, and list them
for review. Nothing merges until a pair is marked "yes" in the decision column of fuzzy_review.csv;
build_portfolios.py then links them on every rebuild. Re-running this keeps earlier decisions.

Usage:   python fuzzy_candidates.py            (reads jc_lot_portfolios.csv, jc_portfolios.csv, jc_mailing_address_flags.csv)
Output:  fuzzy_review.csv   one row per candidate pair, with band, score, both spellings, what a merge would join

Owner names (companies and trusts; individuals are left out: "SMITH JOHN" / "SMITH JOAN" are usually relatives):
  1. Clean: drop LLC / Inc / punctuation / "The", spell out abbreviations (AVE -> AVENUE, CONST -> CONSTRUCTION).
  2. Numbers, roman numerals and single letters must match exactly ("150 BELMONT" never meets "154 BELMONT";
     "JAD INVESTMENTS II" never meets "... IV").
  3. Score with Jaro-Winkler (typos) and a word-order-free edit ratio; both must be high.
  4. The pair must share a distinctive word (not just "Realty Investments").
Mailing addresses: house number, ZIP and suite must match exactly; only the street name is compared fuzzily.

Bands:  auto    - same after cleaning, or a 1-2 letter typo on a distinctive name with mailing addresses in one ZIP;
                  or a 1-2 letter street typo at the same number, ZIP and suite
        review  - similar enough to look at
"""
import collections, csv, os, re

LOTS, PORTS, FLAGS, OUT = "jc_lot_portfolios.csv", "jc_portfolios.csv", "jc_mailing_address_flags.csv", "fuzzy_review.csv"

DROP = {"LLC", "L", "C", "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LP", "LLP", "LTD", "PC",
        "PLLC", "THE", "OF", "AND", "N", "A/K/A"}
EXPAND = {"AVE": "AVENUE", "AV": "AVENUE", "ST": "STREET", "BLVD": "BOULEVARD", "DEV": "DEVELOPMENT",
          "DEVEL": "DEVELOPMENT", "CONST": "CONSTRUCTION", "CONSTR": "CONSTRUCTION", "PROP": "PROPERTIES",
          "PROPS": "PROPERTIES", "INV": "INVESTMENTS", "INVEST": "INVESTMENTS", "MGT": "MANAGEMENT",
          "MGMT": "MANAGEMENT", "ASSN": "ASSOCIATION", "ASSOC": "ASSOCIATES", "HLDGS": "HOLDINGS",
          "INTL": "INTERNATIONAL", "MT": "MOUNT", "BROS": "BROTHERS", "TONNELLE": "TONNELE", "JERSEYCITY": "JERSEY CITY"}
GENERIC = set("""REALTY PROPERTIES PROPERTY INVESTMENTS INVESTMENT INVESTORS HOLDINGS HOLDING DEVELOPMENT DEVELOPERS
GROUP ASSOCIATES ASSOCIATION MANAGEMENT ENTERPRISES ENTERPRISE CAPITAL EQUITIES EQUITY VENTURES VENTURE PARTNERS
PARTNERSHIP REAL ESTATE JC JERSEY CITY NJ NEW YORK NY AVENUE STREET BOULEVARD URBAN RENEWAL UR TRUST LIVING
REVOCABLE FAMILY HOMES HOME HOUSING APARTMENTS APARTMENT ASSETS ASSET FUND FUNDS NORTH SOUTH EAST WEST
SERVICES SERVICE INTERNATIONAL CONSTRUCTION BUILDERS BUILDING OWNER OWNERS LAND RESIDENTIAL MANAGER CONDO
SOLUTIONS SOLUTION GLOBAL USA AMERICA AMERICAN NATIONAL HUDSON COUNTY PLACE PLAZA TOWERS TOWER GARDENS PARK
DRIVE ROAD SQUARE PL DR RD RENTAL RENTALS PROJECT UNIT ONE TWO""".split())
ROMAN = re.compile(r"^(?=[IVX]+$)M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")


def tokens(name):
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"(\w)'S\b", r"\1S", s)
    s = re.sub(r"\b([A-Z]+) S\b", r"\1S", s)                  # "ST PAUL S" -> "ST PAULS"
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    out = []
    for t in s.split():
        t = EXPAND.get(t, t)
        out.extend(t.split())
    return [t for t in out if t not in DROP]


def fixed_part(toks):
    """Numbers, roman numerals, single letters: these must be identical in both names."""
    return sorted(t for t in toks if re.search(r"\d", t) or ROMAN.match(t) or len(t) == 1)


def lev(a, b):
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def ratio(a, b):
    return 1 - lev(a, b) / max(len(a), len(b), 1)


def jaro_winkler(a, b):
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    d = max(la, lb) // 2 - 1
    ma, mb = [False] * la, [False] * lb
    m = 0
    for i, ca in enumerate(a):
        for j in range(max(0, i - d), min(lb, i + d + 1)):
            if not mb[j] and b[j] == ca:
                ma[i] = mb[j] = True
                m += 1
                break
    if not m:
        return 0.0
    t, k = 0, 0
    for i in range(la):
        if ma[i]:
            while not mb[k]:
                k += 1
            t += a[i] != b[k]
            k += 1
    jaro = (m / la + m / lb + (m - t / 2) / m) / 3
    p = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        p += 1
    return jaro + p * 0.1 * (1 - jaro)


def distinctive(toks):
    return {t for t in toks if t not in GENERIC and not re.search(r"\d", t) and len(t) >= 3 and not ROMAN.match(t)}


def shares_distinctive(ta, tb):
    da, db = distinctive(ta), distinctive(tb)
    return any(x == y or (len(x) >= 5 and jaro_winkler(x, y) >= 0.92) for x in da for y in db)


# ------------------------------------------------------------------ load
lots = list(csv.DictReader(open(LOTS, encoding="utf-8")))
ports = {r["portfolio_id"]: r for r in csv.DictReader(open(PORTS, encoding="utf-8"))}
flags = {r["mailing_key"]: r for r in csv.DictReader(open(FLAGS, encoding="utf-8"))} if os.path.exists(FLAGS) else {}


def units(L):
    try:
        return int(float(L["units"] or 0))
    except ValueError:
        return 0


def group_of(L):
    return L["portfolio_id"] or "lot " + L["lot_id"]


def summary(Ls):
    groups = sorted({group_of(L) for L in Ls})
    return groups, len(Ls), sum(units(L) for L in Ls)


owners = collections.defaultdict(list)
for L in lots:
    if L["owner_type"] == "company" and L["owner"]:
        owners[L["owner"]].append(L)

rows = []
# ------------------------------------------------------------------ owner names
info = {}
for name, Ls in owners.items():
    t = tokens(name)
    info[name] = dict(toks=t, clean=" ".join(t), sort=" ".join(sorted(t)), fixed=fixed_part(t),
                      zips={(L["mailing_key"].split("|") + [""])[1] for L in Ls if L["mailing_key"]})
block = collections.defaultdict(set)
for name, d in info.items():
    for t in distinctive(d["toks"]):
        block[t[:4]].add(name)
pairs = set()
for k, names in block.items():
    if len(names) > 400:                                   # very common word: no signal, too many pairs
        continue
    names = sorted(names)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            pairs.add((a, b))
for a, b in sorted(pairs):
    A, B = info[a], info[b]
    ga = {group_of(L) for L in owners[a]}; gb = {group_of(L) for L in owners[b]}
    if ga & gb and all(g.startswith("P") for g in ga | gb):
        continue                                           # already in one portfolio
    if A["fixed"] != B["fixed"] or not A["clean"] or not B["clean"]:
        continue
    same_clean = A["clean"] == B["clean"] or A["sort"] == B["sort"]
    jw, tr = jaro_winkler(A["clean"], B["clean"]), ratio(A["sort"], B["sort"])
    if not same_clean and (jw < 0.93 or tr < 0.88):
        continue
    if not same_clean and not shares_distinctive(A["toks"], B["toks"]):
        continue
    edits = lev(A["clean"], B["clean"])
    same_zip = bool(A["zips"] & B["zips"])
    long_enough = len(A["clean"]) >= 8
    if same_clean and len(distinctive(A["toks"])) == 1 and len(A["clean"]) < 10:
        band, why = "review", "same name after cleanup, but a short one-word name (e.g. BRAMHALL LLC / BRAMHALL LP)"
    elif same_clean:
        band, why = "auto", "same name after cleanup"
    elif long_enough and same_zip and edits <= (2 if len(A["clean"]) >= 15 else 1):
        band, why = "auto", f"{edits}-letter difference, mailing addresses in the same ZIP"
    else:
        band, why = "review", f"{edits}-letter difference" + ("; same mailing ZIP" if same_zip else "; different mailing ZIPs")
    Ls = owners[a] + owners[b]
    groups, n, u = summary(Ls)
    rows.append(dict(kind="owner name", band=band, score=round(min(jw, tr) if not same_clean else 1.0, 3),
                     value_a=a, value_b=b, why=why,
                     groups_a="; ".join(sorted(ga)), groups_b="; ".join(sorted(gb)),
                     mailing_a="; ".join(sorted({L["mailing_raw"] for L in owners[a]}))[:150],
                     mailing_b="; ".join(sorted({L["mailing_raw"] for L in owners[b]}))[:150],
                     lots_joined=sum(int(ports[g]["lots"]) if g in ports else 1 for g in set(groups)),
                     units_joined=sum(int(float(ports[g]["units"] or 0)) if g in ports else
                                      sum(units(L) for L in Ls if group_of(L) == g) for g in set(groups))))

# ------------------------------------------------------------------ mailing addresses
by_key = collections.defaultdict(list)
for L in lots:
    if L["mailing_key"] and not L["mailing_key"].startswith("PO BOX") and L["owner_type"] in ("company", "individual"):
        by_key[L["mailing_key"]].append(L)
parsed = {}
for k in by_key:
    parts = k.split("|")
    m = re.match(r"^(\S+)\s+(.+)$", parts[0])
    if not m or len(parts) < 2 or not re.match(r"^\d", m.group(1)):
        continue
    parsed[k] = (m.group(1), parts[1], parts[2] if len(parts) > 2 else "", m.group(2))
JC_STREETS = {r["canonical_street"] for r in csv.DictReader(open("jc_street_names.csv", encoding="utf-8"))} \
    if os.path.exists("jc_street_names.csv") else set()
SUFFIX = {"AVE", "ST", "BLVD", "PL", "DR", "RD", "TER", "CT", "LN", "PKWY", "WAY", "PLZ", "SQ", "HWY", "CIR", "CTR",
          "EXT", "ALY", "ROW", "AVENUE", "STREET", "PLACE", "DRIVE", "ROAD", "TERRACE", "COURT", "LANE", "PARKWAY"}


def canon(street):
    return street


def core(street):
    """Street name without its ending: STEGMAN CT and STEGMAN TER share the core STEGMAN."""
    return " ".join(t for t in street.split() if t not in SUFFIX)


different = []                                             # pairs that are two different streets: not listed
blk = collections.defaultdict(list)
for k, (num, z, suite, street) in parsed.items():
    blk[(num, z, suite)].append(k)
for (num, z, suite), ks in blk.items():
    ks = sorted(ks)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            sa, sb = parsed[a][3], parsed[b][3]
            ta, tb = tokens(sa), tokens(sb)
            if fixed_part(ta) != fixed_part(tb):           # 4TH vs 8TH, 1/2, N vs S: different places
                continue
            if {sa.split()[0], sb.split()[0]} == {"DUNCAN", "NUNDA"}:   # two real Jersey City streets
                continue
            core_a, core_b = core(" ".join(ta)), core(" ".join(tb))
            if core_a != core_b and jaro_winkler(" ".join(ta), " ".join(tb)) >= 0.9:                           # suffix-only differences stay in review
                if z.startswith("073") and canon(sa) in JC_STREETS and canon(sb) in JC_STREETS:
                    different.append((a, b, "both are real Jersey City streets")); continue
                if jaro_winkler(core_a, core_b) < 0.88:
                    different.append((a, b, "street names too different")); continue
            ca, cb = " ".join(ta), " ".join(tb)
            jw = jaro_winkler(ca, cb)
            if ca != cb and jw < 0.9:
                continue
            edits = lev(ca, cb)
            if edits > 3 and ca != cb:
                continue
            ga = {group_of(L) for L in by_key[a]}; gb = {group_of(L) for L in by_key[b]}
            if ga == gb and len(ga) == 1:
                continue
            bad = [flags[k]["reason_not_used"] for k in (a, b) if k in flags and flags[k]["used_as_link"] == "no"]
            Ls = by_key[a] + by_key[b]
            names = {L["owner"] for L in Ls}
            if bad:
                band, why = "review", "street spelled differently, but this address is not used for linking: " + bad[0]
            elif edits <= 2 and len(names) <= 10:
                band, why = "auto", f"{edits}-letter street difference at the same number, ZIP and suite"
            else:
                band, why = "review", f"{edits}-letter street difference; {len(names)} owner names would join"
            groups, n, u = summary(Ls)
            rows.append(dict(kind="mailing address", band=band, score=round(jw, 3),
                             value_a=by_key[a][0]["mailing_raw"], value_b=by_key[b][0]["mailing_raw"], why=why,
                             groups_a="; ".join(sorted(ga)), groups_b="; ".join(sorted(gb)),
                             mailing_a=a, mailing_b=b,
                             lots_joined=sum(int(ports[g]["lots"]) if g in ports else 1 for g in set(groups)),
                             units_joined=sum(int(float(ports[g]["units"] or 0)) if g in ports else
                                              sum(units(L) for L in Ls if group_of(L) == g) for g in set(groups))))

# ------------------------------------------------------------------ keep earlier decisions, write
old = {}
if os.path.exists(OUT):
    for r in csv.DictReader(open(OUT, encoding="utf-8")):
        old[(r["kind"], r["key_a"], r["key_b"])] = (r.get("decision", ""), r.get("reviewer_note", ""))
done = set()
for f in ("fuzzy_approved.csv", "fuzzy_rejected.csv"):        # already decided: not listed for review again
    if os.path.exists(f):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            done.add((r["kind"], r["key_a"], r["key_b"]))
for r in rows:
    r["key_a"] = r["value_a"] if r["kind"] == "owner name" else r["mailing_a"]
    r["key_b"] = r["value_b"] if r["kind"] == "owner name" else r["mailing_b"]
    r["decision"], r["reviewer_note"] = old.get((r["kind"], r["key_a"], r["key_b"]), ("", ""))
rows = [r for r in rows if (r["kind"], r["key_a"], r["key_b"]) not in done]
rows.sort(key=lambda r: (r["band"] != "auto", r["kind"], -r["units_joined"]))
cols = ["decision", "reviewer_note", "band", "kind", "score", "value_a", "value_b", "why", "groups_a", "groups_b",
        "lots_joined", "units_joined", "mailing_a", "mailing_b", "key_a", "key_b"]
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(f"left out as different streets: {len(different)} pairs (e.g. Emerson Ave vs Jefferson Ave, Grace St vs Graham St)")
c = collections.Counter((r["kind"], r["band"]) for r in rows)
print(f"{OUT}: {len(rows)} pairs", dict(c))
