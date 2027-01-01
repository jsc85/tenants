"""Pull every rent-control exemption case (RCE-NNNNNN-YYYY) visible on Jersey City's EnerGov portal, with each case's
attachment list, and download the attachments. No login.
    python3 tools/energov_rce_pull.py [out_dir]      (default data/city/energov_rce)
Writes rce_cases.json (raw records), rce_cases.csv (one row per case), rce_attachments.csv (one row per file) and
files/<case>/<file name>. Takes about 5-10 minutes.

How it finds the cases: the keyword search matches case numbers by prefix in 4-digit steps, so searching
"RCE-0000" ... "RCE-0069" returns every RCE case whose number starts with those digits. (Searching single
numbers RCE-000001 ... RCE-006000 also works but takes hours.)"""
import csv, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from energov_client import search, list_attachments, download_attachment, PAUSE
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data/city/energov_rce")
os.makedirs(os.path.join(D, "files"), exist_ok=True)
MAX_PREFIX = 70   # covers RCE-000000 to RCE-006999; raise it once numbers pass 006999

have = {}
for i in range(MAX_PREFIX):
    kw = f"RCE-{i:04d}"
    for page in range(1, 10):
        recs, pages, _ = search(kw, size=100)
        hit = [e for e in recs if str(e.get("CaseNumber", "")).startswith(kw)]
        for e in hit: have.setdefault(e["CaseNumber"], e)
        time.sleep(PAUSE)
        if len(hit) < 100 or page >= pages: break
print(len(have), "exemption cases found", flush=True)
json.dump(sorted(have.values(), key=lambda e: e["CaseNumber"]), open(os.path.join(D, "rce_cases.json"), "w"), indent=1)

def d(x): return (x or "")[:10]
cols = ["CaseNumber", "CaseType", "CaseWorkclass", "CaseStatus", "ApplyDate", "IssueDate", "ExpireDate", "AddressDisplay", "MainParcel", "Description", "CaseId"]
with open(os.path.join(D, "rce_cases.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(cols + ["attachments"])
    rows = []
    for num, e in sorted(have.items()):
        att = list_attachments(e["CaseId"], 4); time.sleep(PAUSE)
        e["_attachments"] = att
        w.writerow([d(e.get(c)) if c.endswith("Date") else (e.get(c) or "") for c in cols] + [len(att)])
with open(os.path.join(D, "rce_attachments.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["CaseNumber", "FileName", "Notes", "AddedOn", "Group", "FileSize", "saved_as", "AttachmentID"])
    for num, e in sorted(have.items()):
        for a in e["_attachments"]:
            safe = re.sub(r"[^\w.\- ]+", "_", a["FileName"])[:150]
            path = os.path.join(D, "files", num, safe); os.makedirs(os.path.dirname(path), exist_ok=True)
            got = download_attachment(a["AttachmentID"], path) if not os.path.exists(path) else (a["FileName"], os.path.getsize(path))
            time.sleep(PAUSE)
            w.writerow([num, a["FileName"], a.get("Notes"), d(a.get("AddedOn")), a.get("AttachmentGroupName"), a.get("FileSize"),
                        os.path.relpath(path, D) if got else "", a["AttachmentID"]])
            print(num, a["FileName"][:60], "saved" if got else "FAILED", flush=True)
print("done")
