"""Compare this folder with migration_manifest.csv: lists files that are missing or different. Usage: python check_migration.py"""
import csv, hashlib, os
bad = n = 0
for r in csv.DictReader(open("migration_manifest.csv", encoding="utf-8")):
    n += 1
    if not os.path.isfile(r["path"]): print("missing  ", r["path"]); bad += 1
    elif hashlib.sha256(open(r["path"], "rb").read()).hexdigest() != r["sha256"]: print("different", r["path"]); bad += 1
print(n, "files listed;", bad, "problems")
