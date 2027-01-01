"""
jc_address.py - standardize Jersey City property and mailing addresses.

Standard library only. Main entry points:

    parse_street(line)  -> dict: number_low, number_high, half, street, unit, po_box, corner
    parse_city(city_field, zip_field="") -> dict: city, state, zip5
    property_key(line)  -> "123 BERGEN AVE" style key (no unit), or None
    mailing_keys(street_line, city_field, zip_field)
                        -> (building_key, full_key): building ignores suite/apt/floor,
                           full keeps it. Use full_key for portfolio grouping by default;
                           an office building's suites usually hold unrelated companies.

Conventions (USPS-style): upper case, no punctuation, suffixes abbreviated
(AVE, ST, BLVD, PL, DR, RD, TER, CT, LN, PKWY, ...), ordinals as 1ST/2ND/...,
directionals N/S/E/W except in WEST SIDE AVE, PO boxes as "PO BOX 123".
Jersey City name variants are unified: JFK / JOHN F KENNEDY -> KENNEDY,
M.L. KING / MARTIN LUTHER KING JR -> MLK, MC ADOO -> MCADOO, ST PAULS -> SAINT PAULS.
"""
import re

SUFFIX = {
    "AVENUE": "AVE", "AVE": "AVE", "AV": "AVE", "AVN": "AVE",
    "STREET": "ST", "ST": "ST", "STR": "ST", "STRT": "ST",
    "BOULEVARD": "BLVD", "BLVD": "BLVD", "BLV": "BLVD", "BL": "BLVD",
    "PLACE": "PL", "PL": "PL",
    "DRIVE": "DR", "DR": "DR", "DRV": "DR",
    "ROAD": "RD", "RD": "RD",
    "TERRACE": "TER", "TER": "TER", "TERR": "TER",
    "COURT": "CT", "CT": "CT",
    "LANE": "LN", "LN": "LN",
    "PARKWAY": "PKWY", "PKWY": "PKWY", "PKY": "PKWY",
    "HIGHWAY": "HWY", "HWY": "HWY",
    "SQUARE": "SQ", "SQ": "SQ",
    "PLAZA": "PLZ", "PLZ": "PLZ",
    "CIRCLE": "CIR", "CIR": "CIR",
    "WAY": "WAY", "ALLEY": "ALY", "ALY": "ALY", "ROW": "ROW",
    "EXTENSION": "EXT", "EXT": "EXT", "TURNPIKE": "TPKE", "TPKE": "TPKE",
}
COMPASS = {"NE", "NW", "SE", "SW", "NORTHEAST", "NORTHWEST", "SOUTHEAST", "SOUTHWEST"}
DIRS = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "N": "N", "S": "S", "E": "E", "W": "W", "SO": "S"}
ORD = {"FIRST": "1ST", "SECOND": "2ND", "THIRD": "3RD", "FOURTH": "4TH", "FIFTH": "5TH", "SIXTH": "6TH",
       "SEVENTH": "7TH", "EIGHTH": "8TH", "NINTH": "9TH", "TENTH": "10TH", "ELEVENTH": "11TH",
       "TWELFTH": "12TH", "THIRTEENTH": "13TH", "FOURTEENTH": "14TH", "FIFTEENTH": "15TH",
       "SIXTEENTH": "16TH", "SEVENTEENTH": "17TH", "EIGHTEENTH": "18TH", "NINETEENTH": "19TH", "TWENTIETH": "20TH"}
STATES = {"NEW JERSEY": "NJ", "NEW YORK": "NY", "PENNSYLVANIA": "PA", "CONNECTICUT": "CT", "FLORIDA": "FL",
          "CALIFORNIA": "CA", "TEXAS": "TX", "ILLINOIS": "IL", "MASSACHUSETTS": "MA", "MARYLAND": "MD",
          "DELAWARE": "DE", "VIRGINIA": "VA", "OHIO": "OH", "GEORGIA": "GA", "NORTH CAROLINA": "NC",
          "DISTRICT OF COLUMBIA": "DC", "WASHINGTON DC": "DC", "D C": "DC", "WASHINGTON": "WA"}
STATE_CODES = set(STATES.values()) | {"AL", "AK", "AZ", "AR", "CO", "HI", "ID", "IN", "IA", "KS", "KY", "LA", "ME",
    "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NM", "ND", "OK", "OR", "RI", "SC", "SD", "TN", "UT", "VT",
    "WV", "WI", "WY", "PR"}
