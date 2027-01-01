"""Officers on state registrations who appear for two or more owners that are not in the same landlord group.
Condo associations, public housing and nonprofits are left out, and so are people who look like managers
(an officer for many owners whose tax bills all go to different places). Output: out/shared_officers.csv, to review by hand."""
import csv, re, collections
csv.field_size_limit(10**9)
R = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")))
L = {r["lot_id"]: r for r in R("jc_lot_portfolios.csv")}
P = {p["portfolio_id"]: p for p in R("jc_portfolios.csv")}
def n(x):
    try: return float(x or 0)
    except ValueError: return 0
NOT = re.compile(r"\bCONDO|CONDIM|\bCOMDO|HOMEOWNER|\bASSOCIATION|\bASSOC INC|COOPERATIVE|\bCO-?OP|HOUSING AUTH|BOARD OF TRUSTEES|CHURCH|\bASSN", re.I)
def person(s):
    s = re.sub(r"[^A-Z ]", "", re.sub(r"\b(MR|MRS|JR|SR|ESQ|MD|DR)\b\.?", "", s.upper())); w = s.split()
    return f"{w[0]} {w[-1]}" if len(w) > 1 else s.strip()
off = lambda a: re.sub(r"[^A-Z0-9]", "", re.sub(r"\b(SUITE|STE|UNIT|APT|FLOOR|STREET|ST|AVENUE|AVE|AV|ROAD|RD)\b", "", a.upper()))[:16]
G = collections.defaultdict(lambda: collections.defaultdict(list))
for o in R("dca_officers.csv"):
    r = L.get(o["lot_id"])
    if not r or "Officer" not in o["role"] or NOT.search(r["owner"] or "") or not r["owner"] or r["owner_type"] not in ("company", "individual"): continue
    G[person(o["name"])][r["portfolio_id"] or r["lot_id"]].append((r, o["address"]))
out = []
for name, g in G.items():
    if len(g) < 2: continue
    offices = collections.Counter(x for v in g.values() for x in {off(a) for _, a in v})
    mails = collections.Counter(x for v in g.values() for x in {r["mailing_key"] for r, _ in v if r["mailing_key"]})
    for pid, v in g.items():
        p = P.get(pid, {})
        out.append(dict(officer=name, owners=len(g), homes_all=int(sum(n(r["units"]) for w in g.values() for r, _ in w)), group=pid,
            group_name=p.get("portfolio_name") or v[0][0]["owner"], group_lots=p.get("lots", 1), group_homes=p.get("units") or v[0][0]["units"],
            lots_with_officer=" ".join(sorted({r["lot_id"] for r, _ in v})), addresses="; ".join(sorted({r["address"] for r, _ in v})[:6]), owner_names="; ".join(sorted({r["owner"] for r, _ in v})[:4]),
            officer_address=v[0][1], tax_address=v[0][0]["mailing_raw"], same_office=max(offices[off(a)] for _, a in v) > 1, same_tax_address=any(mails[r["mailing_key"]] > 1 for r, _ in v if r["mailing_key"]),
            state_owner_matches=v[0][0]["bhi_owner_vs_tax"], sold=v[0][0]["last_deed_date"]))
out.sort(key=lambda r: (-r["homes_all"], r["officer"], r["group"]))
w = csv.DictWriter(open("out/shared_officers.csv", "w", newline="", encoding="utf-8"), list(out[0])); w.writeheader(); w.writerows(out)
print(len({r["officer"] for r in out}), "officers,", len(out), "rows")
