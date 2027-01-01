"""
Rank landlord groups (portfolios) on state housing-inspection violations against the citywide baseline.

Baseline: the tier 4 random sample (300 active registrations outside tiers 1-3, seed 20261112): violations at the
last completed cyclical inspection per 10 units, over the buildings with an inspection (290; 3-18 units).
Reproduced here: 26.7 per 10 units (bootstrap 95% range about 24.1-29.5).

Fair comparison rules
  - Same building size as the baseline: only registrations with 3-19 units count toward a group's rate. Larger
    buildings are listed (their own rate) but get no verdict: the sample has no buildings that size to compare with.
  - Coverage: a group is rated only if we have pulled the state's pages for at least 80% of its active small
    registrations. Tier 1 targeted complaint buildings; a group known only through those would look worse than it is.
  - At least 5 inspected small buildings.
  - Verdict from a bootstrap of the DIFFERENCE (group rate - baseline rate), resampling buildings within the group
    and within the sample, 2,000 rounds: "above" / "below" when the 95% range of the difference excludes 0,
    otherwise "within range".
  - Rate = total violations / total units (a ratio of sums, so big buildings weigh by their units).
Caveats: counts depend on inspection year and inspector; cyclical inspections are about 5 years apart.

Usage:   python rank_portfolios.py
Reads:   dca_building_summary.csv, dca_portal_targets_tier4.csv, jc_lot_portfolios.csv, jc_portfolios.csv,
         bhi_registry_jc.csv, bhi_owners_jc.csv
Output:  portfolio_rankings.csv  (one row per portfolio with any state data)
"""
import collections, csv, random

SEED, ROUNDS = 20261114, 2000
SMALL = range(3, 20)
MIN_INSPECTED, MIN_COVERAGE = 5, 0.80

D = {r["bhi_registration"]: r for r in csv.DictReader(open("dca_building_summary.csv", encoding="utf-8"))}
L = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
P = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
units = lambda r: int(r.get("units") or 0)
viol = lambda r: int(r.get("last_inspection_violations") or 0)


def inspected(r):
    return bool(r.get("last_inspection")) and units(r) > 0


def rate(rs):
    u = sum(units(r) for r in rs)
    return 10 * sum(viol(r) for r in rs) / u if u else None


# baseline
T4 = [r["bhi_registration"] for r in csv.DictReader(open("dca_portal_targets_tier4.csv", encoding="utf-8"))]
base = [D[g] for g in T4 if g in D and inspected(D[g])]
BASE = rate(base)

# every active registration on a lot, so coverage can be measured (registry file + owner file)
regs = {}
for f in ("bhi_registry_jc.csv", "bhi_owners_jc.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        if r.get("lot_id") and (r.get("status", "Active") or "Active") == "Active":
            regs.setdefault(r["bhi_registration"], dict(lot_id=r["lot_id"], units=r.get("units") or 0))

group = collections.defaultdict(list)            # portfolio -> [registration]
for g, r in regs.items():
    pid = L.get(r["lot_id"], {}).get("portfolio_id")
    if pid:
        group[pid].append(g)

rng = random.Random(SEED)
out = []
for pid, gs in group.items():
    small_all = [g for g in gs if int(regs[g]["units"] or 0) in SMALL]
    pulled = [D[g] for g in gs if g in D]
    small = [r for r in pulled if units(r) in SMALL and inspected(r)]
    large = [r for r in pulled if units(r) >= 20 and inspected(r)]
    if not pulled:
        continue
    cov = sum(1 for g in small_all if g in D) / len(small_all) if small_all else None
    row = dict(portfolio_id=pid, portfolio_name=P.get(pid, {}).get("portfolio_name", ""),
               confidence=P.get(pid, {}).get("confidence", ""), lots=P.get(pid, {}).get("lots", ""),
               homes=P.get(pid, {}).get("units", ""),
               small_registrations=len(small_all), small_pulled_share=f"{cov:.0%}" if cov is not None else "",
               small_inspected=len(small), small_units=sum(units(r) for r in small),
               small_violations=sum(viol(r) for r in small),
               rate_per_10=round(rate(small), 1) if small else "",
               range_low="", range_high="", difference_low="", difference_high="",
               inspected_since_2021=f"{sum(1 for r in small if r['last_inspection'] >= '2021') / len(small):.0%}" if small else "",
               large_inspected=len(large), large_units=sum(units(r) for r in large),
               large_rate_per_10=round(rate(large), 1) if large else "",
               open_balance=sum(int(r.get("open_balance") or 0) for r in pulled),
               open_judgments=sum(int(r.get("open_judgments") or 0) for r in pulled),
               verdict="")
    if len(small) < MIN_INSPECTED:
        row["verdict"] = "too few inspected small buildings"
    elif cov is None or cov < MIN_COVERAGE:
        row["verdict"] = "not rated: less than 80% of its small buildings pulled"
    else:
        rs, ds = [], []
        rng = random.Random(f"{SEED}-{pid}")       # one fixed stream per group: a new pull elsewhere can't move its range
        for _ in range(ROUNDS):
            g_ = rate([rng.choice(small) for _ in small]); b_ = rate([rng.choice(base) for _ in base])
            rs.append(g_); ds.append(g_ - b_)
        rs.sort(); ds.sort()
        lo, hi = int(ROUNDS * .025), int(ROUNDS * .975) - 1
        row.update(range_low=round(rs[lo], 1), range_high=round(rs[hi], 1),
                   difference_low=round(ds[lo], 1), difference_high=round(ds[hi], 1),
                   verdict="above baseline" if ds[lo] > 0 else "below baseline" if ds[hi] < 0 else "within range")
    out.append(row)

order = {"above baseline": 0, "below baseline": 1, "within range": 2}
out.sort(key=lambda r: (order.get(r["verdict"], 3), -(r["rate_per_10"] or 0) if r["rate_per_10"] != "" else 0))
with open("portfolio_rankings.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(f"baseline {BASE:.1f} per 10 units on {len(base)} sampled buildings |",
      dict(collections.Counter(r["verdict"] for r in out)))
