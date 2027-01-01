"""Decode Power BI query responses saved in a browser HAR (what the dashboard already loaded). No requests are made."""
import json, sys, csv, collections

def decode(result):
    d = result["data"]; sel = d["descriptor"]["Select"]
    names = {s.get("Value", s["Name"]): s["Name"] for s in sel}
    ds = d["dsr"]["DS"][0]; vd = ds.get("ValueDicts", {})
    out = []
    for ph in ds.get("PH", []):
        for key, rows in ph.items():
            schema, prev = None, None
            for row in rows:
                if "S" in row:
                    schema = row["S"]
                cols = [c["N"] for c in schema]
                vals = list(prev) if prev else [None] * len(cols)
                rep, nul = row.get("R", 0), row.get("Ø", 0)
                it = iter(row.get("C", []))
                for i, c in enumerate(schema):
                    if rep >> i & 1:
                        continue
                    if nul >> i & 1:
                        vals[i] = None; continue
                    v = next(it, None)
                    if "DN" in c and isinstance(v, int):
                        v = vd[c["DN"]][v]
                    vals[i] = v
                prev = vals
                out.append({names.get(n, n): v for n, v in zip(cols, vals)})
    return out

har = json.load(open(sys.argv[1]))
tables = collections.defaultdict(list)
for e in har["log"]["entries"]:
    if "querydata" not in e["request"]["url"]:
        continue
    try:
        r = json.loads(e["response"]["content"].get("text") or "{}")
        res = r["results"][0]["result"]
        rows = decode(res)
    except Exception as ex:
        continue
    if rows:
        tables[tuple(sorted(rows[0].keys()))].extend(rows)
for k, rows in tables.items():
    print(len(rows), "rows |", [c.split(".")[-1][:28] for c in k])
json.dump({"|".join(k): v for k, v in tables.items()}, open(sys.argv[2], "w"))
