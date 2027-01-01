"""LLC / owner-name to landlord-group mappings workbook for the handover (Dec 3; script saved Dec 12).
Usage: python3 make_llc_mappings.py <date>  -> out/handover/llc_group_mappings_<date>.xlsx"""
import csv, collections, sys
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
D = sys.argv[1]
P = list(csv.DictReader(open("jc_portfolios.csv", encoding="utf-8")))
L = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
pn = {p["portfolio_id"]: p for p in P}
own = collections.defaultdict(lambda: {"lots": 0, "homes": 0, "types": set(), "mail": collections.Counter(), "link": collections.Counter(), "addr": []})
for r in L:
    g = r["portfolio_id"]
    if not g or g not in pn: continue
    o = own[(g, r["owner"] or r["owner_raw"])]
    o["lots"] += 1; o["homes"] += int(float(r["units"] or 0)); o["types"].add(r["owner_type"]); o["mail"][r["mailing_raw"]] += 1
    for x in (r["linked_by"] or "").split("; "):
        if x: o["link"][x] += 1
    if len(o["addr"]) < 4: o["addr"].append(r["address"])
names = collections.Counter(g for g, _ in own)
multi = sorted([p for p in P if names[p["portfolio_id"]] >= 2], key=lambda p: -int(float(p["units"] or 0)))
wb = Workbook(); H = Font(bold=True, color="FFFFFF"); F = PatternFill("solid", fgColor="305496")
def sheet(title, head, rows, widths):
    ws = wb.create_sheet(title); ws.append(head)
    for c in ws[1]: c.font = H; c.fill = F; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows: ws.append(r)
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"; ws.auto_filter.ref = ws.dimensions
ws = wb.active; ws.title = "README"
for line in [f"Jersey City landlord groups: LLC and owner-name mappings (built {D})", "",
    "Groups: every ownership group that joins two or more owner names (LLCs, people, trusts), largest first.",
    "Owner names: one row per owner name inside those groups: which group it maps to, its lots and homes, its billing address, and what linked it.",
    "Other known owners: owner names not joined to another owner name, where research found the company behind them.",
    "Approved links: every reviewed link (linking_approved.csv): the evidence behind joins the automatic rules (same owner name, shared billing address, state-registry officers, shared deeds) would not make on their own.",
    "Group names: researched names given to groups (group_labels.csv), with source and note.",
    "Owner overrides: lots whose owner, billing address or home count was set by hand (owner_overrides.csv), e.g. sales after the tax list.",
    "", "Homes are the counts the maps use (tax list, corrected by the state registry and researched overrides).",
    "'linked by' lists the rules that joined each owner name: same owner name, shared mailing address, DCA officer or agent, deed, reviewed hint (a human-approved link), known parent (researched override)."]:
    ws.append([line])
ws.column_dimensions["A"].width = 140; ws["A1"].font = Font(bold=True, size=13)
sheet("Groups", ["group_id", "group name", "kind", "confidence", "lots", "homes", "owner names (count)", "owner names", "billing addresses", "care of", "evidence", "notes"],
      [[p["portfolio_id"], p["portfolio_name"], p["group_kind"], p["confidence"], int(p["lots"] or 0), int(float(p["units"] or 0)), names[p["portfolio_id"]], p["owner_names"], p["mailing_addresses"], p["care_of"], p["evidence"], p["notes"]] for p in multi],
      [10, 45, 16, 11, 7, 8, 10, 70, 60, 25, 60, 40])
rows = []
for p in multi:
    g = p["portfolio_id"]
    for (gg, n), o in sorted(((k, v) for k, v in own.items() if k[0] == g), key=lambda kv: -kv[1]["homes"]):
        rows.append([n, "/".join(sorted(o["types"])), g, p["portfolio_name"], o["lots"], o["homes"], "; ".join(o["addr"]), o["mail"].most_common(1)[0][0], "; ".join(k for k, _ in o["link"].most_common(4))])
sheet("Owner names", ["owner name", "owner type", "group_id", "group name", "lots", "homes", "sample addresses", "billing address", "linked by"], rows, [42, 12, 10, 45, 7, 8, 45, 45, 60])
big = {p["portfolio_id"] for p in multi}
single = sorted(([r["owner"] or r["owner_raw"], r["parent"], r["address"], r["lot_id"], int(float(r["units"] or 0)), r["mailing_raw"]] for r in L if (r.get("parent") or "").strip() and r["portfolio_id"] not in big), key=lambda x: -x[4])
sheet("Other known owners", ["owner name", "who is behind it", "address", "lot", "homes", "billing address"], single, [42, 45, 35, 14, 8, 45])
gid = {r["lot_id"]: r["portfolio_id"] for r in L}
la = [r for r in csv.DictReader(open("linking_approved.csv", encoding="utf-8")) if r["decision"].strip().lower() in ("yes", "y")]
sheet("Approved links", ["kind", "what was linked", "evidence", "reviewer note", "lots used", "group now"],
      [[r["kind"], r["hint"], r["why"], r["reviewer_note"], r["lot_ids"], "; ".join(sorted({gid.get(x, "") + " " + pn.get(gid.get(x, ""), {}).get("portfolio_name", "") for x in r["lot_ids"].split() if gid.get(x)}))] for r in la],
      [18, 40, 80, 40, 30, 50])
gl = list(csv.DictReader(open("group_labels.csv", encoding="utf-8")))
sheet("Group names", ["anchor lot", "group now", "name", "kind", "source", "note"], [[r["anchor_lot"], gid.get(r["anchor_lot"], ""), r["label"], r["group_kind"], r["source"], r["note"]] for r in gl], [12, 10, 50, 16, 45, 80])
ov = list(csv.DictReader(open("owner_overrides.csv", encoding="utf-8")))
sheet("Owner overrides", ["lot", "building", "owner set to", "parent", "homes set to", "group now", "source", "note"],
      [[r["lot_id"], r.get("building_name", ""), r.get("owner_override", ""), r.get("parent", ""), r.get("units_override", ""), gid.get(r["lot_id"], ""), r.get("source", ""), r.get("note", "")] for r in ov], [12, 35, 40, 30, 10, 10, 70, 70])
out = f"out/handover/llc_group_mappings_{D}.xlsx"; wb.save(out)
print(out, len(multi), "groups", len(rows), "owner names", len(la), "links", len(gl), "names", len(ov), "overrides")
