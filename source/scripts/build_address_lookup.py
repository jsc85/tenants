"""
Build the Jersey City address -> block-lot lookup and the standardized mailing-address table.

Inputs:  Hudson 26 RE.txt (NJ MOD-IV 2026 tax list), lots.geojson (jct.rbw.sh lots, owners)
Outputs: jc_address_lookup.csv    one row per property address on a lot (ranges kept as low/high)
         jc_mailing_addresses.csv one row per tax record: raw + standardized mailing address and keys
         jc_condo_units.csv       per lot: condo-unit tax records and the largest unit count in their descriptions

Usage:   python build_address_lookup.py "Hudson 26 RE.txt" lots.geojson
"""
import collections, csv, json, re, sys
from jc_address import parse_street, parse_city, mailing_keys

MODIV, LOTS = sys.argv[1], sys.argv[2]


def key_part(s):
    s = s.rstrip(); base, suf = s[:5].strip(), s[5:].strip()
    return (base.lstrip("0") or "0") + ("." + suf if suf else "")


lookup, mailing, seen = [], [], set()
condo = collections.defaultdict(lambda: dict(unit_records=0, max_desc_units=0))   # condo-unit records per lot
for line in open(MODIV, encoding="latin-1"):
    if not line.startswith("0906"):
        continue
    lot_id = f"{key_part(line[4:13])}-{key_part(line[13:22])}"
    qual = line[22:33].strip()
    loc = line[58:83].strip()
    if qual and not qual.endswith("X"):          # "X" = exempt / PILOT part of the same building
        c = condo[lot_id]; c["unit_records"] += 1
        mu = re.search(r"(\d+)\s*U(?![A-Z])", line[83:98])
        if mu:
            c["max_desc_units"] = max(c["max_desc_units"], int(mu.group(1)))
    p = parse_street(loc, jc=True)
    spans = [(n, n) for n in p["numbers"]] or [(p["number_low"], p["number_high"])]   # lists become one row each
    for lo_, hi_ in spans:
        if p["street"] and (lot_id, p["street"], lo_, hi_, p["half"]) not in seen:
            seen.add((lot_id, p["street"], lo_, hi_, p["half"]))
            lookup.append(dict(lot_id=lot_id, street=p["street"], number_low=lo_, number_high=hi_,
                               half=int(p["half"]), corner=int(p["corner"]), proposed=int(p["proposed"]),
                               source="tax list 2026", raw=loc))
    # "40 JOURNAL SQ. (1-17 JS)": the parenthetical is the lot's Journal Square address; add it as a second row
    import re as _re
    js = _re.search(r"\(\s*(\d+)(?:\s*-\s*(\d+))?\s*JS\s*\)", loc)
    if js:
        lo_, hi_ = int(js.group(1)), int(js.group(2) or js.group(1))
        if (lot_id, "JOURNAL SQ", lo_, hi_, False) not in seen:
            seen.add((lot_id, "JOURNAL SQ", lo_, hi_, False))
            lookup.append(dict(lot_id=lot_id, street="JOURNAL SQ", number_low=lo_, number_high=hi_, half=0, corner=0,
                               proposed=0, source="tax list 2026 (Journal Sq alias)", raw=loc))
    street, city, zipc = line[210:235].strip(), line[235:260].strip(), line[260:269].strip()
    b, f = mailing_keys(street, city, zipc)
    mp, mc = parse_street(street), parse_city(city, zipc)
    mailing.append(dict(lot_id=lot_id, qualifier=qual, raw_street=street, raw_city=city, raw_zip=zipc,
                        std_number=mp["number_low"] or "", std_street=mp["street"], std_unit=mp["unit"],
                        std_po_box=mp["po_box"], std_city=mc["city"], std_state=mc["state"], std_zip5=mc["zip5"],
                        mailing_key_building=b or "", mailing_key_full=f or ""))

