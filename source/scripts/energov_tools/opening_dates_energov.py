#!/usr/bin/env python3
"""Opening-date lookups on Jersey City's public EnerGov portal for buildings with no year built (Nov 25, 2026).

Run on your own computer, from this folder (needs only Python 3, no packages):
    python3 opening_dates_energov.py            (Windows: py opening_dates_energov.py)

For each lot in opening_dates_targets.csv it runs one parcel search (keyword 0906_<block>_<lot>), the same
public search the portal's web page uses, no login, and keeps only records whose main parcel is that lot.
Polite: identifies itself (energov_client.py), pauses 2-4 seconds between requests, caches every answer in
opening_dates_cache/ (a re-run skips lots already done), and stops at the first error.

Writes opening_dates_energov_results.csv, one row per lot:
  records                 how many records the portal holds for the parcel
  earliest_record         date of the oldest record of any kind (the building existed, or work began, by then)
  new_building_signs      footing / foundation inspections or a new-construction permit, with the earliest date
  certificates            certificate-of-occupancy records, with the earliest date
  record_types            the record types found, with counts
Upload opening_dates_energov_results.csv when it says Done (the cache folder is not needed).
"""
import collections, csv, json, os, random, sys, time
import energov_client as eg

TARGETS, CACHE, OUT = "opening_dates_targets.csv", "opening_dates_cache", "opening_dates_energov_results.csv"


def d(x):
    return (x or "")[:10]


def first_date(r):
    return min([d(r.get(k)) for k in ("ApplyDate", "IssueDate", "RequestDate", "ScheduleDate", "FinalDate", "CompleteDate") if r.get(k)] or [""])


def main():
    os.makedirs(CACHE, exist_ok=True)
    T = list(csv.DictReader(open(TARGETS, encoding="utf-8")))
    print(f"{len(T)} lots")
    for i, t in enumerate(T, 1):
        b, l = t["lot_id"].split("-", 1)
        par = f"0906_{b}_{l}"
        fn = os.path.join(CACHE, par + ".json")
        if os.path.exists(fn):
            continue
        recs = []
        for page in range(1, 11):
            try:
                res, pages, _ = eg.search(par, page=page)
            except Exception as e:
                print("STOP:", par, e)
                sys.exit(1)
            keep = [x for x in res if (x.get("MainParcel") or "") == par]
            recs += keep
            time.sleep(random.uniform(2, 4))
            if page >= (pages or 1) or not keep:
                break
        json.dump({"lot_id": t["lot_id"], "address": t["address"], "records": recs}, open(fn, "w"))
        print(f"[{i}/{len(T)}] {t['lot_id']} {t['address'][:28]}: {len(recs)} records")

    cols = ["lot_id", "address", "homes", "plan_area", "why", "records", "earliest_record", "new_building_signs",
            "new_building_earliest", "certificates", "certificate_earliest", "record_types"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for t in T:
            b, l = t["lot_id"].split("-", 1)
            fn = os.path.join(CACHE, f"0906_{b}_{l}.json")
            if not os.path.exists(fn):
                continue
            recs = json.load(open(fn))["records"]
            types = collections.Counter(r.get("CaseType") or "" for r in recs)
            nb = [r for r in recs if (r.get("CaseType") or "") in ("Footing", "Foundation")
                  or "New Construction" in (r.get("CaseType") or "")]
            co = [r for r in recs if "Certificate-CO" in (r.get("CaseType") or "")
                  or "Certificate of Occupancy" in (r.get("CaseType") or "")]
            dates = [first_date(r) for r in recs if first_date(r)]
            w.writerow(dict(lot_id=t["lot_id"], address=t["address"], homes=t["homes"], plan_area=t["plan_area"], why=t["why"],
                            records=len(recs), earliest_record=min(dates) if dates else "",
                            new_building_signs=len(nb), new_building_earliest=min([first_date(r) for r in nb if first_date(r)] or [""]),
                            certificates=len(co), certificate_earliest=min([first_date(r) for r in co if first_date(r)] or [""]),
                            record_types="; ".join(f"{k} {v}" for k, v in types.most_common())))
    print("Done. Upload", OUT)


if __name__ == "__main__":
    main()
