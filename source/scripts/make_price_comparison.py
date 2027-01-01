"""Sale prices after the state sales file ends . State SR-1A sales through Jun 30 2026 against the county
price search from Jul 1 2026 (each price known within 5 percent; midpoint used). Like for like: recorded deeds of $100,000+,
by RECORDING date, same screens on both sides where the data allow (one lot, one deed per property per day)."""
import csv, json, collections, statistics as st, re, random
random.seed(1)
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
def lid(s):
    f = lambda a, b: a.lstrip("0") + ("." + b.strip() if b.strip() else "")
    return f(s["block"], s["bsuf"]) + "-" + f(s["lot"], s["lsuf"])
S = json.load(open("partner_inputs/partner_sales.json"))
tot, condo_lot = {}, set()
rows, seen = [], set()
for s in sorted(S, key=lambda s: s["rec_date"]):
    l = lid(s); q = s["qual"].strip()
    if q or s["cls"].strip() == "15": condo_lot.add(l)
    if not q and s["tot"] and s["cls"].strip() == "2": tot[l] = s["tot"]
    k = (l, q, s["rec_date"], s["rep"])
    if s["rep"] < 100000 or s["addl"] or k in seen or not s["rec_date"].strip(): continue
    seen.add(k); d = s["rec_date"]
    rows.append(dict(src="state", lot=l, date=f"20{d[:2]}-{d[2:4]}-{d[4:]}", price=s["rep"], cls=s["cls"].strip(), q=q, usable=s["un"] != "N", ass=s["tot"]))
D = {r["instrument"]: r for r in csv.DictReader(open("out/jersey_city_priced_deeds_2026-07-01_to_12-29.csv", encoding="utf-8-sig"))}
P = list(__import__("county_records").price_rows("price bands"))
fid = re.compile(r"\b(EXR|EXRX|EXTR|ADM|ADMR|ADMX|TR|ESTATE|DEC|TRUST|SHERIFF|HUDSON COUNTY|BANK|TRUSTEE|GDN|REFEREE)\b")
for p in P:
    d = D.get(p["InstrumentNumber"])
    if not d: continue
    ls = [x.strip() for x in d["block_lots"].split(";") if x.strip()]
    if len(ls) != 1: continue
    a, b = d["seller"].upper(), d["buyer"].upper(); fam = a.split()[:1] == b.split()[:1] and not re.search("LLC|INC|CORP", a)
    rows.append(dict(src="county", lot=ls[0], date=d["recorded"], price=(int(p["price_low"]) + int(p["price_high"])) / 2, cls="", unit=bool(d["mentions_unit"]), usable=not fam and not fid.search(a) and p["DocTypeDescription"].strip() in ("DEED", "DEED NON RESIDENT"), ass=0, addr=d["address"]))
# one assessment for every lot (2026 tax list), used for all periods; lots built or rebuilt after 2018 left out
A = {r["block_lot"]: float(r["net_assessed"] or 0) for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8")) if not (r["year_built"] or r["year_built_filled"] or "0")[:4] >= "2017"}
def units(l):
    try: return float(L[l]["units"] or 0) if "proposed" not in L[l]["units_source"] else 0
    except KeyError: return 0
for r in rows:
    if r["src"] == "state": r["kind"] = "condo" if r["q"] and r["cls"] == "2" else "house" if r["cls"] == "2" and not r["q"] else "other"
    else: r["kind"] = "condo" if r["unit"] or r["lot"] in condo_lot else "house" if 1 <= units(r["lot"]) <= 4 else "other"
    if r["kind"] == "house": r["n"] = int(units(r["lot"])); r["ratio"] = r["price"] / A[r["lot"]] if A.get(r["lot"], 0) > 50000 else None
if __name__ == "__main__":
    per = [("Jul-Dec 2024", "2024-07-01", "2024-12-31"), ("Jan-Jun 2025", "2025-01-01", "2025-06-30"), ("Jul-Dec 2025", "2025-07-01", "2025-12-31"), ("Jan-Jun 2026", "2026-01-01", "2026-06-30"), ("Jul-Dec 2026", "2026-07-01", "2026-12-31")]
    def ci(v):
        b = sorted(st.median(random.choices(v, k=len(v))) for _ in range(600)); return b[15], b[584]
    for us in (False, True):
        print("== screened" if us else "== all $100k+")
        for k, cond in [("condo", lambda r: r["kind"] == "condo"), ("1-family", lambda r: r["kind"] == "house" and r["n"] == 1), ("2-family", lambda r: r["kind"] == "house" and r["n"] == 2), ("3-4 family", lambda r: r["kind"] == "house" and r["n"] in (3, 4)), ("all homes", lambda r: r["kind"] in ("condo", "house"))]:
            print(k)
            for nm, a, b in per:
                v = [r["price"] for r in rows if a <= r["date"] <= b and cond(r) and (r["usable"] or not us)]
                if len(v) > 5:
                    q = st.quantiles(v, n=4); c = ci(v); u5 = sum(x < 500000 for x in v) / len(v); print(f"   {nm} n={len(v)} q1={q[0]:,.0f} med={q[1]:,.0f} ({c[0]:,.0f}-{c[1]:,.0f}) q3={q[2]:,.0f} under500k={u5:.0%}")