# Phrase-level variants, applied to the street part after punctuation is removed
ALIASES = [
    (r"\bJOHN F(ITZGERALD)? KENNEDY\b", "KENNEDY"), (r"\bJ ?F ?K\b", "KENNEDY"), (r"\bJ F KENNEDY\b", "KENNEDY"),
    (r"\bJF KENNEDY\b", "KENNEDY"),
    (r"\bMARTIN LUTHER KING( JR)?\b", "MLK"), (r"\bM ?L ?K(ING)?\b", "MLK"), (r"\bM L KING\b", "MLK"),
    (r"\bML KING\b", "MLK"), (r"\bMARTIN L KING( JR)?\b", "MLK"), (r"\bMLK JR\b", "MLK"),
    (r"\b(DR|REV) MLK\b", "MLK"),          # "Dr Martin Luther King Jr Dr" -> MLK DR
    (r"\bMLK JUNIOR\b", "MLK"),            # "Martin Luther King Junior Dr" (city permit system, Nov 14)
    (r"\bW SIDE\b", "WEST SIDE"), (r"\bWESTSIDE\b", "WEST SIDE"),
    (r"\bMC ([A-Z])", r"MC\1"), (r"\bMAC ([A-Z])", r"MAC\1"),
    (r"\b(STATE |NJ |N J )?(ROUTE|RTE|RT|HWY|HIGHWAY) ?(\d+)\b", r"ROUTE \3"),
    (r"\b(STATE )?(HWY|HWAY|HIGHWAY) ROUTE\b", "ROUTE"), (r"\bNEW YORKBAY\b", "NEW YORK BAY"),
    (r"\bN ?Y BAY\b", "NEW YORK BAY"),
    (r"\bTONNELLE\b", "TONNELE"),            # tax list spelling; street signs say Tonnelle
    (r"\bHACKENSCK\b", "HACKENSACK"), (r"\bNINTEENTH\b", "19TH"),
    # Misspellings found by reviewing every street name in the 2026 tax list (see jc_street_names.csv)
    (r"\bKENEDY\b", "KENNEDY"), (r"\bCOMMUUNIPAW\b", "COMMUNIPAW"), (r"\bMONTICELO\b", "MONTICELLO"),
    (r"\bMONMOUNTH\b", "MONMOUTH"), (r"\bSHEAWATER\b", "SHEARWATER"), (r"\bVARCK\b", "VARICK"),
    (r"\bCOLEST\b", "COLES"), (r"\bCOTTATE\b", "COTTAGE"), (r"\bFREEMEN\b", "FREEMAN"),
    (r"\bPALUSL\b", "PAULS"), (r"\bSEIDLER\b", "SIEDLER"), (r"\bLUNDY S\b", "LUNDYS"),
    (r"\bPATERSON PLAN[DK]( R| RD)?\b", "PATERSON PLANK RD"), (r"\bPLVD\b", "BLVD"),
    (r"\bSKINNER MEM\b", "SKINNER MEMORIAL"), (r"\bC COLUMBUS\b", "COLUMBUS"),
    (r"\bCHRISTOPHER COLUMBUS\b", "COLUMBUS"), (r"\bU S ROUTE\b", "ROUTE"), (r"\bROUTE 44\b(?!\d)", "ROUTE 440"),
    (r"\bMORRIS CA\b", "MORRIS CANAL"), (r"\b(HUDSON|HUD) (RIVE|RIV|RV|R)\b", "HUDSON RIVER"),
    (r"\b(HACKENSACK|HACK) (RIV|RV|R)\b", "HACKENSACK RIVER"), (r"\bRIVER SIP\b", "RIVER"),
    (r"\bRIVER DR SO\b", "RIVER DR S"), (r"\bPEN HORN\b", "PENHORN"),
    (r"^E LINDEN AVE\b", "LINDEN AVE E"),    # the tax list writes East Linden as LINDEN AVE E
]
UNIT_RE = re.compile(
    r"(?:\b(?:APT|APARTMENT|UNIT|STE|SUITE|RM|ROOM|DEPT|BLDG|PH)\b\s*#?\s*([A-Z0-9-]+)"
    r"|#\s*([A-Z0-9-]+)"
    r"|\b(\d+(?:ST|ND|RD|TH)?)\s*(?:FL|FLR|FLOOR)\b"
    r"|\b(?:FL|FLR|FLOOR)\s*#?\s*(\d+[A-Z]?))")
PO_RE = re.compile(r"^\s*(?:P\s*O\s*B(?:OX)?|POST OFFICE BOX|POB|BOX|P\s*O\s*DRAWER)\s*#?\s*([A-Z0-9-]+)")
# House numbers: one number, or several joined by - / & AND THRU TO ("564-6", "11-13-15", "12/18", "1151 & 1155"),
# each optionally lettered ("483-B"), optionally followed by a half ("72 1/2").
_N = r"\d+(?:-?[A-Z]\b)?(?:\s*1/2\b)?"          # one number: 483, 483-B, 229 1/2
NUM_RE = re.compile(r"^(?P<nums>" + _N + r"(?:\s*(?:-|/|&|AND|THRU|TO)\s*" + _N + r")*)"
                    r"(?:\s*(?P<half>1/2|\.5))?\s+(?P<rest>.*)$")
