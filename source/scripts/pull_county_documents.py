"""Save a SHORT, targeted list of recorded documents from the county register as PDFs, the way the site's own viewer loads
them (StartImageRetrieval, then DocumentPdfAllPages). One request every 5-8 seconds, cached, stops at the first error.
Usage: python pull_county_documents.py LIST.csv OUTDIR     (LIST has book_page and transaction_item_id)"""
import csv, os, random, sys, time
src = open("pull_county_index.py", encoding="utf-8").read(); ns = {}; _a = sys.argv[:]; sys.argv = ["x"]; exec(src[:src.index("def search(")], ns); sys.argv = _a
B = "https://acclaim.hcnj.us/AcclaimWeb"; rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))); out = sys.argv[2]; s = None
for i, r in enumerate(rows, 1):
    p = f"{out}/{r['book_page'].replace('/', '-')}.pdf"
    if os.path.exists(p): continue
    if s is None: s = ns["session"]()
    t = r["transaction_item_id"]
    for u in (f"/details/documentdetails/{t}", f"/Image/StartImageRetrieval/{t}/0", f"/Image/DocumentPdfAllPages/{t}"):
        time.sleep(random.uniform(5, 8)); q = s.get(B + u, timeout=180)
        if q.status_code != 200: sys.exit(f"STOP {r['book_page']} {u}: {q.status_code}")
    if q.content[:4] != b"%PDF": sys.exit(f"STOP {r['book_page']}: not a PDF ({q.headers.get('content-type')}, {q.content[:80]!r})")
    open(p, "wb").write(q.content); print(f"[{i}/{len(rows)}] {r['book_page']} {len(q.content):,} bytes", flush=True)