for feat in json.load(open(LOTS))["features"]:
    pr = feat["properties"]
    lot_id = f'{pr["block"]}-{pr["lot"]}'
    p = parse_street(pr.get("addr") or "", jc=True)
    spans = [(n, n) for n in p["numbers"]] or [(p["number_low"], p["number_high"])]
    for lo_, hi_ in spans:
        if p["street"] and (lot_id, p["street"], lo_, hi_, p["half"]) not in seen:
            seen.add((lot_id, p["street"], lo_, hi_, p["half"]))
            lookup.append(dict(lot_id=lot_id, street=p["street"], number_low=lo_, number_high=hi_,
                               half=int(p["half"]), corner=int(p["corner"]), proposed=int(p["proposed"]),
                               source="jct map 2026", raw=pr.get("addr")))

# ---- Known addresses the tax list doesn't carry (building known by another number)
ALIASES_KNOWN = [("13602-1.02", "MONTGOMERY ST", 561, 561, "Catherine Todd Senior Living Center (HUD lists 561 Montgomery St)"),
        ('12803-5', 'Wayne St', 89, 89, '89 Wayne St'),
        ('15004-15.01', 'Orchard St', 55, 55, '55 Orchard St'),
        ('16501-19.01', 'Bergen Ave', 725, 725, '725 Bergen Ave'),
        ('19401-19.06', 'Bergen Ave', 429, 429, '429 Bergen Ave'),
        ('21401-43', 'Ocean Ave', 716, 716, '716 Ocean Ave (HUD record)'),
        ('22402-19', 'Grant Ave', 170, 172, '170-172 Grant Ave'),
        ('2802-28', 'Lincoln St', 10, 10, '10 Lincoln St (The Manorath Residences)'),
        ('30002-3', 'Seaview Ave', 125, 125, 'Seaview Hotel (DCA licensed facility 0906-0090)'),
        ('14303-1', 'Washington St', 240, 240, "St. Mary's Residence (DCA licensed facility 0906-0035), likely"),
        # Addresses the tax list lacks, confirmed by the city's permit system (all its records for the address on one
        # parcel, 3+ records, Nov 14; internal addresses of complexes such as 445 Whiton St / Ash St)
        ('18803-11', 'Randolph Ave', 315, 315, 'city permit system: 7 records at this address on this parcel'),
        ('15601-10', 'Van Horne St', 372, 372, 'city permit system: 53 records at this address on this parcel'),
        ('15601-10', 'Van Horne St', 354, 354, 'city permit system: 3 records at this address on this parcel'),
        ('15601-10', 'Halladay St', 437, 437, 'city permit system: 3 records at this address on this parcel'),
        ('12301-1', 'Rock St', 35, 35, 'city permit system: 7 records at this address on this parcel'),
        ('23402-30', 'Wegman Pkwy', 200, 200, 'city permit system: 12 records at this address on this parcel'),
        ('7302-17', 'River Dr', 123, 123, 'city permit system: 3 records at this address on this parcel'),
        ('7302-34', 'River Dr', 20, 20, 'city permit system: 25 records at this address on this parcel'),
        ('17501-4', 'Whiton St', 437, 437, 'city permit system: 36 records at this address on this parcel'),
        ('17501-4', 'Whiton St', 435, 435, 'city permit system: 39 records at this address on this parcel'),
        ('17501-4', 'Ash St', 26, 26, 'city permit system: 37 records at this address on this parcel'),
        ('17501-4', 'Ash St', 20, 20, 'city permit system: 31 records at this address on this parcel'),
        ('17501-4', 'Ash St', 18, 18, 'city permit system: 35 records at this address on this parcel'),
        ('17501-4', 'Ash St', 24, 24, 'city permit system: 40 records at this address on this parcel'),
        ('17501-4', 'Ash St', 22, 22, 'city permit system: 40 records at this address on this parcel')]   # from the partner project property_facts_discovered.csv (permit portal / HUD records), Nov 11
for lot_id, street_raw, n, n_hi, why in ALIASES_KNOWN:
    street = parse_street(f"{n} {street_raw}", jc=True)["street"]
    lookup.append(dict(lot_id=lot_id, street=street, number_low=n, number_high=n_hi, half=0, corner=0, proposed=0,
                       source="known alias: " + why, raw=f"{n} {street}"))

