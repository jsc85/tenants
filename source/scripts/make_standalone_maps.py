"""Single-file copies of both maps for hosting (e.g. GitHub Pages). Run after the maps are rebuilt."""
import json, shutil
HEAD = '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n</head><body>\n'
t = HEAD + open("jc_housing_map.html").read() + "\n</body></html>\n"
open("out/jc_tenant_map_standalone.html", "w").write(t)
d = "out/vacant_map/"
data = [json.load(open(d + f)) for f in ["base.json", "lots.json", "groups.json", "asm.json"]]
page = open(d + "index.html").read()
old = 'Promise.all(["base.json","lots.json","groups.json","asm.json"].map(f=>fetch(f).then(r=>r.json())))'
assert page.count(old) == 1
page = page.replace(old, 'Promise.resolve(JSON.parse(document.getElementById("vacdata").textContent))')
blob = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
v = HEAD + '<script type="application/json" id="vacdata">' + blob + "</script>\n" + page + "\n</body></html>\n"
open("out/jc_vacant_lots_map_standalone.html", "w").write(v)
for f in ["jc_tenant_map_standalone.html", "jc_vacant_lots_map_standalone.html"]:
    shutil.copy("out/" + f, "out/handover/maps/" + f)
import os
OUT = os.environ.get("O", "/mnt/user-data/outputs"); os.makedirs(OUT, exist_ok=True)
shutil.copy("out/jc_tenant_map_standalone.html", os.path.join(OUT, "index.html"))
shutil.copy("out/jc_vacant_lots_map_standalone.html", os.path.join(OUT, "jc_vacant_lots_map.html"))
print("standalone maps written", len(t), len(v))
