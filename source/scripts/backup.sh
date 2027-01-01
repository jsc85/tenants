#!/bin/bash
# Mirror the project folder (not dot-folders) to the outputs folder.
cd "$(dirname "$0")" && O=${O:-/mnt/user-data/outputs} && mkdir -p "$O/jc_project" && cp -ru $(ls -A | grep -v '^\.') "$O/jc_project/" && echo "backed up $(date +%H:%M)"