NUM_SEP = re.compile(r"\s*(?:-|/|&|AND|THRU|TO)\s*")
# Notes that ride along in tax-list locations but are not part of the street name
NOTE_RE = re.compile(r"\b(REAR|INSIDE|INS|VAC|VACATED|ETC|RR|R O W|ROW OF|FOOT OF|COR\b.*|CORNER\b.*|WW|PROPOSED|"
                     r"EXTENDED|SUBMERGED|BED|THO|PROP)\b")
# Jersey City-only street corrections, applied to property addresses (jc=True), never to mailing addresses,
# since e.g. a Johnson Ave elsewhere is a real street. Each was checked against the tax list's blocks.
JC_ALIASES = [
    (r"^FT( OF)? ", ""),                         # "Ft. of Chapel Ave" = foot (waterfront end) of the street
    (r"^CHAPEL AVE E$", "CHAPEL AVE"),            # 190 Chapel Ave East (Port Liberte apts); no 190 on plain Chapel Ave
    (r"^JOHNSON AVE$", "JOHNSTON AVE"),           # block 15802 is on Johnston Ave
    (r"^PHILIP ST$", "PHILLIP ST"),               # block 21504 is on Phillip St
    (r"^MEADE AVE$", "MEAD AVE"),                 # blocks 9103/9104 adjoin; "Mead Ave" is the listed spelling
    (r"^INGWERSON PL$", "INGWERSEN PL"),          # same block 15201; spelling not verified
    (r"^ROUTE 339$", "ROUTE 139"),                # block 6805 sits among the Route 139 blocks
    (r"\bCAVEN PT\b", "CAVEN POINT"),             # CAVEN PT RD -> CAVEN POINT RD
    (r"^PT OF ", ""),                             # "PT OF LIBERTY PARK" = part of
    (r"^(CENTRAL R ?R|CEN R ?R|C R ?R)\b.*$", "CENTRAL RR"),   # Central Railroad right-of-way
    (r"^P?LOTS?$", ""),                           # "INSIDE LOT(S)" is not a street
    (r"^VARIOUS$", ""),                           # placeholder for parcels in several places
]


def _clean(s):
    s = (s or "").upper()
    s = s.replace("&", " & ")
    s = re.sub(r"(\d)\.5\b", r"\1 1/2", s)            # 72.5 -> 72 1/2 before dots go
    s = re.sub(r"(?<=\d)\s*1/2\b", " 1/2", s)
    s = re.sub(r"%|C/O\b|\bATTN\b.*$", " ", s)          # care-of / attention text is not the address
    s = re.sub(r"[.,;:'\"()]", " ", s)
    s = s.replace("#", " # ")
    return " ".join(s.split())


def _street(tokens):
    """Normalize the street-name tokens (after the house number)."""
    out = []
    n = len(tokens)
    for i, t in enumerate(tokens):
        if t in ORD:
            t = ORD[t]
        elif t in ("TH", "ND", "RD") and out and re.fullmatch(r"\d+", out[-1]):
            out[-1] = out[-1] + t          # "5 TH AVE" -> 5TH AVE
            continue
        elif t == "ST" and out and re.fullmatch(r"\d+", out[-1]) and i + 1 < n and tokens[i + 1] in SUFFIX:
            out[-1] = out[-1] + t          # "1 ST AVE" -> 1ST AVE (but "5 ST" stays a street, made 5TH ST below)
            continue
        out.append(t)
    # Ordinal numbers written without a suffix: "5 ST" is 5TH ST
    for i in range(len(out) - 1):
        if re.fullmatch(r"\d+", out[i]) and out[i + 1] in SUFFIX and (i == 0 or out[i - 1] in DIRS):
            k = int(out[i])
            sfx = "TH" if 10 <= k % 100 <= 20 else {1: "ST", 2: "ND", 3: "RD"}.get(k % 10, "TH")
            out[i] = f"{k}{sfx}"
    # ST at the start followed by more words is SAINT (ST PAULS AVE)
    if len(out) >= 3 and out[0] == "ST":
        out[0] = "SAINT"
    # Tax-list notes after the suffix ("GARFIELD AVE C R R", "KENNEDY BLVD 51 JS", "PALISADE AVE 23 SOUTH"):
    # keep the name through its first suffix, plus one direction (LINDEN AVE E, MORTON PL N)
    for i in range(1, len(out) - 1):
        nxt = out[i + 1]
        if out[i] in SUFFIX and out[i - 1] not in ("ST",) and nxt not in SUFFIX and nxt not in ("OF",) \
                and not (out[i] in ("HWY", "HIGHWAY") or re.fullmatch(r"\d+", nxt) and out[i] in ("HWY", "HIGHWAY")):
            keep = i + 1
            if nxt in DIRS or nxt in COMPASS:
                keep += 1
            out = out[:keep]
            break
    # Suffix: the last suffix-like token, unless the name would be empty
    if len(out) >= 2 and out[-1] in SUFFIX:
        out[-1] = SUFFIX[out[-1]]
    elif len(out) >= 3 and out[-2] in SUFFIX and out[-1] in DIRS:      # "BOULEVARD EAST", "RIVER DR SO"
        out[-2] = SUFFIX[out[-2]]; out[-1] = DIRS[out[-1]]
    # Leading directional (but WEST SIDE AVE is a name)
    if len(out) >= 3 and out[0] in DIRS and not (out[0] == "WEST" and out[1] == "SIDE"):
        out[0] = DIRS[out[0]]
    s = " ".join(out)
    for pat, rep in ALIASES:
        s = re.sub(pat, rep, s)
    return " ".join(s.split())


