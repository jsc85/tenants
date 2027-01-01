"""County index targets after the full city rent-control list (Nov 25): company owners of rent-controlled buildings
whose names were never searched. Priority 1: groups already researched (other names on their rent-controlled buildings,
100+ rent-controlled homes). Priority 2: owners never searched with 25+ rent-controlled homes. Writes county_targets_5.csv."""
import csv, glob, collections, re
S = set()
for f in glob.glob('county_targets_[1-4].csv'):
    for r in csv.DictReader(open(f, encoding='utf-8')):
        S.update(n.strip().upper() for n in r['search_names'].split(';'))
for f in glob.glob('county_index_results*.csv') + glob.glob('county_records/county_index_results*.csv'):
    for r in csv.DictReader(open(f, encoding='utf-8')): S.add(r['search_name'].strip().upper())
norm = lambda s: re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', s.upper())).strip()
Sn = {norm(x) for x in S}
def searched(n): return any(norm(n).startswith(s) for s in Sn if len(s) >= 6)   # the index search matches name prefixes
def parts(owner):
    out = []
    for p in re.split(r'\s*&\s*', owner.split('#')[0]):
        p = p.strip(' ,.')
        if len(p) >= 6 and len(p.split()) >= 2 and 'CONDO' not in p: out.append(p)   # one word alone (GOLDEN) is too broad a prefix
    return out
L = list(csv.DictReader(open('jc_lot_portfolios.csv', encoding='utf-8')))
P = {r['portfolio_id']: r for r in csv.DictReader(open('jc_portfolios.csv', encoding='utf-8'))}
G = collections.defaultdict(list)
for r in L:
    if r['owner_type'] == 'company': G[r['portfolio_id'] or 'single:' + r['lot_id']].append(r)
rows = []
for k, rs in G.items():
    rc = [r for r in rs if r['rent_controlled_now'] == 'yes']
    if not rc: continue
    rch = sum(int(float(r['units'] or 0)) for r in rc)
    w = collections.Counter()
    for r in rc:
        for p in parts(r['owner']): w[p] += int(float(r['units'] or 0))
    uns = [n for n in sorted(w, key=lambda n: -w[n]) if not searched(n)]
    anys = any(searched(p) for r in rs for p in parts(r['owner']))
    if not uns: continue
    if anys and rch >= 100: pr, why = 1, 'researched group: its other company names on rent-controlled buildings'
    elif not anys and rch >= 25: pr, why = 2, 'never searched: owner of rent-controlled buildings'
    else: continue
    lab = P[k]['portfolio_name'] if k in P else ''
    rows.append(dict(priority=pr, purpose=why + '; liens, foreclosures, lenders, missed links', search_names='; '.join(uns),
                     address=rs[0]['address'] if len(rs) == 1 else '', group=(k + ' ' + lab) if k in P else '',
                     lots=len(rc), homes=rch, what_to_pull='index only first'))
rows.sort(key=lambda r: (r['priority'], -r['homes']))
with open('county_targets_5.csv', 'w', newline='', encoding='utf-8') as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
for p in (1, 2):
    rr = [r for r in rows if r['priority'] == p]
    print(p, len(rr), 'targets', sum(len(r['search_names'].split('; ')) for r in rr), 'names', sum(r['homes'] for r in rr), 'rent-controlled homes')
