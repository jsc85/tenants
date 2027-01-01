#!/usr/bin/env python3
"""
Fetch public SeeClickFix issues for Jersey City with details=true,
while respecting SeeClickFix API v2 rate limits, headers, and pagination rules.

Outputs a 22-column flattened CSV (including comment/vote/reporter/Q&A fields)
by default (use --no-extra-columns for the 16-column seeclickfix 101826.csv template).
Use --from-json to convert an existing JSON file to CSV without making API calls.

Automatically handles SeeClickFix's 25-page-per-query limit by advancing the
`before` timestamp window, and saves any fetched issues even if interrupted.

Docs: https://dev.seeclickfix.com/ and https://dev.seeclickfix.com/v2/issues/
License: Public data is CC BY-NC-SA 3.0 US (attribute seeclickfix.com).
         For bulk/large-scale reuse, contact seeclickfix@civicplus.help first.
"""

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://seeclickfix.com/api/v2/issues"

# Required by SeeClickFix API v2: replace with your own app/contact info.
USER_AGENT = "JerseyCityIssuesAnalysis/1.0 (contact: your-email@example.com)"

# Default Housing & Rent Control request type IDs (97311 = Heat Complaint).
DEFAULT_REQUEST_TYPES = (
    "132753,34307,34303,97311,98895,99654,34310,40848,97080,103880,41337,111831,34299,111732"
)

# SeeClickFix allows up to 20 requests/minute. 3.5s between requests (~17 req/min)
# leaves a safe buffer to avoid hitting 429 Too Many Requests.
MIN_DELAY_SECONDS = 3.5

# When details=true, SeeClickFix caps per_page at 20 and page at 25.
MAX_PER_PAGE_WITH_DETAILS = 20
MAX_API_PAGE = 25


def fetch_page(
    params: dict,
    user_agent: str,
    max_retries: int = 3,
) -> dict:
    query = urllib.parse.urlencode(params)
    url = f"{BASE_URL}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json",
        },
        method="GET",
    )

    for attempt in range(1, max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                raise RuntimeError(
                    "HTTP 403 Forbidden: stopping immediately to avoid blacklisting. "
                    "Check your User-Agent or contact seeclickfix@civicplus.help."
                ) from exc
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After")
                wait_seconds = (
                    int(retry_after) + 2
                    if retry_after and retry_after.isdigit()
                    else 15 * attempt
                )
                if attempt == max_retries:
                    raise RuntimeError(
                        f"HTTP 429 Too Many Requests after {max_retries} attempts."
                    ) from exc
                print(
                    f"Rate limited (429). Waiting {wait_seconds}s before retry {attempt}/{max_retries}...",
                    file=sys.stderr,
                )
                time.sleep(wait_seconds)
                continue
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} error for {url}: {body}") from exc
        except urllib.error.URLError as exc:
            if attempt == max_retries:
                raise RuntimeError(f"Network error for {url}: {exc}") from exc
            wait_seconds = 5 * attempt
            print(
                f"Network error ({exc.reason}). Retrying in {wait_seconds}s...",
                file=sys.stderr,
            )
            time.sleep(wait_seconds)

    raise RuntimeError("Unexpected retry loop exit.")


def flatten_issue(issue: dict, extra_columns: bool = True) -> dict:
    request_type = issue.get("request_type") or {}

    row = {
        "id": issue.get("id"),
        "status": issue.get("status"),
        "request_type_id": request_type.get("id"),
        "request_type": request_type.get("title"),
        "summary": issue.get("summary"),
        "description": (issue.get("description") or "").replace("\n", " ").strip(),
        "address": issue.get("address"),
        "lat": issue.get("lat"),
        "lng": issue.get("lng"),
        "created_at": issue.get("created_at"),
        "acknowledged_at": issue.get("acknowledged_at"),
        "closed_at": issue.get("closed_at"),
        "reopened_at": issue.get("reopened_at"),
        "updated_at": issue.get("updated_at"),
        "rating": issue.get("rating"),
        "html_url": issue.get("html_url"),
    }

    if extra_columns:
        comments = issue.get("comments") or []
        questions = issue.get("questions") or []
        reporter = issue.get("reporter") or {}

        comments_text = " | ".join(
            f"[{c.get('created_at', '')}] {(c.get('commenter') or {}).get('name', 'Unknown')}: "
            f"{(c.get('comment') or '').replace(chr(10), ' ').strip()}"
            for c in comments
        )
        questions_text = " | ".join(
            f"{q.get('question', '')}: {q.get('answer', '')}"
            for q in questions
        )
        row.update(
            {
                "comment_count": issue.get("comment_count", len(comments)),
                "vote_count": issue.get("vote_count"),
                "reporter_name": reporter.get("name"),
                "reporter_role": reporter.get("role"),
                "questions": questions_text,
                "comments": comments_text,
            }
        )

    return row


