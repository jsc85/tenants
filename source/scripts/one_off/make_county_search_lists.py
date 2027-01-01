"""County search lists, one search name per row (user, Dec 1).
county_targets_13_cleaned.csv: the Dec 1 list (county_targets_13.csv) as the shortest safe search forms plus spelled-out
  variants (pull_county_index.search_names -> search_core / search_variants).
county_targets_14.csv: every problem case from all earlier runs (county_index_results_2026-12-01.csv holds them all):
  a search whose text had trailing words (LLC, OWNER, II, AVE, RLTY, a year...), abbreviations, care-of parts, typos or
  punctuation, so the county's prefix search could miss the clerk's spelling; co-owners searched by first name only;
  co-owners never searched under their own full name. already_searched: an earlier search equals the name or is a
  prefix of it (so it already covered it)."""
import csv, re, collections, glob, shutil
import pull_county_index as p, county_match as cm
L = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
P = {x["portfolio_id"]: x for x in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
raw, lots = collections.defaultdict(list), collections.defaultdict(list)
for x in L:
    if x["portfolio_id"]:
        lots[x["portfolio_id"]].append(x)
        c = x["owner_raw"] or x["owner"]
        if c and c not in raw[x["portfolio_id"]]: raw[x["portfolio_id"]].append(c)
RES = list(csv.DictReader(open("county_index_results_2026-12-01.csv", encoding="utf-8")))
old = {}                                                   # earlier search text -> group tag
for r in RES: old.setdefault(r["search_name"], r["group"])
def nk(s): return " ".join(re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split())   # literal text as the county sees it
olds = {nk(s) for s in old}
def covered(n):
    k = nk(n); return k in olds or any(k.startswith(o + " ") for o in olds if len(o.split()) >= 2 or re.search(r"\d", o))
def addr(g): return "; ".join(x["address"] for x in sorted(lots[g], key=lambda x: -int(float(x["units"] or 0)))[:3])
def gname(g): return f"{g} {P[g]['portfolio_name']}" if g in P else (g or "")
F = ["priority", "group", "search_name", "cleaned_from", "tax_list_name", "problem", "check", "already_searched", "homes", "main_addresses"]

def rows_for(names_with_src, base):
    out, seen = [], set()
    for n, src in names_with_src:
        for v in p.search_variants(n):
            if v in seen: continue
            seen.add(v)
            out.append({**base, "search_name": v, "cleaned_from": n, "tax_list_name": src, "already_searched": "yes" if covered(v) else "no"})
    return out

# ---- list 13 cleaned
o13 = []
for t in csv.DictReader(open("county_targets_13.csv", encoding="utf-8")):
    gid = (re.match(r"(P\d{5})", t["group"]) or [None, None])[1]
    srcs = raw[gid] if gid else t["search_names"].split(" | ")
    pairs, seen = [], set()
    for r0 in srcs:
        for n in p.search_names([r0]):
            if n not in seen: seen.add(n); pairs.append((n, r0))
    o13 += rows_for(pairs, dict(priority=t["priority"], group=t["group"] or "Harborside / Exchange Place buyers", problem="", check="",
                                homes=t["homes"], main_addresses=addr(gid) if gid else t["address"]))

# ---- list 14: problem cases from every earlier run
o14, seen = [], set()
def add(v, base):
    if v in seen or covered(v): return
    seen.add(v); o14.append({**base, "search_name": v, "already_searched": "no"})
for s, g in sorted(old.items()):
    gid = (re.match(r"(P\d{5})", g or "") or [None, None])[1]
    cleaned = p.search_names([s])
    if not cleaned and len(s.split()) == 1 and not re.search(r"\d", s) and not cm.usable(s):
        prob = "first name searched alone (split off a co-owner's name): pulled in strangers"
        continue                                            # its proper full names come from the tax list below
    for n in cleaned:
        for v in p.search_variants(n):
            if nk(v) == nk(s): continue
            why = []
            if re.search(r"C\s*/\s*O|%|ATTN", s, re.I): why.append("care-of text was part of the search")
            if re.search(r"[.,'()#/]", s): why.append("punctuation in the search text")
            if re.search(r"AVEENUE|ASSOCITATES|AVNUE|AVENEU|RLYY", s, re.I): why.append("tax-list typo")
            if nk(s).startswith(nk(v) + " "): why.append("trailing words narrowed the search (" + nk(s)[len(nk(v)):].strip() + ")")
            elif v != n: why.append("other spelling of an abbreviation or ordinal (AVE/AVENUE, 2ND/SECOND, SQ/SQUARE...)")
            elif not why: why.append("cleaned form differs from what was searched")
            add(v, dict(priority=1, group=gname(gid) if gid else (g or ""), cleaned_from=s, tax_list_name="", problem="; ".join(why), check="",
                        homes=P.get(gid, {}).get("units", ""), main_addresses=addr(gid) if gid else ""))
# co-owners never searched under their own full name (all groups ever targeted)
gids = {(re.match(r"(P\d{5})", g or "") or [None, None])[1] for g in old.values()} - {None}
for f in glob.glob("county_targets_*.csv"):
    if "13_cleaned" in f or f.endswith("_14.csv"): continue
    for t in csv.DictReader(open(f, encoding="utf-8")):
        g = (re.match(r"(P\d{5})", t["group"] or "") or [None, None])[1]
        if g: gids.add(g)
BAD = re.compile(r"&|\b(CO|SONS|PROP|RLTY|REALTY|CHOICE|REFIN|MKTG|WASH|HOLDINGS?|INC|LLC|ESTATE|EST)\b|^\d+ [A-Z]+ [A-Z]$")
for g in sorted(gids):
    for r0 in raw[g]:
        R = r0.upper()
        if not ("&" in R and not p._COMPANY.search(R)): continue
        for n in p.search_names([r0]):
            w = n.split()
            if not w or BAD.search(n) or len(w[0]) == 1 or len(w) < 2: continue
            add(n, dict(priority=2, group=gname(g), cleaned_from="", tax_list_name=r0, problem="co-owner never searched under their own full name",
                        check="", homes=P.get(g, {}).get("units", ""), main_addresses=addr(g)))
o14 = [r for r in o14 if not (len(r["search_name"].split()) == 2 and len(r["search_name"].split()[1]) == 1 and
       any(o["search_name"].split()[0] == r["search_name"].split()[0] and len(o["search_name"].split()) > 1 and
           o["search_name"].split()[1].startswith(r["search_name"].split()[1]) and o is not r for o in o14))]
for r in o13 + o14:
    w = r["search_name"].split()
    if len(w) == 2 and len(w[1]) == 1 and not re.search(r"\d", w[0]) and r["tax_list_name"]:
        first = re.split(r"[\s,]+", r["tax_list_name"].upper().strip())[0]
        r["check"] = (f"tax list gives only an initial; '{w[0]}' may instead be a first name (try '{first} {w[0]}' too)" if first != w[0]
                      else "tax list gives only an initial")
    if len(w) == 1: r["check"] = (r["check"] + "; " if r["check"] else "") + "one-word search: rare name, but check the result count"
o14.sort(key=lambda r: (r["priority"], r["group"], r["search_name"]))
for fn, rows in (("county_targets_13_cleaned.csv", o13), ("county_targets_14.csv", o14)):
    w = csv.DictWriter(open(fn, "w", newline="", encoding="utf-8"), fieldnames=F); w.writeheader(); w.writerows(rows)
    shutil.copy(fn, "/mnt/user-data/outputs/" + fn)
print("13:", len(o13), collections.Counter(r["already_searched"] for r in o13), "| 14:", len(o14), collections.Counter(r["priority"] for r in o14))
