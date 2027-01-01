"""Review workbook for the building condition score (run after make_condition_score.py). Usage: python3 make_condition_score_review.py <date>"""
import sys, pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
D = sys.argv[1] if len(sys.argv) > 1 else "2026-12-12"
O = pd.read_csv(f"out/building_condition_scores_{D}.csv")
# the workbook shows buildings with 10+ homes only;
# scores are unchanged (still against the whole city); landlord rows are re-averaged over their 10+ home buildings
MIN_HOMES = 10
O = O[O.homes_used >= MIN_HOMES]
import numpy as np, os
# what the latest itemized state report found, by kind (make_report_severity.py); appended as columns
if os.path.exists(f"out/report_severity_{D}.csv"):
    _sv = pd.read_csv(f"out/report_severity_{D}.csv", dtype={"lot_id": str})
    _keep = ["lot_id", "report_dates", "report_items", "serious_items", "severity_points", "n_pests", "n_leaks / mold",
             "n_heat / hot water", "n_electrical", "n_structure / stairs", "n_fire safety / exits", "n_smoke / CO alarms",
             "n_elevators", "n_walls, ceilings, floors, paint", "n_plumbing fixtures", "n_ventilation", "n_no access"]
    O["lot_id"] = O.lot_id.astype(str)
    O = O.merge(_sv[[c for c in _keep if c in _sv.columns]], on="lot_id", how="left")
def _w(x, c):
    v = x[c].notna(); return round(np.average(x.loc[v, c], weights=x.loc[v, "homes_used"]), 1) if v.any() else np.nan
_S = O[O.portfolio_id.notna() & O.overall_score.notna()]
G = _S.groupby(["portfolio_id", "portfolio_name"]).apply(lambda x: pd.Series(dict(
    buildings=len(x), homes=int(x.units.sum()), full_coverage_buildings=int((x.confidence == "full").sum()),
    overall_score=_w(x, "overall_score"), peer_score=_w(x, "peer_score"), problem_points=round(x.problem_points.sum(), 1),
    problem_points_per_10_homes=round(10 * x.problem_points.sum() / x.homes_used.sum(), 1), inspector_score=_w(x, "inspector_score"),
    tenant_score=_w(x, "tenant_score"), notfixed_score=_w(x, "notfixed_score")))).reset_index()
G = G[G.buildings >= 3].sort_values("overall_score", ascending=False)
ren = {"lot_id": "lot", "units": "homes", "year_built": "year built", "owner_raw": "owner (tax list)", "portfolio_id": "group id", "portfolio_name": "landlord group",
       "peer_score": "peer score (50 = as expected for its size, age, ward; higher = worse)", "merged_lots": "other tax lots scored with it (same building)", "city_construction": "city construction-code safety points", "city_failed_orders": "city orders not complied with (weighted)", "overall_score": "OVERALL SCORE (rate per home vs the whole city; 50 = city average, higher = worse)", "overall_rank": "overall rank (1 = worst)", "overall_inspector": "overall: inspector part", "overall_tenant": "overall: tenant part", "overall_notfixed": "overall: not-fixed part", "needs_state_refresh": "state data may be stale", "violation_months": "violation-months after 1st re-inspection", "problem_points": "problem points (count, reference only)", "state_persist_points": "state points (persisting violations)", "penalty_points": "penalty points", "complaint_points": "complaint points", "state_viol": "state violations used (all registrations)", "violations_left_at_first_reinspection": "violations left at 1st re-inspection", "later_reinspection_violations": "violations found at later re-inspections", "overdue_unverified_violations": "violations with re-inspection overdue (1+ year)", "problem_points_per_10_homes": "problem points per 10 homes", "homes_used": "homes used", "year_used": "year used", "share_left_at_first_reinspection": "share still open at 1st re-inspection", "reinspections_with_violations": "re-inspections that still found violations", "violations_still_open": "violations still open at latest re-inspection", "confidence": "data coverage", "coverage": "sources", "inspector_score": "inspector findings",
       "tenant_score": "tenant reports", "notfixed_score": "not getting fixed", "dca_last_inspection": "last state inspection", "dca_last_inspection_violations": "state violations, last inspection",
       "state_persist": "state persistence points", "state_persist_expected": "expected for its size, age, ward", "city_enforce": "city notices / summonses (weighted)", "city_enforce_expected": "expected", "city_complaints": "city complaints (weighted)",
       "city_complaints_expected": "expected ", "scf_episodes": "SeeClickFix episodes (weighted)", "scf_episodes_expected": "expected  ", "notfixed": "not-fixed points",
       "report_dates": "state report used (date)", "report_items": "report: items", "serious_items": "report: serious items",
       "severity_points": "report: severity points", **{f"n_{k}": f"report: {k}" for k in ["pests", "leaks / mold", "heat / hot water",
       "electrical", "structure / stairs", "fire safety / exits", "smoke / CO alarms", "elevators", "walls, ceilings, floors, paint",
       "plumbing fixtures", "ventilation", "no access"]}}
