"""SeeClickFix funnel: what happened after each tenant report, before any court step.
Stages per report, all on the report's lot:
  1 reported                      every housing report with a lot (jc_housing_reports_with_lots.csv)
  2 city answered on SeeClickFix  scf_flags/jc_housing_response_flags.csv (city_response, outcome)
  3 finding stated                inspector found an issue / found no issue (SeeClickFix comments)
  4 city enforcement case opened  city_code_cases.csv (EnerGov): a housing, health, construction or zoning case opened
                                  0-120 days after the report (lead, vacant-property and foreclosure registrations left out)
  5 city violation                that case (or another opened in the window) reached a violation status: NOV, Escalated,
                                  In Violation, Fees Due, summonses; "Closed - Unfounded" recorded separately
  6 state inspection after        the lot's next state (DCA) inspection within 365 days of the report, with its violations
  (7 court                        not yet pulled: county lis pendens / municipal court records come next)
What the city said on SeeClickFix (Dec 2, scf_comment_outcomes.py, from each report's comment thread in jc_housing.csv):
  city_action, assigned / assigned_to / assigned_inspector, inspector_promised, inspection_result, rent_control_check /
  rent_control_answer, marked_duplicate, followed_up, and inspection_no_result (assigned to an inspector or promised one,
  no result posted).
Whether the lot's city records were pulled at all is in city_records_pulled (energov_pull/*_done.csv): where they were
not, stages 4-5 are unknown, not "no". Reports less than 120 days old cannot show a full city follow-up window.
Outputs (internal): scf_flags/scf_funnel_by_report.csv, scf_flags/scf_funnel_summary.csv"""
import csv, collections, datetime, glob, re
from scf_comment_outcomes import classify
csv.field_size_limit(10 ** 9)
D = lambda s: datetime.date.fromisoformat(s[:10]) if s and re.match(r"\d{4}-\d\d-\d\d", s) else None
REP = {r["id"]: r for r in csv.DictReader(open("jc_housing_reports_with_lots.csv", encoding="utf-8"))}
FL = {r["id"]: r for r in csv.DictReader(open("scf_flags/jc_housing_response_flags.csv", encoding="utf-8"))}
RAW = {r["id"]: r for r in csv.DictReader(open("jc_housing.csv", encoding="utf-8"))}
LOT = {x["lot_id"]: x for x in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
CASES = collections.defaultdict(list)
ENF = {"housing complaint", "health complaint", "construction code", "zoning code"}
for c in csv.DictReader(open("city_code_cases.csv", encoding="utf-8")):
    if c["kind"] in ENF and D(c["opened"]): CASES[c["lot_id"]].append(c)
PULLED = set()
for f in glob.glob("energov_pull/*_done.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8")): PULLED.add(r["lot_id"])
PULLED |= set(CASES)                                    # any lot with records was searched one way or another
VIOL = re.compile(r"NOV|ESCALAT|IN VIOLATION|FEES DUE|SUMMONS|DOAH", re.I)
ASOF = max(D(c["opened"]) for cs in CASES.values() for c in cs)
out = []
for rid, r in REP.items():
    lid, d0 = r["lot_id_best"], D(r["created_at"])
    if not lid or not d0: continue
    f = FL.get(rid, {}); x = LOT.get(lid, {})
    win = [c for c in CASES.get(lid, []) if 0 <= (D(c["opened"]) - d0).days <= 120]
    win.sort(key=lambda c: c["opened"])
    viol = [c for c in win if VIOL.search(c["status"])]
    unf = [c for c in win if "UNFOUNDED" in c["status"].upper()]
    insp = []
    for part in (x.get("dca_inspection_history") or "").split(";"):
        m = re.match(r"\s*(\d{4}-\d\d-\d\d):\s*(\d+)", part)
        if m and 0 <= (D(m.group(1)) - d0).days <= 365: insp.append((m.group(1), int(m.group(2))))
    pulled = lid in PULLED
    age = (ASOF - d0).days
    out.append(dict(
        id=rid, created=r["created_at"][:10], request_type=r["request_type"], lot_id=lid, address=x.get("address", r.get("lot_address", "")),
        owner_group=x.get("portfolio_id", ""), city_responded=f.get("city_response", ""), days_to_response=f.get("days_to_first_response", ""),
        scf_outcome=f.get("outcome", ""), finding=("issue found" if f.get("outcome") == "Inspector found an issue" else
                                                   "no issue found" if f.get("outcome") == "Inspector found no issue" else ""),
        city_records_pulled="yes" if pulled else "no", full_120_day_window="yes" if age >= 120 else f"no ({age} days)",
        city_case_opened=("yes" if win else "no") if pulled else "unknown", city_case=(win[0]["case_number"] if win else ""),
        city_case_kind=(win[0]["kind"] if win else ""), city_case_status=(win[0]["status"] if win else ""),
        days_to_city_case=((D(win[0]["opened"]) - d0).days if win else ""),
        city_violation=("yes" if viol else "no") if pulled else "unknown", city_violation_case=(viol[0]["case_number"] + " " + viol[0]["status"] if viol else ""),
        city_unfounded="yes" if unf else "", state_registered="yes" if x.get("bhi_registrations") else "no",
        state_inspection_after=(insp[0][0] if insp else ""), state_violations_found=(insp[0][1] if insp else ""),
        state_open_penalties=x.get("dca_open_balance", ""), court="not yet pulled",
        **(lambda c: dict(c, inspection_no_result="yes" if (c["assigned_inspector"] == "yes" or c["inspector_promised"] == "yes")
                          and not c["inspection_result"] else "no"))(
            classify(RAW.get(rid, {}).get("comments", ""), RAW.get(rid, {}).get("request_type", r["request_type"])))))