# ---- Unlabeled lots on a split street, assigned to their branch by which row of the block they sit on ----
# Checked against lot shapes in lots.geojson: these blocks sit between two roadways, so each row faces one branch.
BRANCH_BY_LOT = {
    "20902-74": ("MORTON PL", "MORTON PL N", "north row of block 20902, with 38/46 Morton Pl N"),
    "20902-76": ("MORTON PL", "MORTON PL N", "north row of block 20902, with 38/46 Morton Pl N"),
    "20902-84": ("MORTON PL", "MORTON PL S", "south row of block 20902, continues lots 79-83 (37-45 Morton Pl S)"),
    "20902-85": ("MORTON PL", "MORTON PL S", "odd number; lot spans both rows of block 20902 - check"),
    "17001-57": ("PRESCOTT ST", "PRESCOTT ST N", "north row of block 17001, between 80 and 84 Prescott St N"),
    "17001-61": ("PRESCOTT ST", "PRESCOTT ST N", "north row of block 17001, continues 78-88 Prescott St N"),
    "17001-62": ("PRESCOTT ST", "PRESCOTT ST N", "north row of block 17001, continues 78-88 Prescott St N"),
    "20602-62": ("VIRGINIA TER", "VIRGINIA TER W", "west row of block 20602, next to 11 Virginia Ter W"),
}
for r in lookup:
    b = BRANCH_BY_LOT.get(r["lot_id"])
    r["branch_note"] = ""
    if b and r["street"] == b[0]:
        r["street"], r["branch_note"] = b[1], b[2]

# ---- Street-name clean-up across the whole lookup (reviewable in jc_street_names.csv) ----
SUFFIXES = {"AVE", "ST", "BLVD", "PL", "DR", "RD", "TER", "CT", "LN", "PKWY", "WAY", "PLZ", "SQ", "HWY", "CIR", "EXT", "ALY", "ROW"}
count = collections.Counter(r["street"] for r in lookup)
lots_by = collections.defaultdict(set)
for r in lookup:
    lots_by[r["street"]].add(r["lot_id"])


def split_name(s):
    m = re.match(r"^(.*?)\s+(" + "|".join(SUFFIXES) + r")(\s+[NSEW])?$", s)
    return (m.group(1), m.group(2) + (m.group(3) or "")) if m else (s, "")


by_name = collections.defaultdict(list)
for s in count:
    n, sfx = split_name(s)
    if sfx:
        by_name[n].append(s)
canon, rule = {}, {}
for s in count:
    n, sfx = split_name(s)
    m = re.match(r"^([A-D]) (.+)$", s)                       # "A WEBSTER AVE": letter from "123 A" house number
    if m and m.group(2) in count:
        canon[s], rule[s] = m.group(2), "stray letter from house number"
    elif not sfx and by_name.get(n):                          # "BALDWIN" -> "BALDWIN AVE"
        opts = sorted(by_name[n], key=lambda x: -count[x])
        if len(opts) == 1 or count[opts[0]] >= 5 * count[opts[1]]:
            canon[s], rule[s] = opts[0], "missing suffix"
    elif sfx and count[s] == 1:                               # "BRAMHALL ST" once vs "BRAMHALL AVE" 137 times
        others = sorted((o for o in by_name.get(n, []) if o != s), key=lambda x: -count[x])
        same_type = any(split_name(o)[1].split()[0] == sfx.split()[0] for o in others)  # VIRGINIA TER vs TER E/W
        if others and not same_type and count[others[0]] >= 20 and (len(others) == 1 or count[others[0]] >= 5 * count[others[1]]):
            canon[s], rule[s] = others[0], "rare suffix (1 row vs. 20+)"
for r in lookup:
    r["street_as_written"] = r["street"]
    r["street"] = canon.get(r["street"], r["street"])
with open("jc_street_names.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["street_as_standardized", "rows", "lots", "canonical_street", "change"])
    for s in sorted(count):
        w.writerow([s, count[s], len(lots_by[s]), canon.get(s, s), rule.get(s, "")])
print(f"jc_street_names.csv: {len(count):,} names, {len(canon)} mapped to a canonical street")

condo_rows = [dict(lot_id=k, **v) for k, v in sorted(condo.items())]
for name, rows in (("jc_address_lookup.csv", lookup), ("jc_mailing_addresses.csv", mailing),
                   ("jc_condo_units.csv", condo_rows)):
    with open(name, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"{name}: {len(rows):,} rows")
