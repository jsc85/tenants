"""Pull every certificate-of-occupancy case (CO-YYYY-NNNNNN) from Jersey City's EnerGov portal, year by year.
python3 tools/energov_co_pull.py 2019 2026  -> data/city/energov_co/co_cases.jsonl (appends; skips years done)
The keyword search is fuzzy and sorted by relevance, so CO cases for the year come first; paging stops once a page
has none. A second pass looks up any numbers missing from the sequence by exact match."""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eg_api as eg
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data/city/energov_co"); os.makedirs(OUT, exist_ok=True)
JL = os.path.join(OUT, "co_cases.jsonl"); DONE = os.path.join(OUT, "co_years_done.txt")
y0, y1 = int(sys.argv[1]), int(sys.argv[2])
done = set(open(DONE).read().split()) if os.path.exists(DONE) else set()
have = {}
if os.path.exists(JL):
    for line in open(JL):
        e = json.loads(line); have[e["CaseNumber"]] = e
out = open(JL, "a")
def add(e):
    if e.get("CaseNumber") and e["CaseNumber"] not in have:
        have[e["CaseNumber"]] = e; out.write(json.dumps(e) + "\n")
for y in range(y0, y1 + 1):
    if str(y) in done: continue
    pre = f"CO-{y}-"; n0 = sum(k.startswith(pre) for k in have)
    for page in range(1, 60):
        b = eg.body(1, pre, size=100); b["PageNumber"] = page
        r = eg.post(b); ents = ((r or {}).get("Result") or {}).get("EntityResults") or []
        hit = [e for e in ents if str(e.get("CaseNumber", "")).startswith(pre)]
        for e in hit: add(e)
        time.sleep(eg.PAUSE)
        if not hit: break
    nums = sorted(int(k.split("-")[2]) for k in have if k.startswith(pre))
    miss = [n for n in range(1, (max(nums) if nums else 0) + 1) if n not in set(nums)]
    found_gap = 0
    for i, n in enumerate(miss):
        if i >= 10 and not found_gap: break   # gaps are usually numbers the portal doesn't show; stop if a sample finds none
        b = eg.body(1, f"{pre}{n:06d}", exact=True, size=10); r = eg.post(b)
        for e in ((r or {}).get("Result") or {}).get("EntityResults") or []:
            if e.get("CaseNumber") == f"{pre}{n:06d}": add(e); found_gap += 1
        time.sleep(eg.PAUSE)
    # past the highest number found
    n, gaps = (max(nums) if nums else 0) + 1, 0
    while gaps < 8:
        b = eg.body(1, f"{pre}{n:06d}", exact=True, size=10); r = eg.post(b)
        ok = [e for e in ((r or {}).get("Result") or {}).get("EntityResults") or [] if e.get("CaseNumber") == f"{pre}{n:06d}"]
        for e in ok: add(e)
        gaps = 0 if ok else gaps + 1; n += 1; time.sleep(eg.PAUSE)
    out.flush(); open(DONE, "a").write(f"{y}\n")
    print(y, "CO cases:", sum(k.startswith(pre) for k in have) - n0, "new;", sum(k.startswith(pre) for k in have), "total; gaps checked", len(miss), flush=True)
out.close()