def parse_street(line, jc=False):
    raw = line or ""
    pre = raw
    corner_hint = False
    if jc:
        # Tax-list locations join streets with commas, hyphens, "/" and "TO": "JERSEY,COLES&12 ST.",
        # "PACIFIC AVE-GRAND", "BROWN PL TO GATES", "CORN OF SUMMIT & ACADEMY". Treat them as corners.
        pre = re.sub(r"(?i)\s*\ba\s*/?\s*k\s*/?\s*a\b.*$", "", pre)          # "SUMMIT A/K/A 55 VROOM": first name
        pre = re.sub(r"(?i)^\s*(corn|corner|cor)\.? of\s+", "", pre)
        corner_hint = pre != raw
        pre = re.sub(r"(?<=[A-Za-z.])\s*,\s*(?=[A-Za-z])", " & ", pre)
        pre = re.sub(r"(?<=[A-Za-z.])\s*-\s*(?=[A-Za-z]{2})", " & ", pre)
        pre = re.sub(r"(?i)\s+to\s+(?=[A-Za-z])", " & ", pre)
        pre = re.sub(r"(?<=[A-Za-z.])/", " ", pre)     # "PALISADE AV/23 SOUTH", but keep "320 1/2"
    s = _clean(pre)
    res = dict(raw=raw, number_low=None, number_high=None, number_text="", half=False, street="", unit="",
               po_box="", corner=False, numbers=[], proposed=bool(re.search(r"(?i)\bprop(osed)?\b", raw)))
    if not s:
        return res
    m = PO_RE.match(s)
    if m:
        res["po_box"] = m.group(1)
        return res
    # a PO box after a street ("520 US HWY 22E PO BOX 6872", "1035 PARKWAY AVE BOX 616"): mail goes to the box
    m = re.search(r"\b(?:P\s*O\s*B(?:OX)?|POST OFFICE BOX|BOX)\s*#?\s*(\d+)\b", s)
    if m and not jc:
        res["po_box"] = m.group(1)
        return res
    units = []
    def take(m):
        u = next(g for g in m.groups() if g)
        u = re.sub(r"^(STE|SUITE|APT|UNIT|RM|ROOM|FLR|FL|PH)(?=\w)", "", u)   # "#STE418" -> 418
        u = re.sub(r"^(\d+)(ST|ND|RD|TH)$", r"\1", u)                        # "36TH" floor -> 36
        units.append(u)
        return " "
    s = " ".join(UNIT_RE.sub(take, s).split())
    res["unit"] = " ".join(units)
    # "234-10TH ST" / "639- 6TH AVE" = 234 10th St; "68/ FALCON RD" = 68 Falcon Rd
    s = re.sub(r"^(\d+)\s*[-/]\s*(?=\d+(?:ST|ND|RD|TH)\b)", r"\1 ", s)
    s = re.sub(r"^(\d+)\s*/\s+(?=[A-Z])", r"\1 ", s)
    s = re.sub(r"^(\d+)\s*-\s*(?=(" + "|".join(ORD) + r")\b)", r"\1 ", s)    # "377-SEVENTH ST"
    # letter O typed for zero inside numbers ("1OO DUDLEY", "11OTH AVE"), and "8HT" for 8TH
    s = re.sub(r"\b\d+O[O\d]*(?=\b|TH\b)|\b\d*O\d+[O\d]*\b", lambda m: m.group(0).replace("O", "0"), s)
    s = re.sub(r"\b(\d+)HT\b", r"\1TH", s)
    s = re.sub(r"^(\d+)(?=[A-Z]{3,})", r"\1 ", s)                              # "939SUMMIT AVE"
    m = NUM_RE.match(s)
    if m:
        nums, half, rest = m.group("nums"), m.group("half"), m.group("rest")
        if re.match(r"^\d+\s*1/2\b", nums):
            half = half or "1/2"
        parts = re.findall(r"\d+", re.sub(r"\s*1/2\b", "", nums))
        first = parts[0]
        # an abbreviated later number borrows the first one's leading digits: 564-6 -> 566
        vals = [int(p if len(p) >= len(first) else first[: len(first) - len(p)] + p) for p in parts]
        # The number as written, for mailing keys: "101-21" at Shearwater Ct is building 101, unit 21
        res["number_text"] = NUM_SEP.sub("-", re.sub(r"\s*1/2\b", "½", nums).replace(" ", "")).replace("½", " 1/2") \
            + (" 1/2" if half and "1/2" not in nums else "")
        res["number_low"], res["number_high"] = min(vals), max(vals)
        # "55&35", "1151 & 1155", "11-13-15": a list of separate addresses, not a span of numbers
        if re.search(r"&|\bAND\b", nums) or len(vals) >= 3:
            res["numbers"] = sorted(set(vals))
        res["half"] = bool(half)
        s = rest
    toks = s.split()
    for i in range(1, len(toks) - 1):
        if toks[i] in SUFFIX and toks[i + 1] not in SUFFIX and toks[i] not in ("HWY", "HIGHWAY") and toks[i - 1] != "ST":
            tail = toks[i + 1:]
            if tail and (tail[0] in DIRS or tail[0] in COMPASS):
                tail = tail[1:]
            if tail and len(tail) <= 3 and all(len(t) <= 12 for t in tail) \
                    and (any(re.search(r"\d", t) for t in tail) or all(len(t) == 1 for t in tail)) \
                    and not (len(tail) == 1 and tail[0] in DIRS):
                res["unit"] = " ".join(filter(None, [res["unit"]] + tail))
            break
    if corner_hint:
        res["corner"] = True
    if " & " in s or " AND " in s:
        res["corner"] = True
        s = re.split(r" & | AND ", s)[0]
    s = " ".join(NOTE_RE.sub(" ", s).split())
    res["street"] = _street(s.split())
    if jc:
        for pat, rep in JC_ALIASES:
            res["street"] = re.sub(pat, rep, res["street"])
    return res