out.sort(key=lambda r: r["created"])
w = csv.DictWriter(open("scf_flags/scf_funnel_by_report.csv", "w", newline="", encoding="utf-8"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
# summary by request type: reports, answered, finding, city case, city violation (among pulled lots with a full window), state inspection
S = []
RESULT_NAMES = ["summons issued", "notice of violation", "warning issued", "condition abated", "no cause for action",
                "no access / complainant unreachable", "outside city jurisdiction", "inspected, other note"]
GROUPS = [("All housing reports", lambda r: True),
          ("Portside Towers (155 Washington St) only", lambda r: r["lot_id"] == "15902-1"),     # 1,340 reports, one campaign
          ("All other buildings", lambda r: r["lot_id"] != "15902-1")]
GROUPS += [(f"All other buildings: {k}", (lambda k: lambda r: r["lot_id"] != "15902-1" and r["request_type"] == k)(k))
           for k, _ in collections.Counter(r["request_type"] for r in out if r["lot_id"] != "15902-1").most_common()]
for t, fn in GROUPS:
    rs = [r for r in out if fn(r)]
    full = [r for r in rs if r["city_records_pulled"] == "yes" and r["full_120_day_window"] == "yes"]
    reg = [r for r in rs if r["state_registered"] == "yes"]
    S.append({"request_type": t, "reports": len(rs), "buildings": len({r["lot_id"] for r in rs}),
              "city_answered_on_scf": sum(r["city_responded"] == "True" for r in rs),
              "finding_issue": sum(r["finding"] == "issue found" for r in rs), "finding_no_issue": sum(r["finding"] == "no issue found" for r in rs),
              "reports_checkable_for_city_case": len(full),
              "city_case_within_120_days": sum(r["city_case_opened"] == "yes" for r in full),
              "city_violation_within_120_days": sum(r["city_violation"] == "yes" for r in full),
              "city_case_unfounded": sum(r["city_unfounded"] == "yes" for r in full),
              "state_registered_buildings": len(reg),
              "state_inspection_within_a_year": sum(bool(r["state_inspection_after"]) for r in reg),
              "state_inspection_found_violations": sum((r["state_violations_found"] or 0) > 0 for r in reg if r["state_inspection_after"]),
              # what the city said on SeeClickFix (scf_comment_outcomes.py)
              "city_wrote_anything": sum(r["followed_up"] == "yes" for r in rs),
              "city_substantive_reply": sum(r["city_action"] == "substantive reply" for r in rs),
              "city_acknowledgement_only": sum(r["city_action"] == "acknowledgement only" for r in rs),
              "routed_only_no_words": sum(r["city_action"] == "routed only" for r in rs),
              "no_city_action": sum(r["city_action"] == "none" for r in rs),
              "assigned": sum(r["assigned"] == "yes" for r in rs),
              "assigned_to_inspector": sum(r["assigned_inspector"] == "yes" for r in rs),
              "inspector_promised": sum(r["inspector_promised"] == "yes" for r in rs),
              "inspection_result_posted": sum(bool(r["inspection_result"]) for r in rs),
              **{"result_" + k.split(" /")[0].replace(" ", "_").replace(",", ""): sum(r["inspection_result"] == k for r in rs) for k in RESULT_NAMES},
              "inspector_assigned_or_promised_no_result": sum(r["inspection_no_result"] == "yes" for r in rs),
              "rent_control_checks": sum(r["rent_control_check"] == "yes" for r in rs),
              "rc_covered": sum(r["rent_control_answer"] == "covered" for r in rs),
              "rc_not_covered": sum(r["rent_control_answer"] == "not covered" for r in rs),
              "rc_under_review_no_answer": sum(r["rent_control_answer"] == "under review (no answer yet)" for r in rs),
              "rc_no_reply": sum(r["rent_control_answer"] == "no reply on rent control" for r in rs),
              "marked_duplicate": sum(r["marked_duplicate"] == "yes" for r in rs)})
w = csv.DictWriter(open("scf_flags/scf_funnel_summary.csv", "w", newline="", encoding="utf-8"), fieldnames=list(S[0])); w.writeheader(); w.writerows(S)
print("as of", ASOF, "| reports", len(out), "| city records pulled for", sum(r["city_records_pulled"] == "yes" for r in out),
      "| full window", sum(r["full_120_day_window"] == "yes" for r in out))
for s in S: print(s)
