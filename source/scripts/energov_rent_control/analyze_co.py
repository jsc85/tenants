"""Turn the EnerGov certificate-of-occupancy pull into one row per new residential building:
first occupancy date (TCO or CO), final CO date, homes, parcel. Writes data/city/energov_co/co_new_residential.csv.
python3 tools/analyze_co.py"""
import json, os, re
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
D = "data/city/energov_co/"
d = pd.DataFrame([json.loads(l) for l in open(D + "co_cases.jsonl")])
d = d[d.CaseType == "Certificate-CO"].copy()
d["desc"] = d.Description.fillna("").str.replace(r"\s+", " ", regex=True)
BAD = ["Void", "Denied", "Returned Application", "Not Required", "Abandoned", "Fees Due", "In Review", "On Hold", "Zoning Approved", "Fees Paid", "Issued"]
d["st"] = d.CaseStatus.fillna("").str.strip()
d["ok"] = ~d.st.isin(BAD) | d.FinalDate.notna()
WORD = {"SINGLE": 1, "ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "1": 1, "2": 2, "3": 3, "4": 4}
def units(s):
    s = s.upper()
    m = re.findall(r"(\d[\d,]*)\s*(?:-|\s)?\s*(?:NEW\s+)?(?:RESIDENTIAL|RES\.?|RENTAL|DWELLING|APARTMENT|APT|CONDO|CONDOMINIUM|MARKET[- ]RATE|AFFORDABLE|LIVING)?\s*(?:UNITS?|DU'?S?|D\.U\.|APTS?\b|APARTMENTS|RESIDENCES)", s)
    v = [int(x.replace(",", "")) for x in m if x.replace(",", "").isdigit() and int(x.replace(",", "")) < 3000]
    f = re.findall(r"\b(SINGLE|ONE|TWO|THREE|FOUR|[1-4])[- ]FAMILY", s)
    v += [WORD[x] for x in f]
    return max(v) if v else None
d["homes"] = d.desc.map(units)
new = d.desc.str.contains(r"\bNEW\b|NEW CONSTRUCTION|NEWLY CONSTRUCTED|CONSTRUCTION OF", case=False)
alter = d.desc.str.contains(r"ALTERATION|RENOVAT|INTERIOR|FIT[- ]?OUT|ADDITION|CONVERSION|CONVERT", case=False)
d["kind"] = (new & ~alter).map({True: "new", False: "other"})
d.loc[d.desc.str.contains(r"CONVERSION|CONVERT", case=False) & d.homes.notna(), "kind"] = "conversion"
d["date"] = pd.to_datetime(d.FinalDate.fillna(d.IssueDate), errors="coerce").dt.tz_localize(None)
d["tco"] = d.st.str.contains("TCO") | d.desc.str.contains(r"\bTCO\b|TEMPORARY", case=False)
r = d[d.ok & d.kind.isin(["new", "conversion"]) & d.homes.notna() & (d.homes >= 1)]
g = r.groupby("MainParcel").agg(address=("AddressDisplay", "first"), homes=("homes", "max"), kind=("kind", "first"),
                                first_occupancy=("date", "min"), final_co=("date", lambda s: s[r.loc[s.index, "st"].str.startswith("CO")].max()),
                                cases=("CaseNumber", lambda s: " ".join(sorted(s))), desc=("desc", "first")).reset_index()
g["first_year"] = g.first_occupancy.dt.year
g.to_csv(D + "co_new_residential.csv", index=False)
print(len(g), "buildings;", int(g.homes.sum()), "homes")
print(g.groupby("first_year").agg(buildings=("homes", "size"), homes=("homes", "sum"), big=("homes", lambda s: int(s[s >= 50].sum()))).to_string())
