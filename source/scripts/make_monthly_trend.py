"""Month-by-month sales counts and prices, Jan 2025 to Dec 29 2026 ."""
import csv, statistics as st, collections
import make_all_sales as a
m = a.m; N = a.county()
A = a.state() + [(r["recorded"], r["category"], r["price_about"], 1) for r in N if r["price_about"]]
months = [f"{y}-{k:02d}" for y in (2025, 2026) for k in range(1, 13)]
G = {"Condo units": a.CATS[:1], "Houses 1-4": a.CATS[1:2], "Apartments 5+": a.CATS[2:3], "Commercial/industrial/land": a.CATS[3:6]}
base = collections.defaultdict(list)
for r in m.rows:
    if r["kind"] == "condo" and "2023-01-01" <= r["date"] < "2025-01-01": base[r["lot"]].append(r["price"])
B = {l: st.median(v) for l, v in base.items() if len(v) >= 3}
def ci(v):
    b = sorted(st.median(m.random.choices(v, k=len(v))) for _ in range(500)); return b[12], b[487]
out = []
for mo in months:
    r = dict(month=mo, source="state" if mo < "2026-07" else "county")
    for g, c in G.items(): r[g] = sum(x[1] in c and x[0][:7] == mo for x in A)
    r["All"] = sum(r[g] for g in G)
    for g in ("Condo units", "Houses 1-4"):
        v = [x[2] for x in A if x[1] in G[g] and x[0][:7] == mo and x[2]]; r["median " + g] = round(st.median(v))
    h = [x["ratio"] for x in m.rows if x["kind"] == "house" and x["ratio"] and .4 < x["ratio"] < 6 and x["date"][:7] == mo]
    r["house price / assessment"] = round(st.median(h), 2); r["house n"] = len(h); r["house range"] = "%.2f-%.2f" % ci(h)
    c = [x["price"] / B[x["lot"]] for x in m.rows if x["kind"] == "condo" and x["lot"] in B and x["date"][:7] == mo]
    r["condo vs 2023-24 same building"] = round(st.median(c), 2); r["condo n"] = len(c); r["condo range"] = "%.2f-%.2f" % ci(c)
    out.append(r); print(*r.values(), sep=" | ")
w = csv.DictWriter(open("out/jersey_city_monthly_trend_2025-01_to_2026-12.csv", "w", newline="", encoding="utf-8-sig"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
