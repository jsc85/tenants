"""Permit-to-occupancy lag and first-occupancy dates for new residential buildings (5+ homes), from EnerGov.
python3 tools/analyze_permit_lag.py -> data/city/energov_co/new_buildings_timeline.csv
first_occupancy = earliest passed TCO inspection, else earliest TCO/CO date; permit = earliest building permit issued
(footing / foundation / new building) in the 8 years before first occupancy."""
import json, os, re
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
D = "data/city/energov_co/"
co = pd.read_csv(D + "co_new_residential.csv", parse_dates=["first_occupancy", "final_co"])
co = co[co.homes >= 5]
P = pd.DataFrame([json.loads(l) for l in open(D + "parcel_permits.jsonl")])
for c in ["IssueDate", "ScheduleDate", "RequestDate", "FinalDate", "ApplyDate"]:
    P[c] = pd.to_datetime(P.get(c), errors="coerce", utc=True).dt.tz_localize(None)
P["desc"] = P.Description.fillna("").str.upper()
tco = P[P.CaseType.fillna("").str.contains("TCO") & P.CaseStatus.fillna("").str.contains("Pass", case=False)]
tco_first = tco.groupby("_parcel").ScheduleDate.min().rename("tco_inspection")
bp = P[(P.CaseType.fillna("").str.contains("Building Subcode|New Construction")) & P.IssueDate.notna()
       & P.desc.str.contains(r"FOOTING|FOUNDATION|PILING|NEW BUILDING|NEW CONSTRUCTION|CONSTRUCT|NEW \d|STORY|UNIT|SITE PREP|EXCAVAT")
       & ~P.desc.str.contains(r"SIGN|FENCE|POOL|CRANE|SCAFFOLD|SIDEWALK SHED|DEMOLI|ROOF REPAIR|SOLAR")]
rows = []
for _, b in co.iterrows():
    p = b.MainParcel
    occ = min([d for d in [tco_first.get(p), b.first_occupancy] if pd.notna(d)], default=pd.NaT)
    cand = bp[(bp._parcel == p) & (bp.IssueDate < occ) & (bp.IssueDate > occ - pd.Timedelta(days=8 * 365))] if pd.notna(occ) else bp.iloc[0:0]
    permit = cand.IssueDate.min() if len(cand) else pd.NaT
    rows.append({"MainParcel": p, "address": b.address, "homes": b.homes, "permit": permit, "first_occupancy": occ,
                 "final_co": b.final_co, "lag_years": (occ - permit).days / 365.25 if pd.notna(permit) and pd.notna(occ) else None,
                 "permit_case": cand.sort_values("IssueDate").CaseNumber.iloc[0] if len(cand) else None})
T = pd.DataFrame(rows)
T["size"] = pd.cut(T.homes, [4, 19, 99, 299, 1e9], labels=["5-19", "20-99", "100-299", "300+"])
T.to_csv(D + "new_buildings_timeline.csv", index=False)
print(len(T), "buildings,", T.lag_years.notna().sum(), "with a permit date")
print(T.groupby("size", observed=True).lag_years.describe()[["count", "25%", "50%", "75%"]].round(2).to_string())
