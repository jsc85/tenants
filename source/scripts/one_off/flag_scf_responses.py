"""Flag city responses on every SeeClickFix report (Dec 1). Builds on the user's extract_code_compliance.py (its four flags
are kept, computed the same way) and widens them to all 1,684 reports, because most housing reports are assigned to the
Resident Response Center (RRC) and answered by Code Compliance staff without an "assigned ... to Code Compliance" line,
and tenant/landlord reports go to RRC, Housing Preservation and Tenant/Landlord staff instead.
Usage: flag_scf_responses.py jc_housing.csv out.csv"""
import csv, re, sys, collections
from datetime import datetime
from extract_code_compliance import parse_comments, analyze_row

OFFICE = [(r"^Code Compliance|^No Longer in Code Compliance", "Code Compliance"),
          (r"^RRC", "Resident Response Center"),
          (r"^Housing Preservation", "Housing Preservation"),
          (r"^Tenant/ ?landlord", "Tenant/Landlord Relations"),
          (r"^Construction Code", "Construction Code"),
          (r"^Zoning", "Zoning"), (r"^JCMUA|^Veolia", "Water (JCMUA / Veolia)"), (r"^Parks", "Parks"),
          (r"^Division of", "Other city division"), (r"^Engineering", "Engineering"), (r"^Jersey City, NJ$", "City (system)")]
ROUTINE = re.compile(r"^(acknowledged|closed|reopened)\.?$|assigned this issue to|your service request has been received|"
                     r"^thank you for (your|reporting)[^.]*\.?$|marked as a duplicate|no longer marked as a duplicate|"
                     r"was recategorized from", re.I)
# What the inspector reports (Dec 1, user: separate "found an issue" / "did not find an issue" from plain closings)
FOUND = re.compile(r"conditions? exists?|notice of violation|violation (was )?issued|issued (a )?(violation|summons|warning)|"
                   r"summons(es)? (is|are|were|was|being|have been) (being )?issued|stop work order|violations? for working", re.I)
NOTFOUND = re.compile(r"no cause for action|no cause\b|unfounded|no violations? (was |were )?found|no evidence|"
                      r"conditions? abated|no access", re.I)

def office(author):
    for p, name in OFFICE:
        if re.search(p, author or "", re.I): return name
    return ""

def ts(s):
    try: return datetime.fromisoformat(s)
    except Exception: return None

def outcome(r, P):
    """One outcome per report: inspector finding first, then closed / open by whether it was ever assigned."""
    city = [(t, a, b) for t, a, b in P if office(a) and office(a) != "City (system)"]
    found = [b for t, a, b in city if FOUND.search(b)]
    nf = [b for t, a, b in city if NOTFOUND.search(b)]
    assigned = any(re.search(r"assigned this issue to (?!null)", b, re.I) for t, a, b in P)
    # SeeClickFix shows a closed report as "Archived" (452 with a closed date, 78 archived without one); a closed date on an
    # Open or Acknowledged report means it was reopened, so it counts as open.
    closed = (r.get("status") or "").lower() in ("archived", "closed")
    dup = bool(re.search(r"this issue has been marked as a duplicate of issue", r.get("comments") or "", re.I))
    if found: o, txt = "Inspector found an issue", found[-1]
    elif nf: o, txt = "Inspector found no issue", nf[-1]
    elif closed: o, txt = ("Closed, assigned (no finding stated)" if assigned else "Closed, never assigned"), ""
    else: o, txt = ("Open, assigned" if assigned else "Open, never assigned"), ""
    sub = ("condition abated" if re.search(r"abated", txt, re.I) else "no access" if re.search(r"no access", txt, re.I) else
           "summons" if re.search(r"summons", txt, re.I) else "notice of violation" if re.search(r"violation", txt, re.I) else
           "warning / stop work" if re.search(r"warning|stop work", txt, re.I) else "")
    return o, sub, txt[:200], assigned, dup and closed


src, dst = sys.argv[1], sys.argv[2]
R = list(csv.DictReader(open(src, encoding="utf-8", errors="replace")))
out, C = [], collections.Counter()
for r in R:
    assigned, cc_after, is_ack, is_closed = analyze_row(r)
    P = parse_comments(r.get("comments") or "")
    offices = []; first = None; resp_office = ""; n_city = 0
    for t, a, b in P:
        o = office(a)
        if not o: continue
        if o != "City (system)" and o not in offices: offices.append(o)
        m = re.search(r"assigned this issue to (.+)", b, re.I)
        if m:
            o2 = office(re.sub(r"^Office of ", "", m.group(1)))
            if o2 and o2 not in offices and o2 != "City (system)": offices.append(o2)
        if ROUTINE.search(b.strip()) or len(b.strip()) < 12: continue
        n_city += 1
        if first is None: first, resp_office = t, (o if o != "City (system)" else "City")
    cc = "Code Compliance" in offices or "code compliance" in (r.get("comments") or "").lower()
    created, ft = ts(r.get("created_at") or ""), ts(first or "")
    days = round((ft - created).total_seconds() / 86400, 1) if created and ft else ""
    oc, sub, ftxt, asg_any, dupc = outcome(r, P)
    row = dict(id=r["id"], request_type=r["request_type"], status=r["status"], created_at=r["created_at"],
               assigned_to_code_compliance=assigned, city_comment_after_assignment=cc_after, is_acknowledged=is_ack, is_closed=is_closed,
               code_compliance_involved=cc, offices=", ".join(offices), city_response=first is not None, first_response_at=first or "",
               days_to_first_response=days, first_response_by=resp_office, city_comments=n_city, outcome=oc, finding_detail=sub, finding_text=ftxt,
               assigned_to_any_office=asg_any, closed_as_duplicate=dupc)
    out.append(row)
    C[(r["request_type"][:22], row["city_response"])] += 1
w = csv.DictWriter(open(dst, "w", newline="", encoding="utf-8"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(len(out), "reports flagged ->", dst)
O = collections.Counter(o["outcome"] for o in out)
for k, v in O.most_common(): print(f"  {k:40s} {v}")
print("  finding detail:", dict(collections.Counter(o["finding_detail"] for o in out if o["finding_detail"])),
      "| closed as duplicate:", sum(1 for o in out if o["closed_as_duplicate"]))
for k in sorted({k[0] for k in C}):
    y, n = C[(k, True)], C[(k, False)]
    print(f"  {k:22s} city response {y:4d} / {y+n:4d}")
print("  code compliance involved:", sum(1 for o in out if o["code_compliance_involved"]),
      "| user's script, assigned:", sum(1 for o in out if o["assigned_to_code_compliance"]),
      "| acknowledged:", sum(1 for o in out if o["is_acknowledged"]), "| closed:", sum(1 for o in out if o["is_closed"]))
