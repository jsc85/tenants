"""What the public maps may say. Both maps name companies only: no individual owners, no company officers, no mailing
address that an individual owner also uses. Working notes (who decided what and when, file names) stay internal.

    clean(s)            takes internal wording out of a reason, source or evidence text
    walk(o)             applies clean() to every string in a nested structure
    group_note(name, n) the public note for a landlord group: only what public_group_notes.csv holds, plus the fixed
                        sentence about shared addresses. A note that has not been written for the public is left out
    companies(s), mail(s), care(s)   lists cut down to companies and to addresses no individual owner uses
"""
import csv, os, re

COMPANY = re.compile(r"\b(LLC|INC|CORP|CO|LP|LLP|UR|URA|REALTY|REALITY|HOLDINGS?|ASSOC\w*|TRUST|PROP\w*|EQUIT\w*|PARTNERS\w*|"
                     r"GR(OU)?P|M(A?N)?G?M?N?G?T|MGMNT|MNGMT|MNG|MANAGEMENT|DEVELOPMENT|DEV\w*|REDEV\w*|RESID\w*|RSD|"
                     r"INVESTORS|FUND|BANK|ADVISORY|ORGANIZATION|ADMIN|HEALTH|FINAN\w*|ENT|EDUC|SYS|LEASE|CITY|AUTHORITY|STATE|COUNTY|"
                     r"CHURCH|LEFRAK|INTERVEST|ROSELAND|VERIS|IRONSTATE|TITANIUM|CAMBER|ALARIS|WILLOWBEND|KRE|EXCHANGE)\b|\d", re.I)
RULES = [(re.compile(a), b) for a, b in [
    (r"\(user(?: rule)?,? (?:Nov|Dec) \d{1,2}: ([^)]*)\)", r"(\1)"),
    (r"; owner confirmed as Equity Residential by the user 2026-11-28", ""),
    (r"[;,] user and press releases, Dec 1\)", ")"), (r"; user confirmed\)", ")"),
    (r" ?\((?:user|user rule|user approved|reviewed)(?:, (?:Nov|Dec) \d{1,2}| 2026-\d\d-\d\d)?\)", ""),
    (r";? ?Was treated as a condo until Nov 25\.", ""),
    (r"; filing read by the rent-control chat, Nov 25\. Replaces the Nov 18 estimate[^.]*\.", "."),
    (r"property_facts_discovered\.csv \(SR1A/MOD-IV, 2026-11-11\)", "SR-1A / MOD-IV property records"),
    (r"SR1A/MOD-IV findings 2026-11-12", "SR-1A / MOD-IV property records"),
    (r"StreetEasy \(Dec 1\)", "StreetEasy"),
    (r"reviewed hint: user decision", "reviewed by hand"), (r"reviewed hint: ", "reviewed: "),
    (r"; pipeline update 2026-\d\d-\d\d", ""), (r" Review Planner: [^,;()]+, PP, AICP", ""),
    (r", NAME\)", ")"),
    (r"\b(?:THE )?EST(?:ATE|\.)? OF [A-Z][A-Z' .&-]+", "Estate of an individual owner"),
]]
def clean(s):
    for a, b in RULES: s = a.sub(b, s)
    return s
def walk(o, skip=("pts",)):
    if isinstance(o, dict): return {k: (v if k in skip else walk(v, skip)) for k, v in o.items()}
    if isinstance(o, list): return [walk(v, skip) for v in o]
    return clean(o) if isinstance(o, str) else o

NOTES = {r["group_name"]: r["public_note"] for r in csv.DictReader(open("public_group_notes.csv", encoding="utf-8"))} \
    if os.path.exists("public_group_notes.csv") else {}
SHARED = "Some individual owners share a mailing address with these companies."
def group_note(name, note):
    return " ".join(x for x in (SHARED if "individual owner(s) share a mailing address" in (note or "") else "", NOTES.get(name, "")) if x)

def _split(s, keep, tail):
    out, hid = [], 0
    for t in [x.strip() for x in (s or "").split(";") if x.strip()]:
        if keep(t): out.append(t)
        else: hid += 1
    return "; ".join(out) + (f" (+{hid} {tail(hid)} not shown)" if hid else "")
def companies(s, individual=()):
    return _split(s, lambda t: t not in individual and bool(COMPANY.search(t)), lambda n: "individual" + "s" * (n > 1))
def mail(s, individual_mail=()):
    return _split(s, lambda t: t not in individual_mail, lambda n: "also used by individual owners,")
def care(s):
    return _split(s, lambda t: bool(COMPANY.search(t)), lambda n: "person" + "s" * (n > 1))
