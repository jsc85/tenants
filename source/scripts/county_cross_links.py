"""Cross-group links in the county index: the other party on each document matched against owner names on the tax list (not only against searched names). Lenders, tax-lien buyers and public bodies are skipped. Writes county_cross_links.csv (one row per group pair) for review; most pairs are ordinary buyers and sellers, not links."""
import csv,collections,sys,re,json
sys.path.insert(0,'.')
import county_match as cm, pull_county_index as p
R=[r for r in csv.DictReader(open(sys.argv[1] if len(sys.argv)>1 else 'county_index_results_2026-11-25.csv',encoding='utf-8')) if cm.same(r['name'],r['search_name'])]
L=list(csv.DictReader(open('jc_lot_portfolios.csv',encoding='utf-8')))
P={x['portfolio_id']:x for x in csv.DictReader(open('jc_portfolios.csv',encoding='utf-8'))}
lots=collections.Counter(r['portfolio_id'] for r in L); homes=collections.Counter()
for r in L: homes[r['portfolio_id']]+=int(float(r['units'] or 0))
name=lambda g:(P[g]['portfolio_name'] if g in P else next((r['owner'] for r in L if r['portfolio_id']==g),''))[:34]
o2p=collections.defaultdict(collections.Counter)
for r in L:
    if r['portfolio_id']:
        for c in p.clean_names(r['owner']): o2p[c][r['portfolio_id']]+=1
def gof(n):
    for c in p.clean_names(n):
        if c in o2p and len(c)>=6: return o2p[c].most_common(1)[0][0]
def sgrp(r):
    g=(r['group'] or '')[:6]
    if g.startswith('P0') and g in P: return g
    x=o2p.get(r['search_name']); return x.most_common(1)[0][0] if x else ''
LEND=re.compile(r"BANK|MORTGAGE|LENDING|FUNDING|FINANCIAL|CREDIT|LOAN|SAVINGS|FEDERAL|INSURANCE|MERS|SERVIC|TITLE|CITY OF|JERSEY CITY CITY|COUNTY|STATE OF|TAX|LIEN|CUST|HOUSING AUTH|REDEVELOPMENT",re.I)
pairs=collections.defaultdict(dict)
for r in R:
    a=sgrp(r)
    if not a or not r['cross_party'] or LEND.search(r['cross_party']): continue
    b=gof(r['cross_party'])
    if not b or b==a: continue
    pairs[tuple(sorted((a,b)))][r['instrument']]=(r['record_date'],r['doc_type'],r['search_name'],r['party'],r['cross_party'])
out=[]
for (a,b),ev in pairs.items():
    out.append(dict(n=len(ev),a=a,b=b,an=name(a),bn=name(b),al=lots[a],bl=lots[b],ah=homes[a],bh=homes[b],
        types=dict(collections.Counter(v[1] for v in ev.values())),ev=sorted(ev.values())))
out.sort(key=lambda r:-r['n'])
w=csv.writer(open("county_cross_links.csv","w",newline="",encoding="utf-8")); w.writerow(["documents","group_a","name_a","lots_a","group_b","name_b","lots_b","doc_types","evidence"])
for r in out: w.writerow([r["n"],r["a"],r["an"],r["al"],r["b"],r["bn"],r["bl"],r["types"],"; ".join(" ".join(e) for e in r["ev"][:6])])
print(len(out),'pairs;',collections.Counter(min(r['n'],5) for r in out))
for r in []:
    if r['n']>=2 and min(r['al'],r['bl'])>=2:
        print(r['n'],r['a'],r['an'],r['al'],'<->',r['b'],r['bn'],r['bl'],r['types']); [print('    ',e) for e in r['ev'][:3]]
