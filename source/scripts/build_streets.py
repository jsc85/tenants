"""Jersey City street lines for the map's base layer.
Source: OpenStreetMap (ODbL, (c) OpenStreetMap contributors) via OpenFreeMap vector tiles, zoom 14, 28 tiles fetched once
(2026-11-25, honest User-Agent, 1 s pause) into roads_osm/tiles/. Keeps the 'transportation' layer's streets and highways
(not paths, service alleys, rail or ferries), clips them to the ward outlines and simplifies them to about 2 m.
Output: roads_osm/jc_streets_2026-11-25.json = {"major": [[lng,lat,...], ...], "minor": [...]}  (flat coordinate lists)."""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "traffic"))
from mvt_roads import tile_lines
HERE = os.path.dirname(os.path.abspath(__file__))
MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_construction", "primary_construction"}
MINOR = {"minor", "minor_construction"}
wards = json.load(open(os.path.join(HERE, "..", "map_wards.json")))
polys = [w["pts"] for w in wards.values()]
def inside(x, y):
    for p in polys:
        c = False; j = len(p) - 1
        for i in range(len(p)):
            xi, yi = p[i]; xj, yj = p[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
            j = i
        if c: return True
    return False
def simplify(pts, tol=0.00002):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dx, dy = b[0] - a[0], b[1] - a[1]; L = (dx * dx + dy * dy) ** .5 or 1e-12
    i, d = max(((k, abs(dy * (p[0] - a[0]) - dx * (p[1] - a[1])) / L) for k, p in enumerate(pts[1:-1], 1)), key=lambda t: t[1])
    return simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol) if d > tol else [a, b]
out = {"major": [], "minor": []}; seen = set()
for fn in sorted(os.listdir(os.path.join(HERE, "tiles"))):
    m = re.match(r"14_(\d+)_(\d+)\.pbf$", fn)
    if not m: continue
    for props, pts in tile_lines(os.path.join(HERE, "tiles", fn), 14, int(m.group(1)), int(m.group(2)), "transportation"):
        cls = props.get("class"); k = "major" if cls in MAJOR else "minor" if cls in MINOR else None
        if not k: continue
        run = []
        for p in pts + [None]:
            if p is not None and inside(*p): run.append(p); continue
            if len(run) >= 2:
                s = simplify(run); key = tuple(s)
                if key not in seen: seen.add(key); out[k].append([c for q in s for c in q])
            run = []
json.dump(out, open(os.path.join(HERE, "jc_streets_2026-11-25.json"), "w"), separators=(",", ":"))
print({k: (len(v), sum(len(x) for x in v) // 2) for k, v in out.items()}, os.path.getsize(os.path.join(HERE, "jc_streets_2026-11-25.json")))
