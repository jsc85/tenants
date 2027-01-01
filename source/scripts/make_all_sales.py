"""Every Jersey City deed of $100,000+ recorded since the state sales file ends, with price and category, and sales volume by
category since mid-2019 . Categories use the same rules for both sources: tax class at the time (state file) or on the
2026 tax list (county deeds), homes on the lot, and whether the deed is for one condo unit."""
import csv, collections, re, json, statistics as st
import make_price_comparison as m
L = m.L; C = {r["block_lot"]: r for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}
EX = json.load(open("deed_exact_prices.json"))      # read from the deeds themselves
PART = {"10010/811": "17.75 percent share only; the seller keeps 82.25 percent", "10012/129": "land only, under a ground lease", "10012/344": "land only, under a ground lease", "9997/690": "Tower 2 apartments only, not the whole lot", "9997/698": "Tower 2 retail unit only", "10018/939": "covers lots 6, 7 and 8.01"}
FIX = {r["instrument"]: r for r in csv.DictReader(open("sales_corrections.csv", encoding="utf-8"))}   # checked against the tax list (other chat, Dec 22)
LANDLORD = {"10012/129": "55 JORDAN TENANT LLC (THE RABSKY GROUP)", "10012/344": "711 MONTGOMERY OWNER LLC"}
LOTS = {"10018/939": ["7904-6", "7904-7", "7904-8.01"], "9995/634": ["10601-47", "10601-48"]}
CATS = ["Condo unit", "1-4 family house", "Apartment building (5+ homes)", "Commercial", "Industrial", "Vacant land", "Other / exempt"]
def cat(ls, unit, cls=None):
    ls = [l for l in ls if l]; c = [cls] if cls else [C.get(l, {}).get("class", "") for l in ls]; u = sum(m.units(l) for l in ls)
    if unit: return "Commercial" if cls in ("4A", "4B") else CATS[0]
    if any(x == "4C" for x in c) or u >= 5 and not any(x in ("4B", "1") or cls and x == "2" for x in c): return CATS[2]
    if any(x == "4B" for x in c): return "Industrial"
    if any(x == "4A" for x in c): return "Commercial"
    if any(x == "2" for x in c) or 1 <= u <= 4: return CATS[1]
    return "Vacant land" if any(x == "1" for x in c) else CATS[6]
def akey(a):
    a = re.sub(r"[.,]", "", a.upper()); x = re.match(r"\s*(\d+)(?:-\d+)?\s+(?:JF |ST )?([A-Z0-9]+)", a); return x.groups() if x else None
ADDR = collections.defaultdict(list)
for l, r in L.items(): ADDR[akey(r["address"])].append(l)
def state():
    seen, out = set(), []
    # units sold in a new condo building before the tax list splits it: coded 06 on the whole lot, several deeds on one lot
    n6 = collections.Counter(m.lid(s) for s in m.S if s["nu"].strip() == "06" and s["rep"] >= 100000)
    BAD = {("240513", 689679550), ("240513", 560320450)}   # Culver Ave (Bayfront) entries, implausible amounts: counted, left out of dollars
    for s in m.S:
        d = s["rec_date"].strip(); l = m.lid(s); q = s["qual"].strip(); price = s["ver"] if s["ver"] >= 100000 and s["rep"] > 5 * s["ver"] else s["rep"]
        c = s["cls"].strip(); c = c + s["c4"].strip()[:1] if c == "4" else c
        k = (l, q, d, s["rep"]) if s["rep"] < 5e6 or q else (d, s["rep"])   # one deal entered under two lots
        if s["rep"] < 100000 or not d or k in seen: continue
        seen.add(k); out.append((f"20{d[:2]}-{d[2:4]}-{d[4:]}", cat([l], bool(q) and not (c[:1] == "4" and s["nu"].strip() != "06") or s["nu"].strip() == "06" and n6[l] >= 3, "2" if n6[l] >= 3 and s["nu"].strip() == "06" else c), None if (d, s["rep"]) in BAD else price, s["un"] != "N"))
    return out