def property_key(line):
    p = parse_street(line, jc=True)
    if p["number_low"] is None or not p["street"]:
        return None
    return f'{p["number_low"]}{" 1/2" if p["half"] else ""} {p["street"]}'


def parse_city(city_field, zip_field=""):
    c = _clean(city_field)
    zip5 = ""
    z = re.search(r"\b(\d{5})(?:-?\d{4})?\b", f"{zip_field} {c}")
    if z:
        zip5 = z.group(1)
    c = re.sub(r"\b\d{5}(?:-?\d{4})?\b", " ", c).strip()
    state = ""
    for name, code in sorted(STATES.items(), key=lambda kv: -len(kv[0])):
        if c.endswith(" " + name) and name != "WASHINGTON":
            state, c = code, c[: -len(name)].strip(); break
    if not state:
        m = re.search(r"\b([A-Z]) ?([A-Z])$", c)
        if m and (m.group(1) + m.group(2)) in STATE_CODES:
            state, c = m.group(1) + m.group(2), c[: m.start()].strip()
    return dict(city=" ".join(c.split()), state=state, zip5=zip5)


def _unit_key(u):
    """One spelling per suite: "STE-15", "#STE 15", "S-301", "SUITE 1", "-415" -> 15, 301, 1, 415."""
    u = (u or "").strip()
    prev = None
    while u and u != prev:
        prev = u
        u = re.sub(r"^(?:STE|SUITE|ST|S|UNIT|APT|RM|ROOM)\b\s*[-#.]?\s*(?=[A-Z0-9])|^(?:STE|SUITE)(?=\d)|^[-#.\s]+", "", u)
    return u


def mailing_keys(street_line, city_field="", zip_field=""):
    # Suite written without a space or as a bare "S": "401 HACKENSACK AVE.STE301", "401 HACKENSACK AVE, S 301"
    street_line = re.sub(r"(?<=[A-Z.,])\s*\bSTE(?=\d)|(?<=[.])STE(?=\s*\d)", " STE ", street_line or "")
    street_line = re.sub(r",\s*S\.?\s+(?=\d)", ", STE ", street_line)
    street_line = re.sub(r"(?i),\s*ST\.?\s+(?=\d+\s*$)", ", STE ", street_line)    # "10 UNDERWOOD PL.,ST 15"
    # Office plazas written many ways: "1000 PLAZA 2 FL10 HARBORS", "1000 PLAZA TWO,#10TH FL.", "100O PLAZA 2, 10 FL"
    m = re.match(r"^\s*(100O|\d+)\s+PLAZA\s+(ONE|TWO|THREE|FOUR|FIVE|SIX|TEN|\d+)\b(.*)$", street_line.upper())
    if m:
        words = {"ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5", "SIX": "6", "TEN": "10"}
        num = m.group(1).replace("O", "0")
        plaza = {v: k for k, v in words.items()}.get(m.group(2), m.group(2))   # spelled out, so it isn't read as a unit
        rest = m.group(3)
        fl = re.search(r"(\d+)\s*(?:ST|ND|RD|TH)?\s*(?:FL|FLR|FLOOR)|\b(?:FL|FLR|FLOOR)\.?\s*(\d+)|#\s*(\d+)", rest)
        ste = re.search(r"\b(?:SUITE|STE)\.?\s*#?\s*([A-Z0-9-]+)", rest)
        street_line = f"{num} PLAZA {plaza}" + (f" STE {ste.group(1)}" if ste else
                                                 f" FL {next(g for g in fl.groups() if g)}" if fl else "")
    p = parse_street(street_line)
    c = parse_city(city_field, zip_field)
    where = c["zip5"] or f'{c["city"]} {c["state"]}'.strip()
    if p["po_box"]:
        k = f'PO BOX {p["po_box"]}|{where}'
        return k, k
    if p["number_low"] is None and not p["street"]:
        return None, None
    # Keep the number exactly as written: in mailing addresses "101-21" is usually building-unit, not a range,
    # and collapsing it would merge different condo owners into one "portfolio".
    num = p["number_text"]
    building = f'{num} {p["street"]}'.strip() + f"|{where}"
    unit = _unit_key(p["unit"])
    full = building + (f'|{unit}' if unit else "")
    return building, full


