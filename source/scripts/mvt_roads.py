"""Minimal Mapbox vector tile reader: pulls named road lines (transportation_name layer) from OpenFreeMap tiles
saved in a browser HAR of counselworthy.com's crash map. OpenStreetMap data, ODbL (credit OpenStreetMap contributors)."""
import gzip, math, json, sys, os, re, collections

def varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 0x7F) << s; s += 7
        if c < 0x80: return r, i

def fields(b):
    i = 0
    while i < len(b):
        k, i = varint(b, i); f, w = k >> 3, k & 7
        if w == 0: v, i = varint(b, i)
        elif w == 2:
            n, i = varint(b, i); v = b[i:i + n]; i += n
        elif w == 5: v = b[i:i + 4]; i += 4
        elif w == 1: v = b[i:i + 8]; i += 8
        else: raise ValueError(w)
        yield f, w, v

def packed(b):
    out, i = [], 0
    while i < len(b):
        v, i = varint(b, i); out.append(v)
    return out

def zz(n): return (n >> 1) ^ -(n & 1)

def value(b):
    import struct
    for f, w, v in fields(b):
        if f == 1: return v.decode("utf-8", "replace")
        if f == 2: return struct.unpack("<f", v)[0]
        if f == 3: return struct.unpack("<d", v)[0]
        if f in (4, 5): return v
        if f == 6: return zz(v)
        if f == 7: return bool(v)

def layer(b):
    name, feats, keys, vals, extent = "", [], [], [], 4096
    for f, w, v in fields(b):
        if f == 1: name = v.decode()
        elif f == 2: feats.append(v)
        elif f == 3: keys.append(v.decode())
        elif f == 4: vals.append(value(v))
        elif f == 5: extent = v
    return name, feats, keys, vals, extent

def feature(b, keys, vals):
    tags, typ, geom = [], 0, []
    for f, w, v in fields(b):
        if f == 2: tags = packed(v)
        elif f == 3: typ = v
        elif f == 4: geom = packed(v)
    props = {keys[tags[i]]: vals[tags[i + 1]] for i in range(0, len(tags), 2)}
    lines, cur, x, y, i = [], [], 0, 0, 0
    while i < len(geom):
        cmd, cnt = geom[i] & 7, geom[i] >> 3; i += 1
        if cmd == 1:
            for _ in range(cnt):
                x += zz(geom[i]); y += zz(geom[i + 1]); i += 2
                if cur: lines.append(cur)
                cur = [(x, y)]
        elif cmd == 2:
            for _ in range(cnt):
                x += zz(geom[i]); y += zz(geom[i + 1]); i += 2; cur.append((x, y))
        elif cmd == 7:
            pass
    if cur: lines.append(cur)
    return typ, props, lines

def tile_lines(path, z, tx, ty, layer_name="transportation_name"):
    b = open(path, "rb").read()
    if b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
    out = []
    for f, w, v in fields(b):
        if f != 3: continue
        name, feats, keys, vals, ext = layer(v)
        if name != layer_name: continue
        n = 2 ** z
        for fb in feats:
            typ, props, lines = feature(fb, keys, vals)
            if typ != 2: continue
            for ln in lines:
                pts = []
                for px_, py_ in ln:
                    lon = (tx + px_ / ext) / n * 360 - 180
                    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (ty + py_ / ext) / n))))
                    pts.append((round(lon, 5), round(lat, 5)))
                out.append((props, pts))
    return out

if __name__ == "__main__":
    d = sys.argv[1]; z = int(sys.argv[2])
    res = []
    for fn in sorted(os.listdir(d)):
        m = re.match(rf"{z}_(\d+)_(\d+)\.pbf$", fn)
        if m: res += tile_lines(os.path.join(d, fn), z, int(m.group(1)), int(m.group(2)))
    c = collections.Counter((p.get("name") or p.get("ref") or "") for p, _ in res)
    print(len(res)); print(c.most_common(40))
    json.dump([[p, pts] for p, pts in res], open(sys.argv[3], "w"))