README = [f"Building condition scores, version 4.4 ({D}). Internal; not on the maps.", "",
 "State violations are weighted by what the itemized state inspection report found (each building's latest cyclical report). An item is serious when the inspector flagged it as life safety, or when it is pests, leaks / mold or heat / hot water; serious items count 3, other items 1, paperwork 0.5, apartments inspectors could not enter 0, and items carried over from an earlier inspection count double. The first count is scaled by the building's points per item against the city average. Slow fixes are weighted the same way but more steeply: the time violations stay open counts a serious item 3 and a minor one 0.5, so a minor item left open counts a sixth as much as a serious one. Each stretch of open violations also counts for less the longer ago it ended (half per 2 years), like the other records. Buildings without a report keep unweighted counts. The 'report:' columns at the right show the counts by kind. The state registry's '01/1901' build year is a placeholder and is ignored; a tax-list year of 2019 or later is never replaced by an older state year.", "",
 f"This file lists buildings with {MIN_HOMES} or more homes only. Scores compare each building with the whole city (overall) or with similar buildings (peer), so 50 is still the city average. Landlord rows average each group's {MIN_HOMES}+ home buildings (groups with 3+ such buildings). All sizes are in building_condition_scores_<date>.csv.", "",
 "Two scores, both composites of rates on the same 0-100 scale (50 = as expected, +25 per doubling, -25 per halving; higher = worse). Parts and weights are the same: inspector findings 60%, tenant reports 30%, not getting fixed 10%, spread over the parts a building has data for.",
 "OVERALL SCORE: each part as a rate per home compared with the whole city's average rate, with no allowance for size, age or ward. Use it to find the worst buildings. Ratio = (observed + 3) / (city rate x homes + 3), so one or two records barely move a small building. Penalties are one-per-building events and are compared per building, not per home. Because small buildings have more recorded problems per home (the state appears to inspect every apartment: Portside's report covers about all 527), the top of the overall score is mostly small buildings; large buildings score low unless their problems are large for their size.",
 "PEER SCORE: the same parts compared with what is typical for buildings of the same size, age and ward. Use it for a like-for-like comparison.",
 "Inspector part of the overall score: state persistence (0.1 x violations at the last cyclical inspection + violation-months / 3 + for a re-inspection not held a year after violations were found, the average share left at a first re-inspection, about 17%, x those violations) and city enforcement (housing notices and summonses plus construction-code safety cases).",
 "Violation-months: from the first re-inspection on, each re-inspection's count is taken as open until the next re-inspection; after the last one, until now but at most 12 months. Violations fixed soon after the first re-inspection weigh little (Avalon Cove: 213 open for about 2 months); ones that drag on weigh a lot (65 Newkirk: 124 for 4 months, then 94 for 2). 'State data may be stale' marks buildings whose last re-inspection found violations with nothing newer for 12+ months: candidates for the state refresh list.",
 "PROBLEM POINTS are kept as a reference column (a count, not a score): persistence points + penalty points + complaint points.",
 "Why the state's first count weighs little: the state counts every item in every apartment (Portside's 515 in Oct 2024 were 320 broken bathroom exhaust fans, 62 wall surfaces, 33 faucets, 18 no-access, 19 carbon monoxide alarms and a few others; 26 flagged life safety). The public portal gives only counts; the itemized inspection report (PDF) is linked from each inspection.",
 "Reporter cap: each SeeClickFix episode is credited to the person who started it, and one person counts at most one episode per building per calendar quarter, whatever the request type (Portside: 1,336 reports from one account).",
 "City construction-code cases (from 2021, time-weighted) count where they are about the safety of an occupied building: unsafe structure / imminent hazard 10 points; elevator defects, fire protection, facade and illegal occupancy (no certificate of occupancy, illegal change of use) 3; overdue elevator safety tests and electrical / plumbing / mechanical subcode violations 1.5. Same type at the same building within 90 days counts once (a fire can produce several cases). Not counted: work without permits, missed inspections, fees and invoices, and cases whose text does not say what they are. 'Failure to comply with an order' adds 5 points (and to not getting fixed) only where the building has a counted case. These points join city notices and summonses in the inspector part.",
 "One building on several tax lots: where the state registration sits on one lot and lists more homes than that lot has, same-owner lots on the same block without their own registration that bring the total within 15% of the state's count are scored with it (29 buildings, 38 lots; Metropolis Towers = 270 + 280 Gregory Park Plaza). List: out/condition_score_lot_merges_<date>.csv.",
 "State re-inspection results newer than our pulls can be added by hand in dca_inspection_updates_manual.csv (Portside's re-inspection: 226 left, under appeal). Re-inspections under appeal, suspended or obstructed count as held.",
 "The peer score also credits follow-up in its not-getting-fixed part: the share of violations still open at the first re-inspection, each further re-inspection that still found violations, and violations still open now. It uses the state's home count when clearly larger than the tax list's, and the state's original build year when the tax year is a much later conversion (150 Bay: 171 homes, 1907).", "PEER SCORE details:",
 "What it is: for each rental building of 3+ homes, how its problems compare with what is typical for a building of its size, age and ward. 50 = as expected. Each doubling above expected adds 25 points (75 = twice expected, 100 = four times or more); each halving takes 25 off (25 = half, 0 = a quarter or less). Zero findings where some were expected scores below 50.",
 "Parts and weights: inspector findings 60% (state violations at the last inspection; city violation notices and summonses on housing and health cases), tenant reports 30% (city housing and health complaints; SeeClickFix reports grouped into episodes), not getting fixed 10% (state continuing-violation penalties, open state balances or judgments, escalated or open city cases, unresolved SeeClickFix reports). Weights are spread over the parts a building has data for.",
 "Severity: heat / hot water, lead, gas, electrical, elevator, smoke or CO detectors, no water and fire count double; mold, leaks, sewage and pests 1.5. Unfounded, void and withdrawn cases dropped; vacant-property and construction cases are not counted as living conditions.",
 "Time: records from 2021 on, each counting half as much per 2 years back. A state inspection older than 5 years counts half.",
 "Small numbers: ratio = (observed + 3) / (expected + 3), so one or two records barely move a building.",
 "Weight test: under 50/40/10, 70/20/10, 45/45/10 and 60/40/0 splits the ranking barely changes (rank correlation 0.98-0.999; 38-48 of the top 50 stay in the top 50).",
 "Data coverage: full = state inspection page and city records both pulled; partial = one of them; not scored = SeeClickFix only (unknown is not zero).",
 "Landlords: home-weighted average of their scored buildings, groups with 3+ scored buildings.",
 "Cautions: state results go stale between pulls (re-inspections held since are not seen unless added by hand); year built is rounded on the tax list; state pages and city searches were pulled for targeted groups first; tenant reports reflect how often tenants complain as well as conditions; tenant reports are sparse, so the score mostly reflects state inspections.",
 "Scripts: make_condition_score.py, make_condition_score_review.py."]
