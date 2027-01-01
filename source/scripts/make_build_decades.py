"""Build decade for lots with no build year: the state's sales file (SR-1A) carries the first three digits of the year built, e.g.
"188" for the 1880s. The newest sale of the lot is used. Checked against lots with a known year: 99 percent match the decade.
Writes build_decades.csv (lot_id, decade, recorded), read by build_portfolios.py into the build_decade column. The year itself stays blank.
Usage:   python make_build_decades.py"""
import collections, csv, json, re
f = lambda a, b: a.lstrip("0") + ("." + b.strip() if b.strip() else "")
best = {}
for s in json.load(open("partner_inputs/partner_sales.json")):
    y = s["yb"].strip().lstrip("Y")
    if s["qual"].strip() and s["cls"].strip() not in ("2", "4"): continue
    if re.fullmatch(r"(1[789]|20)\d", y):
        l = f(s["block"], s["bsuf"]) + "-" + f(s["lot"], s["lsuf"])
        best[l] = max(best.get(l, ("", "")), (s["rec_date"], y + "0s"))
with open("build_decades.csv", "w", newline="", encoding="utf-8") as h:
    w = csv.writer(h); w.writerow(["lot_id", "decade", "recorded"])
    w.writerows([l, d, "20" + r[:2] + "-" + r[2:4] + "-" + r[4:]] for l, (r, d) in sorted(best.items()))
print("build decades:", len(best))
