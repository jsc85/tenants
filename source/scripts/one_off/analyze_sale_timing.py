"""
Do sales and ownership changes lead or lag tenant complaints?  (Dec 2, 2026)

Event study on rental lots (3+ homes, current lot table). For every deed on a lot, count complaints on that lot
in each quarter from 2 years before to 2 years after the deed, and divide by what lots of the same size got in
the same calendar months (so citywide growth in reporting and building size are taken out).
A ratio of 1.0 = an ordinary lot of that size; the shape of the curve around quarter 0 is the answer:
rising before the deed = complaints lead (problem buildings get sold); rising after = complaints lag (new owners).

Deed types (SR-1A, deeds 2019 on; no buyer/seller names in these files, so an "LLC change" can only be seen
as a paper transfer):
  market    usable (arm's-length) sale
  paper     nominal / not arm's length: codes 1-4, 14, 25, 26 (family, affiliates, convenience, quitclaim,
            $100 or less, other non-arm's-length) - where moves into or between LLCs show up
  distress  tax lien, fiduciary, judicial, sheriff, bankruptcy/short sale, deed in lieu, first resale after
            foreclosure: codes 9-13, 18, 31
Outcomes:
  scf       SeeClickFix tenant/landlord reports matched to a lot (Jul 2021 - Nov 2026)
  city      city housing and health complaints (EnerGov), only on the 4,230 lots searched in EnerGov
DCA (state) inspections are scheduled (cyclical / periodic / re-inspection), not complaint-driven, so they are
not tested as complaints.
Usage: python3 analyze_sale_timing.py [--no-portside]  -> analyses/sale_timing_*.csv
  --no-portside drops Portside Towers (15902-1, one tenant campaign, 1,340 of the 1,673 reports) from SeeClickFix;
  files get the suffix _no_portside.
"""
import csv, json, collections, random, os, datetime, sys
from partner_join import _key_part

OUT = "analyses"
os.makedirs(OUT, exist_ok=True)

# ---- universe: rental lots with 3+ homes -----------------------------------------------------------------------
HOMES = {}
for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
    try:
        u = float(r.get("units") or 0)
    except ValueError:
        u = 0
    if u >= 3:
        HOMES[r["lot_id"]] = u


def band(u):
    return 0 if u < 5 else 1 if u < 10 else 2 if u < 25 else 3 if u < 100 else 4


BAND = {l: band(u) for l, u in HOMES.items()}


def mi(d):                       # month index from a date string YYYY-MM-DD
    return int(d[:4]) * 12 + int(d[5:7]) - 1


def mlabel(m):
    return f"{m // 12}-{m % 12 + 1:02d}"


# ---- deeds -------------------------------------------------------------------------------------------------------
PAPER = {"1", "2", "3", "4", "14", "25", "26"}
DISTRESS = {"9", "10", "11", "12", "13", "18", "31"}
events = collections.defaultdict(set)          # type -> {(lot, month)}
for s in json.load(open("partner_inputs/partner_sales.json")):
    d = s.get("deed") or ""
    if not d.isdigit() or len(d) != 6 or (s.get("qual") or "").strip().upper().startswith("C"):
        continue                               # condo-unit deeds left out (one unit, not the building)
    y, m = 2000 + int(d[:2]), int(d[2:4])
    if not (2019 <= y <= 2026 and 1 <= m <= 12):
        continue
    code = (s.get("nu") or "").lstrip("0")
    t = "market" if s.get("un") == "U" else "paper" if code in PAPER else "distress" if code in DISTRESS else None
    if not t:
        continue
    lots = [(s["block"], s.get("bsuf"), s["lot"], s.get("lsuf"))]
    for a in s.get("addl") or []:
        if isinstance(a, dict) and a.get("block") and a.get("lot"):
            lots.append((a["block"], a.get("bsuf"), a["lot"], a.get("lsuf")))
    for b, bs, l, ls in lots:
        lid = f"{_key_part(b, bs)}-{_key_part(l, ls)}"
        if lid in HOMES:
            events[t].add((lid, y * 12 + m - 1))

# ---- outcomes ----------------------------------------------------------------------------------------------------
def monthly(rows):
    c = collections.Counter()
    for lid, d in rows:
        if lid in HOMES and d and len(d) >= 7:
            c[(lid, mi(d))] += 1
    return c