wb = Workbook(); H = Font(bold=True, color="FFFFFF"); F = PatternFill("solid", fgColor="305496")
ws = wb.active; ws.title = "README"
for l in README: ws.append([l])
ws.column_dimensions["A"].width = 150; ws["A1"].font = Font(bold=True, size=13)
for r in ws.iter_rows(min_row=3):
    for c in r: c.alignment = Alignment(wrap_text=True, vertical="top")
def sheet(t, df, w):
    s = wb.create_sheet(t); s.append(list(df.columns))
    for c in s[1]: c.font = H; c.fill = F; c.alignment = Alignment(wrap_text=True, vertical="top")
    for row in df.itertuples(index=False): s.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
    for i, x in enumerate(w, 1): s.column_dimensions[get_column_letter(i)].width = x
    s.freeze_panes = "C2"; s.auto_filter.ref = s.dimensions
S = O[O.overall_score.notna()].rename(columns=ren)
W = [11, 24, 6, 7, 8, 30, 9, 36, 12, 10, 22, 10, 10, 10, 12, 10, 10, 10, 8, 10, 8, 10, 8, 8]
sheet("Top 50 by overall score", S.head(50), W)
sheet("Top 50 by peer score", S.sort_values("peer score (50 = as expected for its size, age, ward; higher = worse)", ascending=False).head(50), W)
sheet("All scored buildings", S, W)
sheet("Landlords by overall score", G.rename(columns={"portfolio_id": "group id", "portfolio_name": "landlord group", "full_coverage_buildings": "buildings with full data"}), [10, 50, 10, 8, 12, 10, 12, 12, 10, 10, 10])
sheet("Landlords by peer score", G.sort_values("peer_score", ascending=False).rename(columns={"portfolio_id": "group id", "portfolio_name": "landlord group", "full_coverage_buildings": "buildings with full data"}), [10, 50, 10, 8, 12, 10, 10, 10, 10])
wb.save(f"out/condition_score_review_{D}.xlsx"); print("saved", len(S))
