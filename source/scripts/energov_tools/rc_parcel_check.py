"""Targeted EnerGov parcel lookups for the rent-control tab's unclear post-1996 buildings (Nov 24, 2026).
For each lot: every record on the parcel (keyword 0906_<block>_<lot>), kept only if MainParcel matches.
Pauses 1 s between requests; caches; stops at the first error."""
import csv, json, os, sys, time
import energov_client as eg
L = [r for r in csv.DictReader(open("../jc_lot_portfolios.csv", encoding="utf-8"))
     if r["rent_controlled_now"] == "unknown" and r["rent_control_reason"].startswith("Built after 1996")]
os.makedirs("rc_cache", exist_ok=True)
for i, r in enumerate(L, 1):
    b, l = r["lot_id"].split("-", 1); par = f"0906_{b}_{l}"
    fn = f"rc_cache/{par}.json"
    if os.path.exists(fn):
        continue
    recs = []
    for page in range(1, 6):
        try:
            res, tp, _ = eg.search(par, page=page)
        except Exception as e:
            print("STOP", par, e); sys.exit(1)
        keep = [x for x in res if (x.get("MainParcel") or "") == par]
        recs += keep
        time.sleep(1)
        if page >= (tp or 1) or not keep:
            break
    json.dump({"lot_id": r["lot_id"], "address": r["address"], "records": recs}, open(fn, "w"))
    print(i, r["lot_id"], r["address"][:24], len(recs))
