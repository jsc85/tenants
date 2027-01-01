"""
Private lots with 3+ homes and no NJ DCA (BHI) multiple-dwelling registration, sorted into likely explanations.

Usage:   python bhi_unregistered_review.py   (reads jc_lot_portfolios.csv, bhi_owners_jc.csv, jc_condo_units.csv)
Output:  bhi_unregistered_review.csv  one row per lot with `reason` and `likely_unregistered` (yes / no / check)

Reasons, first that applies:
  proposed / under construction  homes not built yet (the partner project pipeline count) - nothing to register
  condo                          3+ condo unit records on the lot - registered by the association, if at all
  registered on a neighboring lot  same block, a registered lot with the same owner name, or a registered address range covering ours
  new construction since 2023    certificate / new-construction permit or BHI-era build after 2022 - may be in process
  unplaced BHI record at this address  a BHI record we could not place on a lot has this house number and street
  tax list says vacant land      the tax list still calls it vacant land; homes from the partner project - check the count
  large building missing from the BHI extract  20+ homes and none of the above - confirm in the DCA property search
  none of the above              likely_unregistered = yes
"""
import collections, csv, os, re

lots = list(csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")))
condo = {r["lot_id"]: int(r["unit_records"] or 0) for r in csv.DictReader(open("jc_condo_units.csv", encoding="utf-8"))}
bhi = list(csv.DictReader(open("bhi_owners_jc.csv", encoding="utf-8")))


def u(x):
    try:
        return int(float(x["units"] or 0))
    except ValueError:
        return 0


def blk(lid):
    return lid.split("-")[0]


def num_street(a):
    m = re.match(r"^\s*(\d+)[A-Z]?(?:-\d+[A-Z]?)?\s+(.+?)\.?\s*$", (a or "").upper())
    return (int(m.group(1)), re.sub(r"\b(AVE|AVENUE|ST|STREET|BLVD|PL|DR|RD|TER|CT)\b\.?", "", m.group(2)).strip()) if m else None


def rng(a):
    """House-number range written on an address ("95-129 UNION ST", "353-81 MONTGOMERY"); None without a range."""
    m = re.match(r"^\s*(\d+)[A-Z]?\s*-\s*(\d+)", (a or "").upper())
    if not m:
        return None
    a1, b1 = m.group(1), m.group(2)
    if len(b1) < len(a1):
        b1 = a1[:len(a1) - len(b1)] + b1
    return (int(a1), int(b1)) if int(b1) >= int(a1) else None


def nm(x):
    return re.sub(r"[^A-Z0-9]", "", re.sub(r"\b(LLC|INC|CORP|CO|LP|LTD|THE)\b", "", (x or "").upper()))


reg_by_block = collections.defaultdict(list)
for L in lots:
    if L["bhi_registrations"]:
        reg_by_block[blk(L["lot_id"])].append(L)
for b in bhi:                                            # BHI's own addresses too (may name a range or a side street)
    if b["block"]:
        reg_by_block[b["block"]].append({"lot_id": b["lot_id"] or "", "address": b["address"], "owner": b["owner_name"],
                                         "bhi_registrations": b["bhi_registration"]})

unmatched = [b for b in bhi if not b["lot_id"]]

# Buildings the state lists on a pulled registration's own page (dca_building_summary.csv: every building address of the
# registration). A lot whose address is one of them is covered even if the registration sits on another lot
# (e.g. College Towers: one registration, 0906025763, for 8 buildings on 22801-1 and 22802-55). Added Nov 18, 2026.
MANUAL = {}
if os.path.exists("bhi_manual_checks.csv"):          # buildings searched by hand on the state dashboard
    MANUAL = {r["lot_id"]: r for r in csv.DictReader(open("bhi_manual_checks.csv", encoding="utf-8"))}
COVERED = {}
if os.path.exists("dca_building_summary.csv"):
    from match_address import Matcher
    _m = Matcher("jc_address_lookup.csv")
    for r in csv.DictReader(open("dca_building_summary.csv", encoding="utf-8")):
        for a_ in (r.get("address") or "").split("; "):
            a_ = a_.strip()
            tries = [a_]
            mm = re.match(r"^(\d+)[A-Z]?\s*-\s*(\d+)[A-Z]?\s+(.+)$", a_)   # a range ("234-242 Claremont Ave"): both ends too
            if mm:
                tries += [f"{mm.group(1)} {mm.group(3)}", f"{mm.group(2)} {mm.group(3)}"]
            for t_ in tries:
                x = _m.match(t_) if t_ else {}
                if x.get("lot_id") and x.get("method") == "exact" and x["lot_id"] != r["lot_id"]:
                    COVERED.setdefault(x["lot_id"], (r["bhi_registration"], r["lot_id"], a_))
out = []
for L in lots:
    if L["owner_type"] not in ("company", "individual") or u(L) < 3 or L["bhi_registrations"]:
        continue
    reason, detail = "", ""
    if L["lot_id"] in COVERED:
        g_, l_, a_ = COVERED[L["lot_id"]]
        reason, detail = "registered on a neighboring lot", f"state page of {g_} (filed on {l_}) lists {a_}"
    elif "proposed" in L["units_source"]:
        reason = "proposed / under construction"
    elif condo.get(L["lot_id"], 0) >= 3:
        reason, detail = "condo", f"{condo[L['lot_id']]} condo unit records"
    else:
        me, mine = num_street(L["address"]), nm(L["owner"])
        for R in reg_by_block.get(blk(L["lot_id"]), []):
            if R["lot_id"] == L["lot_id"]:
                continue
            o = num_street(R["address"])
            if mine and len(mine) >= 5 and nm(R["owner"]) == mine:
                reason, detail = "registered on a neighboring lot", f"same owner: {R['address']} ({R['bhi_registrations']})"
                break
            rr = rng(R["address"])
            if me and o and rr and me[1] == o[1] and rr[0] <= me[0] <= rr[1] and rr[0] != rr[1]:
                reason, detail = "registered on a neighboring lot", f"{R['address']} ({R['bhi_registrations']})"
                break
    if not reason and me:
        for b in unmatched:                                   # BHI records we could not place on a lot
            o = num_street(b["address"])
            if o and o[0] == me[0] and (o[1][:5] == me[1][:5] or o[1].replace(".", "").replace(" ", "")[:4] == me[1].replace(".", "").replace(" ", "")[:4]):
                reason, detail = "unplaced BHI record at this address", f"{b['address']} ({b['bhi_registration']}, {b['units']} units)"
                break
    if not reason:
        yb = re.findall(r"\d{4}", L.get("year_built") or "")
        if (L.get("new_construction_permits") not in ("", "0") and (L.get("last_permit_date") or "") >= "2023") or \
                (yb and int(yb[0]) >= 2023):
            reason = "new construction since 2023"
        elif L["building"].upper().startswith("VACANT LAND"):
            reason = "tax list says vacant land"
    if not reason and u(L) >= 20:
        reason = "large building missing from the BHI extract"
    _h = MANUAL.get(L["lot_id"])
    if _h and _h["result"].startswith("registered under"):
        reason, detail = "registered on a neighboring lot", f'{_h["result"]} ({_h["source"]})'
    elif _h and _h["result"].startswith("empty"):
        reason, detail = "empty for renovation", f'{_h["result"]} ({_h["source"]})'
    elif _h and not reason:
        reason = "large building missing from the BHI extract"
    if reason in ("large building missing from the BHI extract", "new construction since 2023") and L["lot_id"] in MANUAL:
        detail = f'{MANUAL[L["lot_id"]]["result"]} ({MANUAL[L["lot_id"]]["source"]}); was: {reason}'
        reason = "checked by hand: not registered" if reason.startswith("large") else "new construction; checked by hand: not registered yet"
    likely = {"": "yes", "empty for renovation": "no", "checked by hand: not registered": "yes", "new construction; checked by hand: not registered yet": "yes", "large building missing from the BHI extract": "check", "new construction since 2023": "check", "tax list says vacant land": "check"}.get(reason, "no")
    out.append(dict(lot_id=L["lot_id"], address=L["address"], ward=L["ward"], neighborhood=L["neighborhood"],
                    owner=L["owner"], owner_type=L["owner_type"], units=u(L), units_source=L["units_source"],
                    building=L["building"], year_built=L["year_built"], owner_occupied=L["owner_occupied"],
                    portfolio_id=L["portfolio_id"], reports=L["reports"], reason=reason or "none of the above",
                    detail=detail, likely_unregistered=likely))
out.sort(key=lambda r: ({"yes": 0, "check": 1, "no": 2}[r["likely_unregistered"]], -r["units"]))
with open("bhi_unregistered_review.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
c = collections.Counter(r["reason"] for r in out)
print(f"{len(out)} lots, {sum(r['units'] for r in out):,} homes")
for k, v in c.most_common():
    print(f"  {k}: {v} lots, {sum(r['units'] for r in out if r['reason'] == k):,} homes")
y = [r for r in out if r["likely_unregistered"] == "yes"]
print("likely unregistered:", len(y), "lots,", sum(r["units"] for r in y), "homes;",
      collections.Counter(r["owner_type"] for r in y), "owner-occupied:", sum(1 for r in y if r["owner_occupied"]),
      "with reports:", sum(1 for r in y if r["reports"] not in ("", "0")))
print("by size:", collections.Counter("3" if r["units"] == 3 else "4-5" if r["units"] <= 5 else "6-19" if r["units"] < 20 else "20+" for r in y))
