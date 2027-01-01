#!/usr/bin/env python3
"""
Filter a SeeClickFix CSV to rows mentioning `Code Compliance` in `comments`,
and add status/workflow flags:
  - assigned_to_code_compliance   : True if comments show an assignment to
                                    Office of Code Compliance / Code Compliance Inspector/Supervisor.
  - city_comment_after_assignment : True if a substantive city/inspector comment
                                    appears after that assignment.
  - is_acknowledged               : True if acknowledged_at is set, status is Acknowledged,
                                    or comments log an acknowledgment.
  - is_closed                     : True if closed_at is set, status is Closed,
                                    or comments log a closure.
"""

import argparse
import csv
import re
from collections import Counter
from pathlib import Path

CITY_ROLES_RE = re.compile(
    r"^(?:Jersey City, NJ|Code Compliance[^:]*|RRC[^:]*|Construction Code Official[^:]*|"
    r"Zoning[^:]*|Engineering[^:]*|JCMUA[^:]*|Division of [^:]+)$",
    flags=re.IGNORECASE,
)


def parse_comments(raw: str) -> list[tuple[str, str, str]]:
    parts = [p.strip() for p in (raw or "").split(" | ") if p.strip()]
    parsed = []
    for p in parts:
        m = re.match(r"^\[([^\]]+)\]\s*([^:]+):\s*(.*)$", p)
        if m:
            parsed.append((m.group(1).strip(), m.group(2).strip(), m.group(3).strip()))
        else:
            parsed.append(("", "", p))
    return parsed


def analyze_row(row: dict) -> tuple[bool, bool, bool, bool]:
    raw = row.get("comments") or ""
    parsed = parse_comments(raw)

    first_assign_idx = None
    for idx, (_ts, _author, body) in enumerate(parsed):
        if re.search(r"assigned this issue to .*code compliance", body, flags=re.IGNORECASE):
            first_assign_idx = idx
            break

    assigned = first_assign_idx is not None
    city_after = False
    if assigned:
        for _ts, author, body in parsed[first_assign_idx + 1 :]:
            if not body:
                continue
            if re.search(r"assigned this issue to ", body, flags=re.IGNORECASE):
                continue
            if body.strip().lower() in {"acknowledged", "closed", "reopened"}:
                continue
            if (
                CITY_ROLES_RE.match(author)
                or "office of code compliance" in body.lower()
                or "thank you for reporting an issue to the city of jersey city" in body.lower()
            ):
                city_after = True
                break

    status_lower = (row.get("status") or "").strip().lower()
    ack_at = (row.get("acknowledged_at") or "").strip()
    closed_at = (row.get("closed_at") or "").strip()

    is_acknowledged = bool(
        ack_at
        or status_lower == "acknowledged"
        or any(body.strip().lower() == "acknowledged" for _ts, _a, body in parsed)
    )
    is_closed = bool(
        closed_at
        or status_lower == "closed"
        or any(body.strip().lower() == "closed" for _ts, _a, body in parsed)
    )

    return assigned, city_after, is_acknowledged, is_closed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract Code Compliance rows with assignment, follow-up, acknowledged, and closed flags."
    )
    parser.add_argument("input_csv", help="Path to input SeeClickFix CSV file.")
    parser.add_argument(
        "--out-csv",
        default=None,
        help="Path to output CSV (default: <input>_code_compliance.csv).",
    )
    args = parser.parse_args()

    in_path = Path(args.input_csv)
    out_path = (
        Path(args.out_csv)
        if args.out_csv
        else in_path.with_name(f"{in_path.stem}_code_compliance.csv")
    )

    with in_path.open("r", newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    new_cols = [
        "assigned_to_code_compliance",
        "city_comment_after_assignment",
        "is_acknowledged",
        "is_closed",
    ]
    out_fields = fieldnames + [c for c in new_cols if c not in fieldnames]

    out_rows = []
    counts = Counter()
    ack_count = 0
    closed_count = 0

    for r in rows:
        raw = r.get("comments") or ""
        if "code compliance" not in raw.lower():
            continue

        assigned, city_after, is_ack, is_closed = analyze_row(r)
        r_out = dict(r)
        r_out["assigned_to_code_compliance"] = str(assigned)
        r_out["city_comment_after_assignment"] = str(city_after)
        r_out["is_acknowledged"] = str(is_ack)
        r_out["is_closed"] = str(is_closed)
        out_rows.append(r_out)

        counts[(assigned, city_after)] += 1
        if is_ack:
            ack_count += 1
        if is_closed:
            closed_count += 1

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"Wrote {len(out_rows)} Code Compliance rows -> {out_path}")
    for (a, c), n in sorted(counts.items()):
        print(f"  assigned={str(a):5s} | city_comment_after={str(c):5s} : {n}")
    print(f"  is_acknowledged=True : {ack_count}")
    print(f"  is_closed=True       : {closed_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())