def save_outputs(
    issues: list[dict],
    out_json: str,
    out_csv: str,
    extra_columns: bool,
    save_json: bool = True,
) -> None:
    if not issues:
        print("No issues collected to save.")
        return

    if save_json and out_json:
        json_path = Path(out_json)
        json_path.write_text(json.dumps(issues, indent=2), encoding="utf-8")
        print(f"Saved {len(issues)} issues to {json_path}")

    if out_csv:
        csv_path = Path(out_csv)
        rows = [flatten_issue(issue, extra_columns=extra_columns) for issue in issues]
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Saved flattened CSV ({len(rows)} rows) to {csv_path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely fetch Jersey City SeeClickFix issues matching the standard CSV template."
    )
    parser.add_argument(
        "--from-json",
        default=None,
        help="Convert an existing local JSON file to CSV without making API calls.",
    )
    parser.add_argument(
        "--place-url",
        default="jersey-city",
        help="SeeClickFix place_url slug (default: jersey-city).",
    )
    parser.add_argument(
        "--request-types",
        default=DEFAULT_REQUEST_TYPES,
        help="Comma-separated request type IDs (pass '' to fetch all types).",
    )
    parser.add_argument(
        "--search",
        default=None,
        help="Optional keyword search filter (e.g. 'heat').",
    )
    parser.add_argument(
        "--status",
        default="open,acknowledged,closed,archived",
        help="Comma-separated statuses: open, acknowledged, closed, archived.",
    )
    parser.add_argument(
        "--after",
        default=None,
        help="ISO 8601 start timestamp (e.g. 2026-10-01T00:00:00Z).",
    )
    parser.add_argument(
        "--before",
        default=None,
        help="ISO 8601 end timestamp (e.g. 2026-11-18T00:00:00Z).",
    )
    parser.add_argument(
        "--start-page",
        type=int,
        default=1,
        help="First page number to fetch (default: 1, max 25 per window).",
    )
    parser.add_argument(
        "--end-page",
        type=int,
        default=None,
        help="Last page number to fetch (overrides --max-pages if set).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=5,
        help="Maximum pages to fetch (20 issues/page). Automatically windows by date beyond page 25. Default: 5.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=MIN_DELAY_SECONDS,
        help=f"Seconds to sleep between requests (minimum {MIN_DELAY_SECONDS}s).",
    )
    parser.add_argument(
        "--user-agent",
        default=USER_AGENT,
        help="Custom User-Agent header with identifying contact info.",
    )
    parser.add_argument(
        "--no-extra-columns",
        action="store_true",
        help="Omit comment_count, vote_count, reporter_name, reporter_role, questions, and comments (16-column template).",
    )
    parser.add_argument(
        "--out-json",
        default="jersey_city_issues_detailed.json",
        help="Output JSON file path.",
    )
    parser.add_argument(
        "--out-csv",
        default="jersey_city_issues_detailed.csv",
        help="Output flattened CSV file path (set to '' to skip CSV).",
    )
    args = parser.parse_args()

    extra_columns = not args.no_extra_columns

    if args.from_json:
        src_path = Path(args.from_json)
        raw = json.loads(src_path.read_text(encoding="utf-8"))
        all_issues = raw if isinstance(raw, list) else raw.get("issues", [])
        print(f"Loaded {len(all_issues)} issues from {src_path}")
        save_outputs(
            all_issues,
            out_json=args.out_json,
            out_csv=args.out_csv,
            extra_columns=extra_columns,
            save_json=False,
        )
        return 0

    delay = max(args.delay, MIN_DELAY_SECONDS)
    all_issues: list[dict] = []
    seen_ids: set = set()

    total_pages_target = (
        max(1, args.end_page - args.start_page + 1)
        if args.end_page is not None
        else max(1, args.max_pages)
    )
    current_before = args.before
    api_page = min(max(1, args.start_page), MAX_API_PAGE)
    pages_fetched = 0

    try:
        while pages_fetched < total_pages_target:
            params = {
                "place_url": args.place_url,
                "details": "true",
                "per_page": MAX_PER_PAGE_WITH_DETAILS,
                "page": api_page,
                "status": args.status,
            }
            if args.request_types:
                params["request_types"] = args.request_types
            if args.search:
                params["search"] = args.search
            if args.after:
                params["after"] = args.after
            if current_before:
                params["before"] = current_before

            pages_fetched += 1
            print(
                f"Fetching batch {pages_fetched}/{total_pages_target} "
                f"(API page {api_page}, before={current_before or 'now'})..."
            )
            data = fetch_page(params=params, user_agent=args.user_agent)
            issues = data.get("issues") or []

            new_issues = []
            for iss in issues:
                iid = iss.get("id")
                if iid not in seen_ids:
                    seen_ids.add(iid)
                    new_issues.append(iss)
            all_issues.extend(new_issues)

            pagination = (data.get("metadata") or {}).get("pagination") or {}
            next_page = pagination.get("next_page")
            print(
                f"  Retrieved {len(issues)} issues ({len(new_issues)} new; total so far: {len(all_issues)})."
            )

            if not next_page or not issues:
                print("Reached last available page.")
                break

            if api_page >= MAX_API_PAGE:
                oldest_created = min(
                    (iss.get("created_at") for iss in issues if iss.get("created_at")),
                    default=None,
                )
                if not oldest_created or oldest_created == current_before:
                    print("Cannot advance date window further; stopping.")
                    break
                print(
                    f"Hit SeeClickFix 25-page API cap; advancing window to before={oldest_created} (page 1)."
                )
                current_before = oldest_created
                api_page = 1
            else:
                api_page += 1

            if pages_fetched < total_pages_target:
                time.sleep(delay)
    finally:
        save_outputs(
            all_issues,
            out_json=args.out_json,
            out_csv=args.out_csv,
            extra_columns=extra_columns,
            save_json=True,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())