"""
Download the DCA inspection-report PDFs for Jersey City's licensed rooming / boarding houses and shelters.

These are public files that DCA links from its Licensed Facilities list (RBHS_Facility_List). The script fetches only
the PDFs named in licensed_facilities_jc.csv (28 files), one every few seconds, skips files it already has, and stops
at the first error instead of retrying. At the end it zips the folder so you can attach one file.

Usage:   python download_dca_inspection_reports.py [licensed_facilities_jc.csv] [output_folder]
Needs:   Python 3 only (no extra packages)
"""
import csv, os, sys, time, urllib.error, urllib.request, zipfile

SRC = sys.argv[1] if len(sys.argv) > 1 else "licensed_facilities_jc.csv"
OUT = sys.argv[2] if len(sys.argv) > 2 else "dca_inspection_reports"
DELAY = 4          # seconds between downloads
HEADERS = {"User-Agent": "JC tenant research - DCA inspection report download (28 public PDFs)"}

os.makedirs(OUT, exist_ok=True)
rows = [r for r in csv.DictReader(open(SRC, encoding="utf-8")) if r.get("inspection_report_pdf")]
print(f"{len(rows)} reports listed in {SRC}")

done = 0
missing = []
for i, r in enumerate(rows, 1):
    url = r["inspection_report_pdf"].strip()
    name = f'{r["facility_id"]}.pdf'
    path = os.path.join(OUT, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        print(f"[{i}/{len(rows)}] have {name}")
        continue
    # The list's links use /dca/divisions/codes/...; DCA has also moved pages to /dca/codes/... - try both on a 404.
    candidates = [url]
    for old, new in (("/dca/divisions/codes/", "/dca/codes/"), ("/dca/codes/", "/dca/divisions/codes/")):
        if old in url:
            candidates.append(url.replace(old, new))
    data, err = None, None
    for u in candidates:
        try:
            req = urllib.request.Request(u, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            if body.startswith(b"%PDF"):
                data = body
                break
            err = "response was not a PDF"
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code} at {u}"
            if e.code != 404:
                break                                          # anything other than "not found": stop, don't push
        except Exception as e:
            err = str(e)
            break
        time.sleep(1)
    if data is None:
        if err and "HTTP 404" in err:
            missing.append((name, url))
            print(f"[{i}/{len(rows)}] not found: {name} ({r['facility_name']})")
            time.sleep(DELAY)
            continue
        print(f"[{i}/{len(rows)}] stopped at {name}: {err}")
        print("Stopping here. Files downloaded so far are kept; run again later to continue.")
        break
    with open(path, "wb") as f:
        f.write(data)
    done += 1
    print(f'[{i}/{len(rows)}] saved {name}  ({r["facility_name"]}, {len(data) // 1024} KB)')
    time.sleep(DELAY)

if missing:
    with open(os.path.join(OUT, "not_found.txt"), "w") as f:
        f.writelines(f"{n}\t{u}\n" for n, u in missing)
    print(f"{len(missing)} report(s) not found at either address - listed in {OUT}/not_found.txt")
zpath = OUT.rstrip("/\\") + ".zip"
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for fn in sorted(os.listdir(OUT)):
        if fn.endswith(".pdf") or fn == "not_found.txt":
            z.write(os.path.join(OUT, fn), fn)
print(f"downloaded {done} new file(s); zip ready: {zpath}  (attach this)")