NO_PORTSIDE = "--no-portside" in sys.argv
SUF = "_no_portside" if NO_PORTSIDE else ""
scf = monthly((r["lot_id"], r["created"]) for r in csv.DictReader(open("scf_flags/scf_funnel_by_report.csv", encoding="utf-8"))
              if not (NO_PORTSIDE and r["lot_id"] == "15902-1"))
SEARCHED = {r["lot_id"] for r in csv.DictReader(open("city_code_cases_by_lot.csv", encoding="utf-8"))} & set(HOMES)
city = monthly((r["lot_id"], r["opened"]) for r in csv.DictReader(open("city_code_cases.csv", encoding="utf-8"))
               if r["kind"] in ("housing complaint", "health complaint") and r["lot_id"] in SEARCHED)

OUTCOMES = {
    "scf":  dict(counts=scf,  lots=set(HOMES), start=mi("2021-07-01"), end=mi("2026-10-01")),
    "city": dict(counts=city, lots=SEARCHED,   start=mi("2015-01-01"), end=mi("2026-10-01")),
}
W = 24                                          # months either side


def run(outcome, etype, ev):
    O = OUTCOMES[outcome]
    cnt, lots, start, end = O["counts"], O["lots"], O["start"], O["end"]
    # expected per lot-month = mean count for lots of the same size band in that calendar month
    nb = collections.Counter(BAND[l] for l in lots)
    tot = collections.Counter()
    for (l, m), n in cnt.items():
        if l in lots:
            tot[(BAND[l], m)] += n
    exp = lambda l, m: tot[(BAND[l], m)] / nb[BAND[l]]
    ev = [(l, m) for l, m in ev if l in lots and m - W >= start and m + W - 1 <= end]
    per = []                                     # per event: obs and exp by relative quarter
    for l, m in ev:
        o, e = [0.0] * 16, [0.0] * 16
        for k in range(-W, W):
            q = (k + W) // 3
            o[q] += cnt.get((l, m + k), 0)
            e[q] += exp(l, m + k)
        per.append((o, e))
    return ev, per


def curve(per):
    O = [sum(p[0][q] for p in per) for q in range(16)]
    E = [sum(p[1][q] for p in per) for q in range(16)]
    return O, E


def ratio(per, qs):
    o = sum(p[0][q] for p in per for q in qs)
    e = sum(p[1][q] for p in per for q in qs)
    return o / e if e else float("nan")


FAR_PRE, NEAR_PRE, NEAR_POST, FAR_POST = range(0, 4), range(4, 8), range(8, 12), range(12, 16)
random.seed(1)
curves, summary = [], []
for outcome in OUTCOMES:
    for etype in ("market", "paper", "distress"):
        ev, per = run(outcome, etype, events[etype])
        if not per:
            continue
        O, E = curve(per)
        for q in range(16):
            curves.append(dict(outcome=outcome, deed_type=etype, quarter=q - 8, months=f"{(q - 8) * 3} to {(q - 8) * 3 + 2}",
                               observed=int(O[q]), expected=round(E[q], 1), ratio=round(O[q] / E[q], 2) if E[q] else ""))
        r = {k: ratio(per, qs) for k, qs in (("yr2_before", FAR_PRE), ("yr1_before", NEAR_PRE),
                                             ("yr1_after", NEAR_POST), ("yr2_after", FAR_POST))}
        # bootstrap over events: change from year 2 before to year 1 before (lead) and year 1 before to year 1 after (lag)
        lead, lag = [], []
        for _ in range(1000):
            b = [random.choice(per) for _ in per]
            a2, a1, p1 = ratio(b, FAR_PRE), ratio(b, NEAR_PRE), ratio(b, NEAR_POST)
            if a2 and a1:
                lead.append(a1 / a2); lag.append(p1 / a1)
        lead.sort(); lag.sort()
        ci = lambda v: f"{v[int(.025 * len(v))]:.2f}-{v[int(.975 * len(v))]:.2f}" if v else ""
        summary.append(dict(outcome=outcome, deed_type=etype, deeds=len(per), lots=len({l for l, _ in ev}),
                            complaints_in_window=int(sum(O)),
                            **{k: round(v, 2) for k, v in r.items()},
                            lead_change=round(r["yr1_before"] / r["yr2_before"], 2) if r["yr2_before"] else "",
                            lead_ci95=ci(lead),
                            lag_change=round(r["yr1_after"] / r["yr1_before"], 2) if r["yr1_before"] else "",
                            lag_ci95=ci(lag),
                            deeds_from=mlabel(min(m for _, m in ev)), deeds_to=mlabel(max(m for _, m in ev))))