if __name__ == "__main__":
    tests = [
        ("100 Warren St", "100 WARREN ST"), ("2321 John F Kennedy Blvd", "2321 KENNEDY BLVD"),
        ("2474 KENNEDY BLVD.", "2474 KENNEDY BLVD"), ("301 M.L. KING DRIVE", "301 MLK DR"),
        ("301 Martin Luther King Jr Dr", "301 MLK DR"), ("571 W Side Ave", "571 WEST SIDE AVE"),
        ("571 WEST SIDE AVE.", "571 WEST SIDE AVE"), ("366 5th St", "366 5TH ST"), ("366 FIFTH ST.", "366 5TH ST"),
        ("72.5 ROMAINE AVENUE", "72 1/2 ROMAINE AVE"), ("320 1/2 Webster Ave", "320 1/2 WEBSTER AVE"),
        ("144 MC ADOO AVE.", "144 MCADOO AVE"), ("33 EMERSON AV.", "33 EMERSON AVE"),
        ("88 W 56TH ST", "88 W 56TH ST"), ("20 ST. PAULS AVE.", "20 SAINT PAULS AVE"),
        ("320 ROUTE 440", "320 ROUTE 440"), ("564-6 WEST SIDE AVE.", "564 WEST SIDE AVE"),
        ("483-B LIBERTY AVE", "483 LIBERTY AVE"),
        ("1151 & 1155 SUMMIT AVE", "1151 SUMMIT AVE"), ("12 NELSON AVE REAR", "12 NELSON AVE"),
        ("2900 Tonnelle Ave", "2900 TONNELE AVE"), ("366 5 St", "366 5TH ST"), ("124 W 34 STREET", "124 W 34TH ST"),
        ("10 1 ST AVE", "10 1ST AVE"), ("301 Dr Martin Luther King Jr Dr", "301 MLK DR"),
        ("301 Martin L King Dr", "301 MLK DR"), ("2474 J.F.K. Blvd", "2474 KENNEDY BLVD"),
        ("190 CHAPEL AVE. EAST", "190 CHAPEL AVE"), ("179 PHILIP ST.", "179 PHILLIP ST"), ("334 ROUTE 339", "334 ROUTE 139"),
        ("86 BROADMAN PKY. INS. 102", "86 BROADMAN PKWY"), ("12 DANFORTH AVE. THO", "12 DANFORTH AVE"),
        ("78 GARFIELD AV.CEN. R.R", "78 GARFIELD AVE"), ("72 GARFIELD AVE. C.R.R", "72 GARFIELD AVE"),
        ("2895 KENNEDY BLVD (51 JS)", "2895 KENNEDY BLVD"), ("40 JOURNAL SQ. (1-17 JS)", "40 JOURNAL SQ"),
        ("555 PALISADE AV/23 SOUTH", "555 PALISADE AVE"),
        ("30 PARK LANE NORTH", "30 PARK LN N"), ("10 LINDEN AVE E", "10 LINDEN AVE E"),
        ("100 SIP AVE", "100 SIP AVE"), ("11-13-15 GARDNER AVE", "11 GARDNER AVE"),
        ("169-175-177 OCEAN AVE.", "169 OCEAN AVE"), ("229 1/2-231 MONTICELLO AVE", "229 1/2 MONTICELLO AVE"),
        ("324 1/2-324 1/2 7TH ST", "324 1/2 7TH ST"), ("234-10TH ST", "234 10TH ST"), ("639- 6TH. AVE.", "639 6TH AVE"),
        ("68/ FALCON ROAD", "68 FALCON RD"), ("377-SEVENTH ST.", "377 7TH ST"), ("939SUMMIT AVE.", "939 SUMMIT AVE"), ("1OO DUDLEY ST", "100 DUDLEY ST"),
        ("788 11OTH AVE", "788 110TH AVE"), ("211 8HT ST.", "211 8TH ST"), ("1617 8OTH STREET", "1617 80TH ST"),
        ("38 MORTON PL. N.", "38 MORTON PL N"), ("45 MORTON PL. S.", "45 MORTON PL S"), ("80 PRESCOTT ST N.", "80 PRESCOTT ST N"),
        ("10 VIRGINIA TERRACE E.", "10 VIRGINIA TER E"), ("11 VIRGINIA TERRACE W.", "11 VIRGINIA TER W"), ("12/18 AUDUBON AVE.", "12 AUDUBON AVE"), ("7-5-3 BAYVIEW AVE", "3 BAYVIEW AVE"), ("123 TOWN SQUARE PL", "123 TOWN SQUARE PL"),
        ("1 UNIVERSITY PLACE BLVD", "1 UNIVERSITY PLACE BLVD"),
    ]
    bad = 0
    for raw, want in tests:
        got = property_key(raw)
        if got != want:
            bad += 1; print(f"FAIL {raw!r}: got {got!r}, want {want!r}")
    p = parse_street("564-6 WEST SIDE AVE."); assert (p["number_low"], p["number_high"]) == (564, 566), p
    p = parse_street("169-175-177 OCEAN AVE."); assert (p["number_low"], p["number_high"]) == (169, 177), p
    p = parse_street("12/18 AUDUBON AVE."); assert (p["number_low"], p["number_high"]) == (12, 18), p
    assert parse_street("55&35 RIVER DR.", jc=True)["numbers"] == [35, 55]
    assert parse_street("564-6 WEST SIDE AVE.")["numbers"] == []
    p = parse_street("148-150 VIRGINIA AVE"); assert (p["number_low"], p["number_high"]) == (148, 150), p
    mk = [mailing_keys("P.O.BOX 4742", "JERSEY CITY, N.J.", "07304"), mailing_keys("PO BOX 4742", "JERSEY CITY,  NJ", "07304-0742"),
          mailing_keys("P. O. BOX 4742", "JERSEY CITY, NEW JERSEY", "07304")]
    assert len({k[0] for k in mk}) == 1, mk
    J = lambda x: parse_street(x, jc=True)["street"]
    jc_names = {"BROWN PL TO GATES": "BROWN PL", "BROWN PL.TO LINDEN": "BROWN PL", "HENRY STREET - REAR": "HENRY ST",
                "CORN OF SUMMIT & ACADEMY": "SUMMIT", "JERSEY,COLES&12 ST.": "JERSEY", "PACIFIC AVE-GRAND": "PACIFIC AVE",
                "INS AUDREY ZAPP DRIVE": "AUDREY ZAPP DR", "AUDREY ZAPP DRIVE (INS)": "AUDREY ZAPP DR",
                "JERSEY AVE. INS.": "JERSEY AVE", "JERSEY AVE EXTENDED": "JERSEY AVE", "INS.CAVEN PT.RD.": "CAVEN POINT RD",
                "INS. DUNCAN AVENUE": "DUNCAN AVE", "HWY.RT. 185": "ROUTE 185", "PROPOSED ROUTE 185": "ROUTE 185",
                "HACKENSACK RIV.SIP": "HACKENSACK RIVER", "NEW YORKBAY SUBMERGED": "NEW YORK BAY",
                "MORRIS CANAL BED": "MORRIS CANAL", "CENTRAL R.R.ETCWESTI": "CENTRAL RR", "CENTRAL R R INS": "CENTRAL RR",
                "INSIDE LOTS": "", "INSIDE LOT": "", "MAIN STEM": "MAIN STEM",
                "STATE HWAY ROUTE 440": "ROUTE 440", "PROP STEGMAN BLVD": "STEGMAN BLVD", "N Y BAY": "NEW YORK BAY", "VARIOUS": ""}
    for raw, want in jc_names.items():
        got = J(raw)
        if got != want:
            bad += 1; print(f"FAIL jc {raw!r}: got {got!r}, want {want!r}")
    assert parse_street("CORN OF SUMMIT & ACADEMY", jc=True)["corner"]
    assert parse_street("PROP STEGMAN BLVD", jc=True)["proposed"] and not parse_street("12 STEGMAN PKWY", jc=True)["proposed"]
    for raw, want in {"HACKENSACK RIV.SIP": "HACKENSACK RIVER", "PT OF LIBERTY PARK": "LIBERTY PARK",
                      "SUMMIT A/K/A 55 VROOM": "SUMMIT", "HAMPTON CT TER": "HAMPTON CT TER"}.items():
        if J(raw) != want:
            bad += 1; print(f"FAIL jc {raw!r}: got {J(raw)!r}, want {want!r}")
    assert mailing_keys("185 US HIGHWAY 46", "", "07006")[0] == "185 US ROUTE 46|07006", mailing_keys("185 US HIGHWAY 46", "", "07006")
    assert mailing_keys("6006 6TH AVE. NW.", "SEATTLE, WA", "98107")[0] == "6006 6TH AVE NW|98107"
    assert mailing_keys("45 RIVER DR SO.UNIT 2906", "JERSEY CITY, NJ", "07310")[1] == "45 RIVER DR S|07310|2906"
    assert mailing_keys("4030 MOORPARK AVE. RM114", "SAN JOSE, CA", "95117")[1] == "4030 MOORPARK AVE|95117|RM114"
    assert mailing_keys("520 US HWY 22E.PO BOX6872", "BRIDGEWATER, NJ", "08807")[0] == \
           mailing_keys("P.O. BOX 6872", "BRIDGEWATER, NJ", "08807")[0] == "PO BOX 6872|08807"
    assert mailing_keys("277 GRAND ST. C", "JERSEY CITY, NJ", "07302")[1] == "277 GRAND ST|07302|C"
    assert mailing_keys("207-87 W.SHEARWATER CT.8G", "JERSEY CITY, NJ", "07305")[1] == "207-87 W SHEARWATER CT|07305|8G"
    assert mailing_keys("12 JOHNSON AVE", "TEANECK, NJ", "07666")[0] == "12 JOHNSON AVE|07666"   # no JC fixes in mail
    assert mailing_keys("101-21 E. SHEARWATER CT.", "JERSEY CITY, NJ", "07305") != \
           mailing_keys("101-22 E. SHEARWATER CT.", "JERSEY CITY, NJ", "07305")
    y = [mailing_keys(v, "JERSEY CITY, NJ", "07311")[1] for v in
         ("1000 PLAZA 2, 10 FL", "1000 PLAZA TWO FL10 HARBO", "100O PLAZA 2 FL10 HARBORS", "1000 PLAZA TWO,#10TH FL.")]
    assert len(set(y)) == 1, y
    x = [mailing_keys(v, "HACKENSACK, NJ", "07601")[1] for v in
         ("401 HACKENSACK AVE, S 301", "401 HACKENSACK AVE.STE301", "401 HACKENSACK AVE #301", "401 HACKENSACK AVE SUITE 301")]
    assert len(set(x)) == 1, x
    a = mailing_keys("7 GLENWOOD AVE., #STE418", "EAST ORANGE, NJ", "07017")
    b = mailing_keys("7 GLENWOOD AVENUE SUITE 418", "EAST ORANGE NJ", "07017")
    assert a == b, (a, b)
    c = mailing_keys("295 MADISON AVE, 36 FL", "NEW YORK, NY", "10017")
    d = mailing_keys("295 MADISON AVENUE 36TH FLOOR", "NEW YORK NY", "10017")
    assert c == d, (c, d)
    print(f"{len(tests) - bad}/{len(tests)} street tests passed; mailing-key tests passed")


