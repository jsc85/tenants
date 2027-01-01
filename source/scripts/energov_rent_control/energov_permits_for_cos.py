"""For each new-residential-building certificate of occupancy found by energov_co_pull.py, pull the parcel's
building permits from EnerGov so the permit-to-occupancy lag can be measured.
python3 tools/energov_permits_for_cos.py  -> data/city/energov_co/parcel_permits.jsonl (appends; skips parcels done)
Reads data/city/energov_co/co_new_residential.csv (written by analyze step) for the parcels to search."""
import json, os, sys, time
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eg_api as eg
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data/city/energov_co")
JL = os.path.join(D, "parcel_permits.jsonl"); DONE = os.path.join(D, "parcel_permits_done.txt")
co = pd.read_csv(os.path.join(D, "co_new_residential.csv"), dtype=str)
co["homes"] = pd.to_numeric(co.homes, errors="coerce")
parcels = [p for p in co[co.homes >= 5].MainParcel.dropna().unique() if p.startswith("0906_")]
mb = os.path.join(D, "model_buildings_2022plus_co.csv")   # model buildings finished 2022+ (20+ homes), for TCO dates
if os.path.exists(mb):
    parcels += ["0906_" + b.replace("-", "_") for b in pd.read_csv(mb, dtype=str).base if "0906_" + b.replace("-", "_") not in parcels]
done = set(open(DONE).read().split()) if os.path.exists(DONE) else set()
out = open(JL, "a")
KEEP = ("Building Subcode", "New Construction", "Demolition", "Construction Permit Application", "TCO", "Building Final", "Certificate-CO")
for i, p in enumerate(parcels, 1):
    if p in done: continue
    n = 0
    for page in range(1, 15):
        b = eg.body(1, p, size=100); b["PageNumber"] = page
        r = eg.post(b); res = (r or {}).get("Result") or {}
        ents = res.get("EntityResults") or []
        for e in ents:
            if e.get("MainParcel") == p and any(k in str(e.get("CaseType")) for k in KEEP):
                e["_parcel"] = p; out.write(json.dumps(e) + "\n"); n += 1
        time.sleep(eg.PAUSE)
        if not ents or page >= (res.get("TotalPages") or 1): break
    out.flush(); open(DONE, "a").write(p + "\n")
    print(f"{i}/{len(parcels)} {p}: {n} permits", flush=True)
out.close()