def county():
    pr = {p["InstrumentNumber"]: p for p in m.P}; Q = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
    U = {r["instrument"]: r for r in csv.DictReader(open("out/jersey_city_property_sales_2026-07-01_to_12-29.csv", encoding="utf-8-sig"))}; out = []
    for i, d in m.D.items():
        ad = d["address"].upper()
        if "HOBOKEN" in ad and "HOBOKEN AVE" not in ad or "BAYONNE" in ad: continue
        ls = [x.strip() for x in d["block_lots"].split(";") if x.strip()]; fixed = ""; ls = LOTS.get(d["book_page"], ls); fx = FIX.get(i, {}); ls = [fx["lots"]] if fx.get("lots") else ls
        if not fx.get("lots") and not any(l in L for l in ls):   # lot mistyped on the deed index: same house number and street on the tax list
            hit = ADDR.get(akey(ad), []); 
            if len(hit) == 1: ls = hit; fixed = "lot taken from the address (deed index has " + (d["block_lots"] or "none") + ")"
        k = [l for l in ls if l in L]; p = pr.get(i)
        a, b = d["seller"].upper(), d["buyer"].upper(); nz = lambda s: re.sub(r"[^A-Z0-9]", "", s)
        unit = bool(d["mentions_unit"]) or bool(re.search(r"(STREET|ST|AVENUE|AVE|BLVD) \d+[A-Z] JERSEY", ad)) or any(l in m.condo_lot and l not in {x for x in ls if U.get(i)} for l in ls)
        if U.get(i) and not d["mentions_unit"] and "389 WASHINGTON" not in ad: unit = False
        note = "same owner on both sides" if nz(a) == nz(b) else "same first name on deed for both sides (maybe family)" if a.split()[:1] == b.split()[:1] and not re.search(r"LLC|INC|CORP|\bLP\b", a) else "estate, trust, bank or public seller" if m.fid.search(a) else ""
        if d["doc_type"].strip() not in ("DEED", "DEED NON RESIDENT"): note = "; ".join(x for x in (note, d["doc_type"].strip().lower()) if x)
        lo, hi = (int(p["price_low"]), int(p["price_high"])) if p else ("", "")
        note = "; ".join(x for x in (note, fixed, PART.get(d["book_page"], "")) if x)
        note = "; ".join(dict.fromkeys(x for x in (note, "" if "estate, trust, bank" in note and fx.get("flag", "").startswith(("estate", "bank")) else fx.get("flag", "")) if x))
        pl = [l for l in k if "proposed" in L[l]["units_source"]]
        unit = unit or fx.get("category") == CATS[0]
        out.append(dict(recorded=d["recorded"], category=cat(ls, unit), multifamily_commercial_vacant="yes" if cat(ls, unit) in CATS[2:] or not unit and (pl or lo and lo >= 5000000) else "no", address=d["address"], block_lots="; ".join(ls), price_about=(lo + hi + 1) // 2 if p else "", price_low=lo, price_high=hi, price_on_deed=EX.get(d["book_page"], ""),
            homes_on_lots="" if unit else int(sum(m.units(l) for l in k)), homes_planned="" if unit else int(sum(float(L[l]["units"] or 0) for l in pl)), tax_class="; ".join(sorted({C.get(l, {}).get("class", "") for l in ls} - {""})),
            year_built=L[k[0]]["year_built"] if len(k) == 1 else "", ward=C.get(k[0], {}).get("ward", "") if k else "", neighborhood=C.get(k[0], {}).get("neighborhood", "") if k else "",
            seller=d["seller"], buyer=d["buyer"], landlord_group_before_sale=LANDLORD.get(d["book_page"]) or U.get(i, {}).get("landlord_group_before_sale", ""), on_512_list="yes" if d["on_512_list"] or U.get(i, {}).get("on_512_list") == "yes" else "no",
            check_before_using_price=note, doc_type=d["doc_type"], book_page=d["book_page"], instrument=i, legal_description=d["legal_description"]))
    return sorted(out, key=lambda r: (r["multifamily_commercial_vacant"] != "yes", CATS.index(r["category"]) if r["category"] in CATS[2:6] else 9, -(r["price_about"] or 0)))
if __name__ == "__main__":
    N = county(); w = csv.DictWriter(open("out/jersey_city_all_sales_2026-07-01_to_12-29.csv", "w", newline="", encoding="utf-8-sig"), fieldnames=list(N[0])); w.writeheader(); w.writerows(N)
    print(len(N), collections.Counter(r["category"] for r in N), collections.Counter(r["check_before_using_price"] for r in N))
    for r in N:
        if r["category"] in CATS[2:]: print(r["category"][:10], r["price_about"], r["address"][:42], r["block_lots"][:26], r["homes_on_lots"], r["homes_planned"], r["tax_class"], r["buyer"][:26], sep="|")
    A = state() + [(r["recorded"], r["category"], r["price_about"], not r["check_before_using_price"]) for r in N if r["price_about"]]
    H = lambda d: d[:4] + (" Jan-Jun" if d[5:7] <= "06" else " Jul-Dec"); per = sorted({H(a[0]) for a in A if a[0] >= "2019-07"})
    rows = []
    for c in CATS:
        for p in per:
            v = [a[2] for a in A if a[1] == c and H(a[0]) == p]; rows.append(dict(category=c, half_year=p, sales=len(v), total_dollars=round(sum(x for x in v if x)), median_price=round(st.median([x for x in v if x])) if any(v) else ""))
        print(c, [(r["half_year"][2:8], r["sales"], round(r["total_dollars"] / 1e6)) for r in rows if r["category"] == c])
    for r in rows: r.pop("total_dollars")   # the state file has mistyped prices (165 Danforth at $36.6M), so dollar totals mislead
    w = csv.DictWriter(open("out/jersey_city_sales_volume_2019-07_to_2026-12.csv", "w", newline="", encoding="utf-8-sig"), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("same window Jul 1-Dec 29"); [print(y, collections.Counter(a[1] for a in A if f"{y}-07-01" <= a[0] <= f"{y}-12-29")) for y in range(2019, 2027)]