# Spelling fixes for DISPLAYED tax-list addresses (lot addresses on the map and in every output).
# Reviewed Nov 24, 2026 from an alphabetical list of every street name (street_typo_candidates_2026-11-24.csv).
# Only clear misspellings; real look-alike streets (Marin/Marion, Bryan/Bryant, Woodland/Woodlawn,
# Fayette/Lafayette, Van Reipen/Van Reypen, Garrison/Harrison) are left alone.
DISPLAY_FIXES = [
    (r"\bMONTICELO\b", "MONTICELLO"), (r"\bCOMMUUNIPAW\b", "COMMUNIPAW"), (r"\bKENEDY\b", "KENNEDY"),
    (r"\bMONMOUNTH\b", "MONMOUTH"), (r"\bHACKENSCK\b", "HACKENSACK"), (r"\bCOLEST\b", "COLES"),
    (r"\bPATERSON PLAND\b", "PATERSON PLANK"), (r"\bINGWERSON\b", "INGWERSEN"), (r"\bEAST VIEW CT\b", "EASTVIEW CT"),
    (r"\bROUTE 44\b(?!\d)", "ROUTE 440"), (r"\bROUTE 339\b", "ROUTE 139"), (r"^JOHNSON AVE\b", "JOHNSTON AVE"),
    (r"\bTONNELE\b", "TONNELLE"),           # street signs and NJDOT say Tonnelle; the tax list writes TONNELE
    (r"\bSHEAWATER\b", "SHEARWATER"), (r"\bVARCK\b", "VARICK"), (r"\bCOTTATE\b", "COTTAGE"), (r"\bFREEMEN\b", "FREEMAN"),
    (r"\bPALUSL\b", "PAULS"),
]
_DF = [(re.compile(p), r) for p, r in DISPLAY_FIXES]


def display_fix(addr):
    """Correct known misspellings in a tax-list address for display, keeping its own format otherwise."""
    s = addr or ""
    for p, r in _DF:
        s = p.sub(r, s)
    return s
