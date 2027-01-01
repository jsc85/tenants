"""First move-in dates from EnerGov vs the model's year for every building the model counts as finished 2022-2026.
python3 tools/check_2026_timing.py -> data/city/energov_co/timing_check_2022_2026.csv"""
import json, os, glob
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
D = "data/city/energov_co/"
rec = [json.loads(l) for l in open(D + "parcel_permits.jsonl")] + [json.loads(l) for l in open("data/city/energov_pipeline_2026-11-13/energov_pipeline.jsonl")]
R = pd.DataFrame(rec)
for f in glob.glob("data/city/energov_user_pulls_2026-11-13/energov_*.csv"): R = pd.concat([R, pd.read_csv(f, dtype=str)])
R = pd.concat([R, pd.DataFrame([json.loads(l) for l in open(D + "co_cases.jsonl")])])
R["lot"] = R.MainParcel.fillna("").str.replace("0906_", "", regex=False).str.replace("_", "-", regex=False)
for c in ["ScheduleDate", "IssueDate", "FinalDate"]: R[c] = pd.to_datetime(R[c], errors="coerce", utc=True).dt.tz_localize(None)
t = R[R.CaseType.fillna("").str.contains("TCO") & R.CaseStatus.fillna("").str.contains("Pass", case=False)].groupby("lot").ScheduleDate.min()
c = R[(R.CaseType == "Certificate-CO") & R.CaseStatus.fillna("").str.contains("Issued|Complete")]
c = c.assign(d=c.FinalDate.fillna(c.IssueDate)).groupby("lot").d.min()
L = pd.read_csv("work/lots_calibrated.csv", dtype={"block_lot": str}, low_memory=False)
L["base"] = L.block_lot.str.split("#").str[0]
m = L[(L.yb >= 2022) & (L.homes_existing >= 20)].groupby(["base", "yb"]).homes_existing.sum().reset_index()
J = pd.read_csv("work/jc_lots.csv", dtype=str, low_memory=False).drop_duplicates("block_lot").set_index("block_lot")
m["address"] = m.base.map(J.address)
m["first_tco"] = m.base.map(t); m["first_co"] = m.base.map(c)
m["first_movein"] = m[["first_tco", "first_co"]].min(axis=1)
m["movein_model_year"] = m.first_movein.dt.year   # the model dates buildings by the calendar year of completion (METHOD section 7)
m["diff"] = m.movein_model_year - m.yb
f = lambda k: 0 if k < 0 else (0.4 if k == 0 else (0.9 if k == 1 else 1.0))   # model lease-up by years since opening
m["homes_2026_model"] = m.apply(lambda r: r.homes_existing * f(2026 - r.yb), axis=1)
m["homes_2026_records"] = m.apply(lambda r: r.homes_existing * f(2026 - r.movein_model_year) if pd.notna(r.movein_model_year) else None, axis=1)
m.to_csv(D + "timing_check_2022_2026.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 26)
print(len(m), "buildings;", m.first_movein.notna().sum(), "with a move-in date")
print(m.groupby("diff").agg(buildings=("base", "size"), homes=("homes_existing", "sum")).to_string())
x = m[m["diff"].abs() >= 1].sort_values("homes_existing", ascending=False)
print(x[["base", "address", "homes_existing", "yb", "first_tco", "first_co", "movein_model_year"]].to_string())
d = m.dropna(subset=["homes_2026_records"])
print("occupied-home equivalents in 2026, model vs records (dated buildings):", round(d.homes_2026_model.sum()), round(d.homes_2026_records.sum()))
