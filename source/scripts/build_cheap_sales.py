"""Sales under $1,000 on buildings with 3+ homes -> jc_cheap_sales_3plus_units.xlsx (internal: names individuals).

Usage:   python build_cheap_sales.py
Reads:   partner_inputs/partner_sales.json (SR-1A sales files), partner_inputs/partner_lots.csv (MOD-IV lot table),
         jc_lot_portfolios.csv, jc_portfolios.csv, and the existing workbook's 'Code key' and 'Notes' sheets if present.
Rules (see the Notes sheet):
  - deeds recorded 2019 on, price under $1,000, on a lot with 3+ existing homes (lot file units)
  - vacant land left out: deed class or current class 1; lots marked proposed / under construction left out
  - one row per deed per lot; sale_type = condo unit when the deed names a unit qualifier
  - repeat sales are counted per property: the lot, or the condo unit
Rebuilt Nov 18, 2026 after the workspace reset (the earlier builder was lost); checked against the Nov 17 workbook.
"""
import collections, csv, json, os, re
import openpyxl
from openpyxl.styles import Font
from partner_join import _key_part

OUT = "jc_cheap_sales_3plus_units.xlsx"
LP = {r["lot_id"]: r for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8"))}
PF = {r["portfolio_id"]: r for r in csv.DictReader(open("jc_portfolios.csv", encoding="utf-8"))}
ML = {r["block_lot"]: r for r in csv.DictReader(open("partner_inputs/partner_lots.csv", encoding="utf-8"))}

CODES, NOTES = {}, []
if os.path.exists(OUT):
    _wb = openpyxl.load_workbook(OUT, read_only=True)
    CODES = {str(r[0]): r[1] for r in list(_wb["Code key"].iter_rows(values_only=True))[1:] if r[0] is not None}
    NOTES = [r[0] for r in _wb["Notes"].iter_rows(values_only=True) if r[0]]


def d6(s):
    return f"20{s[:2]}-{s[2:4]}-{s[4:6]}" if s and s.isdigit() and len(s) == 6 else ""


def lot_id(b, bs, l, ls):
    return f"{_key_part(b, bs)}-{_key_part(l, ls)}"


def units(L):
    try:
        return int(float(L.get("units") or 0))
    except ValueError:
        return 0


sales, _seen = [], set()
for s in json.load(open("partner_inputs/partner_sales.json")):
    if not (s.get("deed") or "").isdigit():
        continue
    lots = [lot_id(s["block"], s.get("bsuf"), s["lot"], s.get("lsuf"))]
    for a in s.get("addl") or []:                 # extra lots on the deed; entries can also be other units of the same lot
        if isinstance(a, (list, tuple)) and len(a) >= 2:
            lots.append(lot_id(str(a[0])[:5], str(a[0])[5:], str(a[1])[:5], str(a[1])[5:]))
        elif isinstance(a, dict) and a.get("block"):
            lots.append(lot_id(a["block"], a.get("bsuf"), a["lot"], a.get("lsuf")))
    n_lots = len(dict.fromkeys(lots))
    key = (lots[0], (s.get("qual") or "").strip(), s["deed"], s.get("rec_date"), s.get("rep"))
    if key in _seen:                              # the same deed appears in two yearly files or split across rows
        continue
    _seen.add(key)
    sales.append(dict(lot=lots[0], deed=d6(s["deed"]), rec=d6(s.get("rec_date") or ""), price=s.get("rep"),
                      usable="yes" if s.get("un") == "U" else "no", code=(s.get("nu") or "").strip(),
                      unit=(s.get("qual") or "").strip(), cls=(s.get("cls") or "").strip(), tot=s.get("tot"),
                      loc=(s.get("loc") or "").strip(), n_lots=n_lots))

# every deed (any price) per property, for repeat-sale columns
by_prop = collections.defaultdict(list)
for x in sales:
    by_prop[(x["lot"], x["unit"])].append(x)
last_lot_sale = {}
for x in sales:
    if not x["unit"]:
        if x["lot"] not in last_lot_sale or x["deed"] > last_lot_sale[x["lot"]]:
            last_lot_sale[x["lot"]] = x["deed"]


def code_meaning(c):
    c = c.lstrip("0") or "0"
    return CODES.get(c, CODES.get(c.zfill(2), ""))


rows = []
for x in sales:
    L = LP.get(x["lot"])
    if not L or not x["rec"] or x["rec"] < "2019-01-01" or x["price"] is None or float(x["price"]) >= 1000:
        continue
    if units(L) < 3:
        continue
    m = ML.get(x["lot"])
    if not m or ((m.get("proposed_or_under_construction") or "0") not in ("0", "", "0.0")
                 and "existing per state registry" not in (L.get("units_source") or "")) \
            or "proposed /" in (L.get("units_source") or ""):
        continue                                  # not in the lot table, or units are planned rather than built
    cls_now = (m.get("class") or "").strip()
    if x["cls"] == "1" or cls_now == "1":
        continue
    prop = by_prop[(x["lot"], x["unit"])]
    cheap = [p for p in prop if p["price"] is not None and float(p["price"]) < 1000]
    others = sorted((p for p in prop if p is not x), key=lambda p: p["deed"])
    pid = L.get("portfolio_id") or ""
    P = PF.get(pid, {})
    if x["unit"]:
        buyer = "unknown (unit owner not in our data)"
    elif x["deed"] == last_lot_sale.get(x["lot"]):
        buyer = L["owner"]
    else:
        buyer = "unknown (later sale on this property)"
    rows.append({
        "sale_type": "condo unit" if x["unit"] else "whole lot", "lot_id": x["lot"], "address": L["address"],
        "ward": L["ward"], "neighborhood": L["neighborhood"], "building": L["building"], "units": units(L),
        "units_source": L["units_source"], "year_built": L["year_built"], "deed_date": x["deed"], "recorded": x["rec"],
        "sale_price": x["price"], "usable": x["usable"], "nonusable_code": x["code"], "code_meaning": code_meaning(x["code"]),
        "lots_on_deed": x["n_lots"], "condo_unit": x["unit"], "deed_class": x["cls"], "assessed_total": x["tot"],
        "deed_location": x["loc"], "owner_now": L["owner"], "owner_type": L["owner_type"],
        "parent": L["parent"], "mailing_now": L["mailing_raw"], "portfolio_id": pid,
        "portfolio_name": P.get("portfolio_name", ""), "portfolio_lots": L["portfolio_lots"] if pid else "",
        "portfolio_confidence": P.get("confidence", ""), "tax_status": L["tax_status"], "plan_area": L["plan_area"],
        "deeds_since_2019": L["deeds_since_2019"], "last_deed_date": L["last_deed_date"], "reports": L["reports"],
        "sold_multiple_times": "yes" if len(prop) > 1 else "no", "cheap_sales_on_property": len(cheap),
        "all_sales_on_property": len(prop),
        "other_sales (date: price)": "; ".join(f'{p["deed"]}: ${float(p["price"] or 0):,.0f}' for p in others),
        "buyer": buyer, "class_now": cls_now, "public_housing": L["public_housing"], "tenure": L["tenure"],
        "owner_occupied": L["owner_occupied"], "manager": L["manager"], "manager_source": L["manager_source"],
        "bhi_registrations": L["bhi_registrations"], "bhi_owner": L["bhi_owner"], "bhi_owner_vs_tax": L["bhi_owner_vs_tax"],
        "bhi_lead_local_inspection": L["bhi_lead_local_inspection"], "affordable_development": L["affordable_development"],
        "permits": L["permits"], "bhi_owner_portfolio": L["bhi_owner_portfolio"]})
rows.sort(key=lambda r: (r["recorded"], r["lot_id"], r["condo_unit"]), reverse=True)

if __name__ == "__main__":
    from public_sources import public
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Sales under $1,000"
    cols = list(rows[0])
    ws.append(cols)
    for r in rows:
        ws.append([public(v) if isinstance(v, str) else v for v in (r[c] for c in cols)])
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "C2"
    ck = wb.create_sheet("Code key"); ck.append(["code", "meaning"])
    for k, v in CODES.items():
        ck.append([k, v])
    nt = wb.create_sheet("Notes")
    for n in NOTES + ["Nov 18: rebuilt with build_cheap_sales.py (the earlier builder was lost in a workspace reset); "
                      "lot context refreshed from the current build."]:
        nt.append([public(n)])
    wb.save(OUT)
    print(f"{OUT}: {len(rows)} sales | {collections.Counter(r['sale_type'] for r in rows)}")