with open(f"{OUT}/sale_timing_curves{SUF}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(curves[0])); w.writeheader(); w.writerows(curves)
with open(f"{OUT}/sale_timing_summary{SUF}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary[0])); w.writeheader(); w.writerows(summary)
for s in summary:
    print(s)


# ---- the other direction: anchor on complaints, count deeds around them -------------------------------------------
# Needed for SeeClickFix (75% of reports are from 2026; deeds run to June 2026), useful as a check for city.
# Each lot-month with a complaint is an anchor; deeds on that lot in each quarter from 2 years before to 2 years
# after, divided by the deed rate of same-size lots in those calendar months. Only months with deed data count.
DEED_START, DEED_END = mi("2019-01-01"), mi("2026-06-01")
dcount = {t: collections.Counter(ev) for t, ev in events.items()}
anch = []
for outcome, O in OUTCOMES.items():
    lots = O["lots"]
    nb = collections.Counter(BAND[l] for l in lots)
    anchors = sorted({k for k in O["counts"] if k[0] in lots and O["start"] <= k[1] <= O["end"]})
    for etype in ("market", "paper", "distress"):
        dc = dcount[etype]
        tot = collections.Counter()
        for (l, m), n in dc.items():
            if l in lots:
                tot[(BAND[l], m)] += n
        per = []
        for l, m in anchors:
            o, e = [0.0] * 16, [0.0] * 16
            for k in range(-W, W):
                mm = m + k
                if DEED_START <= mm <= DEED_END:
                    q = (k + W) // 3
                    o[q] += dc.get((l, mm), 0)
                    e[q] += tot[(BAND[l], mm)] / nb[BAND[l]]
            per.append((l, o, e))
        bylot = collections.defaultdict(list)
        for l, o, e in per:
            bylot[l].append((o, e))
        L = list(bylot)
        def rq(sel, qs):
            o = sum(p[0][q] for x in sel for p in bylot[x] for q in qs)
            e = sum(p[1][q] for x in sel for p in bylot[x] for q in qs)
            return o / e if e else float("nan")
        res = {k: rq(L, qs) for k, qs in (("deeds_yr2_before", FAR_PRE), ("deeds_yr1_before", NEAR_PRE),
                                          ("deeds_yr1_after", NEAR_POST), ("deeds_yr2_after", FAR_POST))}
        boots = collections.defaultdict(list)
        for _ in range(500):
            b = [random.choice(L) for _ in L]
            for k, qs in (("b1", NEAR_PRE), ("a1", NEAR_POST)):
                boots[k].append(rq(b, qs))
        ci = lambda v: (lambda s: f"{s[int(.025 * len(s))]:.2f}-{s[int(.975 * len(s))]:.2f}")(sorted(x for x in v if x == x))
        anch.append(dict(outcome=outcome, deed_type=etype, complaint_months=len(per), lots=len(L),
                         deeds_seen=int(sum(sum(o) for _, o, _ in per)),
                         **{k: round(v, 2) for k, v in res.items()},
                         yr1_before_ci95=ci(boots["b1"]), yr1_after_ci95=ci(boots["a1"])))
        O_ = [sum(o[q] for _, o, _ in per) for q in range(16)]
        E_ = [sum(e[q] for _, _, e in per) for q in range(16)]
        for q in range(16):
            curves.append(dict(outcome=outcome + " (deeds around complaints)", deed_type=etype, quarter=q - 8,
                               months=f"{(q - 8) * 3} to {(q - 8) * 3 + 2}", observed=int(O_[q]), expected=round(E_[q], 1),
                               ratio=round(O_[q] / E_[q], 2) if E_[q] else ""))

with open(f"{OUT}/sale_timing_curves{SUF}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(curves[0])); w.writeheader(); w.writerows(curves)
with open(f"{OUT}/sale_timing_around_complaints{SUF}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(anch[0])); w.writeheader(); w.writerows(anch)
print("--- deeds around complaints")
for a in anch:
    print(a)
