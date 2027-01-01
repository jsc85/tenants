#!/usr/bin/env bash
# Rebuild everything in order, then back up.
# Usage: ./run_all.sh [--subsidy] [DATE]   (DATE for lot facts, default today)
# Stops at the first error. Inputs are read from this folder; see use-case-2-housing-violations.md.
set -euo pipefail
cd "$(dirname "$0")"
G=${G:-raw/lots.geojson}
H=${H:-"raw/Hudson 26 RE.txt"}          # county tax list
SUB=0; [[ "${1:-}" == "--subsidy" ]] && { SUB=1; shift; }
DATE=${1:-$(date +%F)}
for f in "$G" "$H" jc_housing.csv ward_map.kml jc_mailing_addresses.csv; do [[ -f "$f" ]] || { echo "missing input: $f"; exit 1; }; done
step(){ echo "== $*"; "$@"; }
step python3 apply_registry_corrections.py
step python3 make_build_decades.py                 # build decade for lots with no year (state sales file)
step python3 make_opening_dates.py              # Dec 13: complaints before a new building opened are unlinked
step python3 dca_portal_summary.py
step python3 city_code_cases_summary.py
step python3 build_reports.py jc_housing.csv "$G" ward_map.kml "$H"
(( SUB )) && step python3 subsidy_by_lot.py
step python3 build_portfolios.py "$G" jc_mailing_addresses.csv jc_housing_reports_with_lots.csv
step python3 make_opening_dates.py              # again: a build year added above can give a building its opening date
step python3 city_code_cases_summary.py
step python3 build_reports.py jc_housing.csv "$G" ward_map.kml "$H"
step python3 rank_portfolios.py
step python3 make_ownership_evidence.py
step python3 build_map.py "$G"
step python3 build_vacant_map.py "$G"          # also finds land assemblages (find_assemblages.py)
step python3 bhi_unregistered_review.py
step python3 make_lot_facts.py "$DATE"
step python3 build_cheap_sales.py
step python3 build_monticello_list.py "$G"
step ./backup.sh
echo "done: $(date +%T). Map: jc_housing_map.html (publish it to the artifact separately)."
