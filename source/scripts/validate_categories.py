"""
Validate the Jersey City housing request types used for the SeeClickFix pull.

For each type it checks:
  1. The ID still maps to the expected name (from SeeClickFix's request-type list)
  2. How many PUBLIC reports exist: all time, and since START_DATE
  3. That the newest report returned for that ID really is that type
     (catches a filter that is silently ignored)

Usage:
    python validate_categories.py
Takes about 2 minutes (it stays under the API's 20 requests/minute limit).
Results print to the screen and are saved to category_check.csv.
"""
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://seeclickfix.com/api/v2"
HEADERS = {"User-Agent": "JerseyCityIssuesExport/1.0 (category check)"}
JC_LAT, JC_LNG = 40.7178, -74.0431
START_DATE = "2026-01-01T00:00:00Z"

EXPECTED = {
    "132753": "Rent Control Status Request",
    "34306": "Driveways",
    "34307": "Illegal Apartment(s)",
    "34303": "Housing Repair/Maintenance Concern",
    "97311": "Heat Complaint",
    "98895": "Hot Water Concern",
    "99654": "Broken Elevator",
    "34305": "Tall Weeds/Grass",
    "34310": "Tenant & Landlord Rights issue/Inquiry",
    "40848": "Short-Term Rental complaints/issues(AirBnB, etc)",
    "34311": "Vacant Building/Lot",
    "97080": "Lead-Based Paint Inspection Inquiry",
}
STATUSES = "open,acknowledged,closed,archived"
_last = [0.0]


def get(path, params):
    wait = 3.5 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    for _ in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After", 10)))
                continue
            if e.code == 403:
                body = e.read().decode("utf-8", "replace")[:300]
                raise Blocked(body) from None
            raise
    raise RuntimeError("rate limited repeatedly")


class Blocked(Exception):
    pass


def norm(s):
    return " ".join(str(s or "").lower().split())


def count(type_id, after=None):
    """Return (total public reports, newest report or None). per_page=1 makes pages == total."""
    params = {"place_url": "jersey-city", "status": STATUSES, "per_page": 1}
    if type_id:
        params["request_types"] = type_id
    if after:
        params["after"] = after
    data = get("issues", params)
    pages = (data.get("metadata") or {}).get("pagination", {}).get("pages") or 0
    issues = data.get("issues") or []
    return (pages if issues else 0), (issues[0] if issues else None)


def main():
    print("Checking IDs against SeeClickFix's request-type list...")
    types = get("issues/new", {"lat": JC_LAT, "lng": JC_LNG}).get("request_types", [])
    live = {(t.get("url") or "").rstrip("/").split("/")[-1]: t for t in types}

    # Baseline: total public Jersey City reports, to spot a request_types filter being ignored
    try:
        base_total, _ = count(None)
        print(f"All public Jersey City reports (any type): {base_total:,}\n")
    except Blocked as e:
        print(f"Baseline count was refused (403): {e or 'no details'}")
        print("Skipping the 'filter ignored' check and continuing.\n")
        base_total = float("inf")

    results = []
    hdr = f"{'ID':>7}  {'NAME':<38} {'ALL TIME':>9} {'SINCE 2026':>10}  RESULT"
    print(hdr)
    print("-" * len(hdr))
    for tid, name in EXPECTED.items():
        problems = []
        lt = live.get(tid)
        if not lt:
            problems.append("ID not in current type list")
        elif norm(lt.get("title")) != norm(name):
            problems.append(f"ID is now '{lt.get('title')}'")

        try:
            total, newest = count(tid)
            recent, _ = count(tid, START_DATE) if total else (0, None)
        except Blocked as e:
            print(f"\nSeeClickFix refused the request for {tid} (403 Forbidden): {e or 'no details'}")
            print("This usually means a temporary block after many requests.")
            print("Wait 15-30 minutes, then run this again.")
            break

        if total and total >= base_total:
            problems.append("filter ignored (count = all reports)")
        if newest:
            rt = newest.get("request_type") or {}
            got = rt.get("title") or newest.get("summary")
            if got and norm(got) != norm(name):
                problems.append(f"returned type '{got}'")
        if total == 0:
            problems.append("0 public reports ever (likely private type)")
        elif recent == 0:
            problems.append("none since 2026-01-01")

        status = "OK" if not problems else "; ".join(problems)
        print(f"{tid:>7}  {name[:38]:<38} {total:>9,} {recent:>10,}  {status}")
        results.append({"id": tid, "name": name, "all_time": total,
                        "since_2026": recent,
                        "newest_report": (newest or {}).get("created_at", ""),
                        "result": status})

    if not results:
        return
    with open("category_check.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)
    print("\nSaved category_check.csv")


if __name__ == "__main__":
    main()
