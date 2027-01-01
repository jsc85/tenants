"""
Pull Jersey City SeeClickFix issues into a CSV.

Step 1 - see which report types exist (and their IDs):
    python3 pull_jersey_city_seeclickfix.py --list-types

Step 2 - pull only the types you want:
    python3 pull_jersey_city_seeclickfix.py --request-types 1234,5678 --after 2026-01-01

Or pull by type names listed in a text file (one per line):
    python3 pull_jersey_city_seeclickfix.py --types-file housing_types.txt --out jc_housing.csv

If you don't pass --after / --before, the script asks for them (Enter skips).

Other options: --status open,acknowledged   --search pothole   --before 2026-10-01
               --dump-sample   (saves one raw issue as JSON so you can see every field)

Needs only Python 3 (no extra packages). Data is licensed CC BY-NC-SA;
attribute to seeclickfix.com. API limit is 20 requests/minute.
"""
import argparse
import csv
import datetime
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://seeclickfix.com/api/v2"
HEADERS = {"User-Agent": "JerseyCityIssuesExport/1.0 (personal research)"}
JC_LAT, JC_LNG = 40.7178, -74.0431  # Jersey City Hall, used to look up request types

FIELDS = [
    "id", "status", "request_type_id", "request_type", "summary", "description",
    "address", "lat", "lng", "created_at", "acknowledged_at", "closed_at",
    "reopened_at", "updated_at", "rating", "html_url",
]


def fetch(path, params):
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429:  # rate limited: wait as instructed, then retry
                wait = int(e.headers.get("Retry-After", 10))
                print(f"Rate limited, waiting {wait}s...")
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("Gave up after repeated rate limiting")


def get_types():
    data = fetch("issues/new", {"lat": JC_LAT, "lng": JC_LNG})
    types = data.get("request_types", [])
    for t in types:
        t["_id"] = (t.get("url") or "").rstrip("/").split("/")[-1]
    return types


def norm(s):
    return " ".join(str(s or "").lower().split())


def ids_from_names(path):
    with open(path, encoding="utf-8") as f:
        wanted = [line.strip() for line in f if line.strip()]
    types = get_types()
    by_title = {}
    for t in types:
        by_title.setdefault(norm(t.get("title")), []).append(t)
    ids, missing = [], []
    for name in wanted:
        matches = by_title.get(norm(name))
        if not matches:
            missing.append(name)
            continue
        for t in matches:
            print(f"  matched: {t.get('title')}  ->  ID {t['_id']}  ({t.get('organization')})")
            ids.append(t["_id"])
    if missing:
        print("\nCould not find these titles (check spelling against --list-types):")
        for m in missing:
            print(f"  - {m}")
        raise SystemExit(1)
    return ",".join(ids)


def list_types():
    types = get_types()
    print(f"{'ID':>8}  {'ORGANIZATION':<35}  TITLE")
    for t in types:
        type_id = t["_id"]
        print(f"{type_id:>8}  {str(t.get('organization', ''))[:35]:<35}  {t.get('title', '')}")
    with open("jersey_city_request_types.json", "w", encoding="utf-8") as f:
        json.dump(types, f, indent=2)
    print(f"\n{len(types)} types. Full details saved to jersey_city_request_types.json")


def ask_date(prompt):
    while True:
        val = input(prompt).strip()
        if not val:
            return None
        try:
            datetime.date.fromisoformat(val)
            return val
        except ValueError:
            print("  Please use YYYY-MM-DD, e.g. 2025-01-01")


