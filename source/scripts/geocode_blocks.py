"""
Geocode "N block of Street", intersections and street names in Jersey City from our own lot data (no outside service).

  block          "100 block of New York Avenue": center of the lots numbered 100-199 on that street (falls back to the
                 house number in geocode_address, then to the nearest numbered lot on the street)
  intersection   "Newark Ave & Jersey Ave": midpoint of the closest pair of lots, one on each street
  street or area center of all lots on the street (low precision: says so)

Usage:   python geocode_blocks.py <input.csv> [lots.geojson] [output.csv]
Reads:   jc_address_lookup.csv (lot addresses), jc_address.py (street standardization)
Output:  the input with latitude, longitude, geocode_method, geocode_precision_m (rough), geocode_note filled
"""
import collections, csv, json, math, re, sys
from jc_address import parse_street

SRC = sys.argv[1]
GEO = sys.argv[2] if len(sys.argv) > 2 else "lots.geojson"
OUT = sys.argv[3] if len(sys.argv) > 3 else SRC.rsplit(".", 1)[0] + "_geocoded.csv"


def centroid(geom):
    pts = []
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for poly in polys:
        pts += poly[0]
    return (sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)) if pts else None


def key(b, l):
    s = lambda x: re.sub(r"\.0+$", "", str(x).strip())
    return f"{s(b)}-{s(l)}"


cent = {}
for f in json.load(open(GEO))["features"]:
    p = f["properties"]
    c = centroid(f["geometry"]) if f.get("geometry") else None
    if c:
        cent[key(p["block"], p["lot"])] = c

by_street = collections.defaultdict(list)          # street -> [(low, high, lat, lng)]
for r in csv.DictReader(open("jc_address_lookup.csv", encoding="utf-8")):
    c = cent.get(r["lot_id"])
    if not c:
        continue
    lo, hi = int(r["number_low"] or 0), int(r["number_high"] or r["number_low"] or 0)
    by_street[r["street"]].append((lo, hi, c[0], c[1]))


HOODS = r"(West Side|Journal Square|Downtown|The Heights|Heights|Greenville|Bergen[- ]Lafayette|McGinley Square|Hilltop|" \
        r"Paulus Hook|Hamilton Park|Harsimus|Newport|Liberty Harbor|Marion|Lafayette|Society Hill|Country Village|" \
        r"Droyers Point|West Bergen|Bergen Hill|Jersey City)$"
import difflib
_ALL = None


def street_of(text):
    """Standardize a street name the way the lookup does ('New York Avenue' -> 'NEW YORK AVE')."""
    global _ALL
    t = re.sub(r"\s+", " ", text.strip())
    t = re.sub(r"\s*#\s*$", "", t).replace("'", "").replace("’", "")
    t = re.sub(r"^Journal Square Plaza\b", "Journal Sq", t, flags=re.I)
    for _ in range(2):
        t = re.sub(r"\s+" + HOODS, "", t, flags=re.I).strip()
    s = _street_of(t)
    if s:
        return s
    try:                                                  # spelling variants: same street type, close core name
        p = parse_street("1 " + t, jc=True)
        cand = p.get("street") if isinstance(p, dict) else None
    except Exception:
        cand = None
    if cand:
        _ALL = _ALL or sorted(by_street)
        typ = cand.rsplit(" ", 1)[-1]
        same = [x for x in _ALL if x.rsplit(" ", 1)[-1] == typ]
        m = difflib.get_close_matches(cand, same, n=1, cutoff=0.85)
        if m:
            return m[0]
    return None


def _street_of(t):
    for cand in (f"1 {t}", t):
        try:
            p = parse_street(cand, jc=True)
        except Exception:
            p = None
        s = p.get("street") if isinstance(p, dict) else (p[1] if isinstance(p, tuple) and len(p) > 1 else None)
        if s and s in by_street:
            return s
    u = t.upper()
    for s in by_street:                                   # last resort: exact core-name match
        if s.split()[0] == u.split()[0] and len(u.split()) and s.rsplit(" ", 1)[0] == u.rsplit(" ", 1)[0]:
            return s
    return None


def mean(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def dist(a, b):
    return math.hypot((a[0] - b[0]) * 111000, (a[1] - b[1]) * 84000)


rows = list(csv.DictReader(open(SRC, encoding="utf-8")))
cols = list(rows[0]) + [c for c in ("geocode_method", "geocode_precision_m", "geocode_note") if c not in rows[0]]
stats = collections.Counter()
for r in rows:
    loc, kind = r["block_location"].strip(), r["kind"]
    lat = lng = None; method = note = ""; prec = ""
    m = re.match(r"^(\d+)\s+block of\s+(.+)$", loc, re.I)
    if m:
        n, st = int(m.group(1)), street_of(m.group(2))
        if st:
            hits = [(a, b) for lo, hi, a, b in by_street[st] if n <= lo <= n + 99 or n <= hi <= n + 99]
            if hits:
                lat, lng = mean(hits); method, prec = f"center of {len(hits)} lots numbered {n}-{n + 99} on {st}", 80
            else:
                near = sorted(by_street[st], key=lambda x: abs((x[0] + x[1]) / 2 - (n + 50)))[:3]
                if near:
                    lat, lng = mean([(a, b) for _, _, a, b in near]); prec = 200
                    method = f"nearest numbered lots on {st} (no lot numbered {n}-{n + 99})"
        else:
            note = ("county route number, not a street name" if re.match(r"County Road", m.group(2), re.I)
                    else f"street not found: {m.group(2)}")
    elif kind == "intersection" or "&" in loc or " and " in loc.lower():
        parts = re.split(r"\s*(?:&|\band\b|/|@)\s*", r.get("geocode_address") or loc, flags=re.I)
        sts = [street_of(p) for p in parts if p.strip()][:2]
        if len(sts) == 2 and all(sts) and sts[0] != sts[1]:
            A = [(a, b) for _, _, a, b in by_street[sts[0]]]; B = [(a, b) for _, _, a, b in by_street[sts[1]]]
            best = min(((dist(p, q), p, q) for p in A for q in B), default=None)
            if best and best[0] < 250:
                lat, lng = mean([best[1], best[2]]); method, prec = f"closest lots on {sts[0]} and {sts[1]}", 60
            elif best:
                note = f"{sts[0]} and {sts[1]} don't come within 250 m in our lots"
        else:
            note = "could not read both streets: " + "; ".join(f"{p} -> {s}" for p, s in zip(parts, sts))
    else:
        st = street_of(r.get("geocode_address") or loc)
        if st:
            pts = [(a, b) for _, _, a, b in by_street[st]]
            lat, lng = mean(pts); method, prec = f"center of all {len(pts)} lots on {st} (street-level only)", 1000
        else:
            note = "place or area name, not a street"
    if lat:
        r["latitude"], r["longitude"] = f"{lat:.6f}", f"{lng:.6f}"
        stats[kind + ": found"] += 1
    else:
        stats[kind + ": not found"] += 1
    r["geocode_method"], r["geocode_precision_m"], r["geocode_note"] = method, prec, note
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(OUT, dict(stats))
