"""Summarise county index results (pull_county_index.py) by landlord group: distress, lenders, purchases, links."""
import csv, collections, re, sys
import county_match as cm

SRC = sys.argv[1] if len(sys.argv) > 1 else "county_index_results.csv"
R = [r for r in csv.DictReader(open(SRC, encoding="utf-8")) if cm.same(r["name"], r["search_name"])]
TSC = re.compile(r"TRYSTONE|TL SIX|ATCF|PRO CAP|FCR TL|TOWER CAP|US BANK CUST|U S BANK CUST|MTAG|CCTS|TAX|LIEN|FIRSTRUST|"
                 r"JM PROPERTY HOLDINGS|HONEY BADGER|CRESTAR|EBURY|BV00|PALM|IRON BRIDGE|CHRISTIANA|MAGNOLIA|STONEFIELD", re.I)
LEND = re.compile(r"BANK|MORTGAGE|LENDING|LENDER|FUNDING|FINANCIAL|CREDIT|LOAN|CAPITAL|SAVINGS|FEDERAL|LIFE|INSURANCE|FINANCE|"
                  r"ACCOLEND|MERS|SERVIC", re.I)
NOISE = re.compile(r"JERSEY CITY|CITY OF|COUNTY|STATE OF|TITLE|ABSTRACT|SHERIFF|HUDSON COUNTY|INTERNAL REVENUE|UNITED STATES|"
                   r"PSE&G|PUBLIC SERVICE|VERIZON|COMCAST|N J |NEW JERSEY|REDEVELOPMENT AGENCY|HOUSING AUTHORITY", re.I)
by = collections.defaultdict(list)
for r in R:
    by[r["group"] or r["search_name"]].append(r)

out = []
cross_groups = collections.defaultdict(set)
for g, rs in by.items():
    lp = [r for r in rs if r["doc_type"] == "LIS PENDENS"]
    tsc = [r for r in rs if r["doc_type"] == "MORTGAGES" and TSC.search(r["cross_party"])]
    red = [r for r in rs if r["doc_type"] == "SATISFACTION" and re.search(r"JERSEY CITY", r["cross_party"])]
    mort = [r for r in rs if r["doc_type"] == "MORTGAGES" and not TSC.search(r["cross_party"]) and r["party"] == "From"]
    deeds_in = sorted([r for r in rs if r["doc_type"].startswith("DEED") and r["party"] == "To"], key=lambda r: r["record_date"])
    master = [r for r in rs if "MASTER" in r["doc_type"]]
    for r in rs:
        cp = r["cross_party"]
        if cp and not NOISE.search(cp) and not LEND.search(cp) and not TSC.search(cp) and not cm.same(cp, r["search_name"]):
            cross_groups[cm.key(cp)].add(g)
    lend = collections.Counter(r["cross_party"] for r in mort)
    out.append({
        "group": g, "purpose": rs[0]["purpose"], "names_searched": "; ".join(sorted({r["search_name"] for r in rs})),
        "index_rows": len(rs),
        "lis_pendens": len(lp), "lis_pendens_detail": "; ".join(f'{r["record_date"]} {r["cross_party"]} {r["legal"][:60]}' for r in lp[-6:]),
        "tax_lien_certificates": len(tsc), "tax_lien_last": max((r["record_date"] for r in tsc), default=""),
        "tax_lien_holders": "; ".join(sorted({r["cross_party"] for r in tsc}))[:200],
        "city_redemptions": len(red),
        "mortgages": len(mort), "top_lenders": "; ".join(f"{k} ({v})" for k, v in lend.most_common(4)),
        "last_mortgage": max((f'{r["record_date"]} {r["cross_party"]}' for r in mort), default=""),
        "last_purchase": (f'{deeds_in[-1]["record_date"]} from {deeds_in[-1]["cross_party"]}: {deeds_in[-1]["legal"][:70]}' if deeds_in else ""),
        "master_deeds": "; ".join(f'{r["record_date"]} {r["doc_type"]}' for r in master[:3]),
    })
for o in out:
    o["shared_counterparties"] = ""
for k, gs in cross_groups.items():
    if len(gs) > 1:
        for o in out:
            if o["group"] in gs:
                o["shared_counterparties"] += f"{k} (also: {', '.join(sorted(x for x in gs if x != o['group']))[:80]}); "
cols = list(out[0])
out.sort(key=lambda o: (-o["lis_pendens"], -o["tax_lien_certificates"]))
w = csv.DictWriter(open("county_index_summary.csv", "w", newline="", encoding="utf-8"), fieldnames=cols)
w.writeheader(); w.writerows(out)
print(len(R), "matched rows;", len(out), "groups -> county_index_summary.csv")
