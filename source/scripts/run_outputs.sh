#!/usr/bin/env bash
# Run after run_all.sh: writes the tables and single-file maps other people use, checks the public files,
# copies everything that changed into the handover and source-data folders, rebuilds the zips and backs up.
# Usage: ./run_outputs.sh            Publishing the two maps is still a separate step.
set -euo pipefail
cd "$(dirname "$0")"
H=out/handover; S=out/source_data_2026-11-25; export O=${O:-/mnt/user-data/outputs}
step(){ echo "== $*"; "$@"; }
step python3 make_rc_files.py 2026-11-26
step python3 make_condition_score.py 2026-12-12
step python3 make_condition_score_review.py 2026-12-12
step python3 make_standalone_maps.py
step python3 make_lot_lists.py 2026-12-22
step python3 make_property_sales.py
step python3 make_all_sales.py
step python3 make_monthly_trend.py
step python3 make_llc_mappings.py 2026-12-30

echo "== check the public files for working notes"
if grep -lE "user 20[0-9]{2}|\(user|linking_approved|owner_overrides" jc_housing_map.html out/vacant_map/*; then echo "STOP: working notes in a public file"; exit 1; fi

echo "== copy what changed"
sync_one(){ local f=$1 b d; b=$(basename "$f"); for d in . out research_files; do
  if [ -f "$f" ] && [ -f "$d/$b" ] && [ "$d/$b" -nt "$f" ] && ! cmp -s "$d/$b" "$f"; then cp "$d/$b" "$f"; echo "   $b"; fi; done; return 0; }
for f in "$H"/scripts/* "$H"/inputs/* "$H"/analyses/* "$H"/*.csv "$H"/*.xlsx "$H"/landlord_groups_who_*.md "$S"/*.csv; do sync_one "$f"; done
for d in "$H/inputs/rent_control" "$S/rent_control_and_subsidy"; do for f in "$d"/manual_status_*.csv "$d"/rent_control_overrides*.csv; do    # these live in their own folder
  b=rent_control_inputs/$(basename "$f"); if [ -f "$b" ] && ! cmp -s "$b" "$f"; then cp "$b" "$f"; echo "   $(basename "$f")"; fi; done; done
for f in "$S"/state_registry/*.csv; do b=$(basename "$f"); if [ -f "$b" ] && ! cmp -s "$b" "$f"; then cp "$b" "$f"; echo "   $b"; fi; done
step python3 consolidate_sources.py             # one file per source; adds new pulls, drops repeats

echo "== zips"
python3 scrub_share.py                          # shared copies only; the working files are not touched
cd out; rm -f handover_2026-11-25.zip files_2026-11-26.zip source_data_2026-11-25.zip
zip -qr handover_2026-11-25.zip handover -x "handover/changes_*" "handover/updates_*" "*__pycache__*"
zip -qj files_2026-11-26.zip ../jc_cheap_sales_3plus_units.xlsx ../jc_lot_portfolios.csv ../jc_portfolios.csv rent_control_verification_2026-11-26.csv
zip -qr source_data_2026-11-25.zip source_data_2026-11-25
for z in handover_2026-11-25 files_2026-11-26 source_data_2026-11-25; do unzip -tq "$z.zip"; cp "$z.zip" "$O/"; done
cp handover/llc_group_mappings_*.xlsx condition_score_review_2026-12-12.xlsx handover/Jersey_City_Tenant_Research_How_It_Was_Built.md "$O/"
cd ..; ./backup.sh