def row_from(issue):
    row = {f: issue.get(f) for f in FIELDS}
    rt = issue.get("request_type") or {}
    row["request_type_id"] = rt.get("id")
    row["request_type"] = rt.get("title")
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-types", action="store_true", help="print request types and exit")
    ap.add_argument("--dump-sample", action="store_true", help="save one raw issue to sample_issue.json and exit")
    ap.add_argument("--place", default="jersey-city")
    ap.add_argument("--request-types", help="comma-separated request type IDs")
    ap.add_argument("--types-file", help="text file of request type titles, one per line")
    ap.add_argument("--status", default="open,acknowledged,closed,archived")
    ap.add_argument("--after", help="date, e.g. 2026-01-01")
    ap.add_argument("--before", help="date, e.g. 2026-10-01")
    ap.add_argument("--search", help="keyword, e.g. pothole")
    ap.add_argument("--out", default="jersey_city_issues.csv")
    args = ap.parse_args()

    if args.list_types:
        return list_types()

    # Ask for any date not given as a flag (press Enter to skip).
    if sys.stdin.isatty():
        args.after = args.after or ask_date("Only reports created ON or AFTER (YYYY-MM-DD, Enter = no limit): ")
        args.before = args.before or ask_date("Only reports created BEFORE (YYYY-MM-DD, Enter = no limit): ")

    params = {"place_url": args.place, "status": args.status, "per_page": 100}
    if args.types_file:
        print(f"Looking up IDs for the titles in {args.types_file}...")
        params["request_types"] = ids_from_names(args.types_file)
        _last_call[0] = time.time()
    elif args.request_types:
        params["request_types"] = args.request_types
    if args.search:
        params["search"] = args.search
    start = parse_date(args.after) if args.after else EARLIEST
    end = parse_date(args.before) if args.before else (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))

    if args.dump_sample:
        data = polite_fetch({**params, "after": iso(start), "before": iso(end),
                             "per_page": 1, "details": "true"})
        with open("sample_issue.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        print("Saved sample_issue.json - open it to see every available field.")
        return

    # Rows are written as they arrive, so an interruption keeps everything so far.
    seen = set()
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        try:
            pull_window(start, end, params, writer, f, seen)
        except KeyboardInterrupt:
            print("\nStopped by you.")
        except Exception as e:
            print(f"\nStopped on an error: {e}")
            print("Everything collected up to this point has been saved.")
    print(f"Saved {len(seen)} issues to {args.out}")


# --- Windowed pulling -------------------------------------------------------
# SeeClickFix refuses to page past ~2,500 results for one query (page 26 at
# 100/page returns 400 Bad Request). So when a date range has more than that,
# split it in half by time and pull each half separately.

EARLIEST = datetime.datetime(2008, 1, 1, tzinfo=datetime.timezone.utc)  # SeeClickFix launched 2008
MAX_PAGES = 25
_last_call = [0.0]


def parse_date(val):
    if "T" in val:
        return datetime.datetime.fromisoformat(val.replace("Z", "+00:00"))
    d = datetime.date.fromisoformat(val)
    return datetime.datetime(d.year, d.month, d.day, tzinfo=datetime.timezone.utc)


def iso(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def polite_fetch(params):
    wait = 3.5 - (time.time() - _last_call[0])  # stay under 20 requests/minute
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()
    return fetch("issues", params)


def pull_window(a, b, base, writer, f, seen):
    label = f"{a:%Y-%m-%d} to {b:%Y-%m-%d}"
    params = {**base, "after": iso(a), "before": iso(b), "page": 1}
    data = polite_fetch(params)
    pages = (data.get("metadata") or {}).get("pagination", {}).get("pages") or 1

    if pages > MAX_PAGES and (b - a) > datetime.timedelta(hours=1):
        mid = a + (b - a) / 2
        print(f"[{label}] {pages} pages is over the {MAX_PAGES}-page limit; splitting in half")
        pull_window(a, mid, base, writer, f, seen)
        pull_window(mid, b, base, writer, f, seen)
        return
    if pages > MAX_PAGES:
        print(f"[{label}] warning: still over {MAX_PAGES} pages in a 1-hour window; some may be missed")

    page = 1
    while True:
        issues = data.get("issues", [])
        new = 0
        for issue in issues:
            if issue.get("id") in seen:
                continue
            seen.add(issue.get("id"))
            writer.writerow(row_from(issue))
            new += 1
        f.flush()
        print(f"[{label}] page {page}/{pages}: {new} new (total {len(seen)})")
        if not issues or page >= min(pages, MAX_PAGES):
            break
        page += 1
        data = polite_fetch({**params, "page": page})


if __name__ == "__main__":
    main()
