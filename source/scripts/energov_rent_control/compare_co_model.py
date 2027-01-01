"""Compare new residential buildings from EnerGov certificates of occupancy with the model's build years.
python3 tools/compare_co_model.py  -> data/city/energov_co/co_vs_model.csv"""
import os, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
g = pd.read_csv("data/city/energov_co/co_new_residential.csv", parse_dates=["first_occupancy", "final_co"])
g["lot"] = g.MainParcel.str.replace("0906_", "", regex=False).str.replace("_", "-", regex=False)
L = pd.read_csv("work/lots_calibrated.csv", dtype={"block_lot": str}, low_memory=False)
st = L.groupby("block_lot").agg(model_homes=("homes_existing", "sum"), model_yb=("yb", "max"))
res = pd.read_pickle("work/projection.pkl")["res"]["middle"]; res["lot"] = res.lot.astype(str).str.split("#").str[0]
nb = res[res.new_homes > 0.5].groupby("lot").year.min().rename("model_pipeline_first_year")
nbh = res[res.year == 2030].groupby("lot").homes.sum().rename("model_pipeline_homes_2030")
def blk(l): return l.split("-")[0]
g = g.join(st, on="lot").join(nb, on="lot").join(nbh, on="lot")
# Census Day convention: a building first occupied after April 1 of year Y counts as Y+1 in the model
g["co_model_year"] = g.first_occupancy.dt.year + (g.first_occupancy.dt.month > 3).astype(int)
g.to_csv("data/city/energov_co/co_vs_model.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 38)
big = g[g.homes >= 40].sort_values("first_occupancy")
print(big[["address", "homes", "first_occupancy", "final_co", "co_model_year", "model_homes", "model_yb", "model_pipeline_first_year"]].to_string())
