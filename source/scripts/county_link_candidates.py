"""County-record link candidates between landlord groups.
Reads every row of the county index results. Each recorded instrument is rebuilt from all the rows that carry it: a
searched name with its side (From / To) and the first party on the other side (cross_party, so on the opposite side).
Names are matched to landlord groups through the tax-list owner names (same matching as county_cross_links.py);
lenders, title companies, tax-lien buyers and public bodies are skipped.
Two groups on one instrument (a side counts only when the index lists the name on that side alone):
  co-party      both on the SAME side of a mortgage, deed, UCC, assignment or agreement: co-borrowers on one mortgage,
                co-grantors or co-grantees on one deed. Strongest: one document signed for both companies.
                (Notices of settlement and lis pendens are left out: they list buyer and seller, or plaintiff and owner,
                together. A name that matches two groups is a matching question, not a link, and is left out.)
  private loan  opposite sides of a mortgage (one group lends to the other)
  sale          opposite sides of a deed
Strength: strong = any co-party instrument, or deeds between them on 2+ different days; possible = private loans, or 1 deed plus another
document; weak = one deed only (ordinary sale) - left out.
Pairs already in one group are skipped. 'seen_before' marks pairs already in the Nov 26 county_cross_links.csv review.
Usage: python3 county_link_candidates.py <county_index_results.csv>  -> county_link_candidates_<date>.csv"""
import csv, collections, re, sys, datetime
import county_match as cm, pull_county_index as p
csv.field_size_limit(10 ** 9)
SRC = sys.argv[1]
R = list(csv.DictReader(open(SRC, encoding="utf-8")))
L = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
P = {x["portfolio_id"]: x for x in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
lots, homes, addrs = collections.Counter(), collections.Counter(), collections.defaultdict(list)
owners = collections.defaultdict(set)
for r in L:
    g = r["portfolio_id"]
    if not g: continue
    lots[g] += 1; homes[g] += int(float(r["units"] or 0)); addrs[g].append(r["address"]); owners[g].add(r["owner"])
gname = lambda g: (P[g]["portfolio_name"] if g in P else next(iter(owners[g]), ""))[:40]
o2p = collections.defaultdict(collections.Counter)
for r in L:
    if r["portfolio_id"]:
        for c in p.clean_names(r["owner"]): o2p[c][r["portfolio_id"]] += 1
def gof(n):
    for c in p.clean_names(n):
        if c in o2p and len(c) >= 6 and len(o2p[c]) == 1: return next(iter(o2p[c]))
    return ""
def sgrp(r):
    g = (r["group"] or "")[:6]
    if g.startswith("P0") and g in P and cm.same(r["name"], r["search_name"]): return g
    return gof(r["name"]) if cm.same(r["name"], r["search_name"]) else ""
LEND = re.compile(r"BANK|MORTGAGE|LENDING|FUNDING|FINANCIAL|CREDIT|LOAN|SAVINGS|FEDERAL|INSURANCE|MERS|SERVIC|TITLE|CITY OF|"
                  r"JERSEY CITY CITY|COUNTY|STATE OF|TAX|LIEN|CUST|HOUSING AUTH|REDEVELOPMENT|TRUST CO|CAPITAL ONE|"
                  r"UNITED STATES|SECRETARY|DEPARTMENT|INTERNAL REVENUE|PSE|UTILIT|ASSOCIATION|CONDOMINIUM", re.I)
OPP = {"From": "To", "To": "From"}
inst = collections.defaultdict(lambda: dict(ents=collections.defaultdict(set), doc="", date="", names={}))
for r in R:
    k = r["instrument"] or r["transaction_item_id"]
    I = inst[k]; I["doc"], I["date"] = r["doc_type"], r["record_date"]
    if not LEND.search(r["name"] or ""):
        g = sgrp(r)
        if g: I["ents"][g].add(r["party"]); I["names"].setdefault(g, r["name"])
    cp = r["cross_party"] or ""
    if cp and not LEND.search(cp) and cp != r["name"]:
        g = gof(cp)
        if g: I["ents"][g].add(OPP.get(r["party"], "?")); I["names"].setdefault(g, cp)
pairs = collections.defaultdict(lambda: collections.defaultdict(list))
for k, I in inst.items():
    gs = sorted(I["ents"])
    if len(gs) < 2: continue
    for i in range(len(gs)):
        for j in range(i + 1, len(gs)):
            a, b = gs[i], gs[j]
            doc = I["doc"]
            na, nb = I["names"][a], I["names"][b]
            if set(p.clean_names(na)) & set(p.clean_names(nb)) or cm.same(na, nb):
                continue                                   # one name matched to two groups: a matching question, not a link
            if doc.startswith(("NOTICE OF SETTLEMENT", "LIS PENDENS")):
                continue                                   # these list buyer and seller (or plaintiff and owner) together
            sa, sb = I["ents"][a] - {"?"}, I["ents"][b] - {"?"}
            # the index often lists a party on both sides of one instrument; a side counts only when it is the only one
            same = (len(sa) == 1 and sa == sb) and doc.startswith(("MORTGAGE", "UCC", "ASSIGNMENT", "AGREEMENT", "DEED"))
            if not same and (len(sa) != 1 or len(sb) != 1) and not doc.startswith(("DEED", "MORTGAGE")):
                continue                                   # sides unknown and not a deed or loan: no reading
            kind = ("co-party" if same else "private loan" if doc.startswith("MORTGAGE") else
                    "sale" if doc.startswith("DEED") else "other")
            pairs[(a, b)][kind].append(f"{I['date']} {doc} {I['names'][a]} / {I['names'][b]} ({k})")
seen = set()
try:
    for r in csv.DictReader(open("county_records/county_cross_links.csv", encoding="utf-8")):
        seen.add(tuple(sorted((r["group_a"], r["group_b"]))))
except FileNotFoundError:
    pass
decided = set()
for f in ("linking_approved.csv", "linking_review.csv"):
    try:
        for r in csv.DictReader(open(f, encoding="utf-8")):
            ids = (r.get("portfolio_ids") or "").split()
            for x in ids:
                for y in ids:
                    if x < y: decided.add((x, y))
    except FileNotFoundError:
        pass
out = []
for (a, b), ev in pairs.items():
    co, loan, oth = (len(set(ev[x])) for x in ("co-party", "private loan", "other"))
    sale = len({e[:10] for e in ev["sale"]})                # deeds on different days (one sale is often several deeds)
    if co: strength = "strong"
    elif sale >= 2: strength = "strong"
    elif loan or (sale and oth): strength = "possible"
    else: continue
    evid = ev["co-party"][:4] + ev["sale"][:3] + ev["private loan"][:3] + ev["other"][:2]
    out.append(dict(strength=strength, co_party_docs=co, deeds_between=sale, private_loans=loan, other_docs=oth,
                    group_a=a, name_a=gname(a), lots_a=lots[a], homes_a=homes[a],
                    group_b=b, name_b=gname(b), lots_b=lots[b], homes_b=homes[b],
                    seen_before="yes" if (a, b) in seen else "", already_reviewed="yes" if (a, b) in decided else "",
                    addresses_a="; ".join(addrs[a][:3]), addresses_b="; ".join(addrs[b][:3]), evidence=" | ".join(evid)))
out.sort(key=lambda r: (r["strength"] != "strong", -r["co_party_docs"], -r["deeds_between"], -(r["homes_a"] + r["homes_b"])))
fn = f"county_link_candidates_{datetime.date.today().isoformat()}.csv"
w = csv.DictWriter(open(fn, "w", newline="", encoding="utf-8"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
c = collections.Counter((r["strength"], r["seen_before"] == "yes") for r in out)
print(fn, len(out), dict(c))
