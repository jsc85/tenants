"""Poisson (quasi-ML, robust errors) regressions. Do building age and building size predict violations and complaints? (Dec 12, user request)
Negative binomial regressions on rental buildings of 3+ homes. Usage: python3 analyze_age_size.py"""
import pandas as pd, numpy as np, statsmodels.formula.api as smf, statsmodels.api as sm, warnings, glob, csv
warnings.filterwarnings("ignore")
d = pd.read_csv("jc_lot_portfolios.csv", low_memory=False)
P = pd.read_csv("jc_portfolios.csv")[["portfolio_id", "units", "lots"]].rename(columns={"units": "g_units", "lots": "g_lots"})
d = d.merge(P, on="portfolio_id", how="left")
d = d[(d.units >= 3) & d.owner_type.isin(["company", "individual"]) & d.year_built.between(1800, 2026)].copy()
print("year_built most common values:", d.year_built.value_counts().head(6).to_dict())
d["age_band"] = pd.cut(d.year_built, [0, 1919, 1959, 1999, 2030], labels=["pre1920", "1920_59", "1960_99", "2000plus"])
d["size_band"] = pd.cut(d.units, [2, 5, 9, 19, 49, 1e6], labels=["3_5", "6_9", "10_19", "20_49", "50plus"])
d["log_units"] = np.log(d.units)
d["g_units"] = d.g_units.fillna(d.units)
d["owner_size"] = pd.cut(d.g_units, [0, 19, 99, 499, 1e7], labels=["under20", "20_99", "100_499", "500plus"])
d["rc"] = (d.rent_controlled_now == "yes").astype(int)
d["subsidized"] = d.subsidy_programs.notna().astype(int)
d["ward"] = d.ward.fillna("unk")
for c in ["reports", "city_housing_complaints_since_2021", "dca_last_inspection_violations"]:
    d[c] = pd.to_numeric(d[c], errors="coerce")
searched = set()
for f in glob.glob("energov_pull/*_done.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")): searched.add(r.get("lot_id", ""))
d["city_searched"] = d.lot_id.isin(searched)
print("city-searched share by size:", d.groupby(pd.cut(d.units,[2,5,9,19,49,1e6]), observed=True).city_searched.mean().round(2).to_dict())
insp = d[d.dca_last_inspection.fillna("").str[:4].astype(str).str.isdigit() & (d.dca_last_inspection.fillna("0").str[:4] >= "2019")].copy()
insp = insp[insp.dca_last_inspection_violations.notna()]
models = {
    "State violations at last inspection (inspected 2019+)": (insp, "dca_last_inspection_violations"),
    "City housing complaints since 2021 (lots searched in city records)": (d[d.city_searched], "city_housing_complaints_since_2021"),
    "SeeClickFix tenant reports": (d, "reports"),
    "SeeClickFix tenant reports, without Portside Towers": (d[d.lot_id != "15902-1"], "reports"),
}
out = []
for name, (df, y) in models.items():
    df = df.copy(); df[y] = df[y].fillna(0)
    for spec, f in [("bands", f"{y} ~ C(age_band, Treatment('pre1920')) + C(size_band, Treatment('3_5')) + C(owner_size, Treatment('under20')) + rc + subsidized + C(ward)"),
                    ("continuous", f"{y} ~ I((2026-year_built)/10) + log_units + C(owner_size, Treatment('under20')) + rc + subsidized + C(ward)")]:
        m = smf.glm(f, df, family=sm.families.Poisson()).fit(cov_type="HC1")
        for k in m.params.index:
            if k.startswith(("C(ward", "Intercept")): continue
            lo, hi = np.exp(m.conf_int().loc[k])
            out.append(dict(outcome=name, spec=spec, n=int(m.nobs), term=k, irr=round(np.exp(m.params[k]), 2), ci_low=round(lo, 2), ci_high=round(hi, 2), p=round(m.pvalues[k], 4)))
    # raw rates per 10 homes by band
    g = df.groupby("age_band", observed=True).apply(lambda x: pd.Series(dict(buildings=len(x), homes=int(x.units.sum()), per10homes=round(10 * x[y].sum() / x.units.sum(), 2), share_any=round((x[y] > 0).mean(), 2))))
    s = df.groupby("size_band", observed=True).apply(lambda x: pd.Series(dict(buildings=len(x), homes=int(x.units.sum()), per10homes=round(10 * x[y].sum() / x.units.sum(), 2), share_any=round((x[y] > 0).mean(), 2))))
    print("\n==", name, "n=", len(df)); print(g.to_string()); print(s.to_string())
R = pd.DataFrame(out); R.to_csv("out/age_size_regressions_2026-12-12.csv", index=False)
pd.set_option("display.width", 250); print(R.to_string())
