#!/usr/bin/env python3
"""Quick check of why the Jersey City EnerGov search returns HTTP 500.
Run:  python3 energov_check.py      (Windows: py energov_check.py)
It makes about 10 requests, prints what the server says, and saves everything to energov_check.txt.
Upload energov_check.txt to the chat."""
import json, urllib.request, urllib.error

HOST = "https://jerseycitynj-energovpub.tylerhost.net"
API = HOST + "/apps/selfservice/api"
LOG = open("energov_check.txt", "w", encoding="utf-8")

def out(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()

def call(method, url, body=None, headers=None):
    h = {"Accept": "application/json", "User-Agent": "Mozilla/5.0 (personal research check)"}
    h.update(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode(); h["Content-Type"] = "application/json;charset=UTF-8"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return "ERR", repr(e)

# 1. Which tenant names/ids does the portal use?
out("== tenant list ==")
st, txt = call("GET", API + "/tenants/gettenantslist")
out(st, txt[:3000])
tenants = []
try:
    j = json.loads(txt); res = j.get("Result", j)
    tenants = res if isinstance(res, list) else [res]
except Exception:
    pass

def heads(t):
    name = t.get("TenantName") or t.get("Name") or "JerseyCityNJProd"
    tid = str(t.get("TenantID") or t.get("TenantId") or t.get("Id") or 1)
    url = t.get("TenantUrl") or t.get("TenantURL") or name
    return {"tenantid": tid, "tenantname": name, "tyler-tenanturl": url, "tyler-tenant-culture": "en-US"}

cands = [heads(t) for t in tenants if isinstance(t, dict)] or [heads({})]
cands.append(heads({}))  # the script's original guess

# 2. A minimal search, then the script's full search body, with each tenant header set
mini = {"Keyword": "Z2025", "ExactMatch": False, "SearchModule": 1, "FilterModule": 1, "PageNumber": 1, "PageSize": 5,
        "SortBy": None, "SortAscending": True}
for h in cands[:3]:
    out("\n== headers", json.dumps(h), "==")
    for mod in (1, 2):
        b = dict(mini, SearchModule=mod, FilterModule=mod)
        st, txt = call("POST", API + "/energov/search/search", b, h)
        out("module", mod, "->", st, txt[:800].replace("\n", " "))

# 3. Settings endpoint (shows what search modules exist)
out("\n== search settings ==")
for path in ("/energov/search/getsearchcriteria", "/energov/setup/getsearchsetting", "/energov/setup/settings"):
    st, txt = call("GET", API + path, None, cands[0])
    out(path, "->", st, txt[:1500].replace("\n", " "))

out("\nDone. Upload energov_check.txt.")
