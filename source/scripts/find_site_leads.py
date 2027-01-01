"""Sites worth a county search by tax block: planning cases that cover lots of different owners, assemblages with gaps, and blocks
where address-named companies have been buying next to each other. Usage: python find_site_leads.py"""
import csv,json,re,collections,math
csv.field_size_limit(10**9)
L={r['lot_id']:r for r in csv.DictReader(open('jc_lot_portfolios.csv',encoding='utf-8'))}
P={r['portfolio_id']:r['portfolio_name'] for r in csv.DictReader(open('jc_portfolios.csv',encoding='utf-8'))}
G={r['lot_id']:(float(r['lat']),float(r['lng'])) for r in csv.DictReader(open('out/jc_lots_with_groups_and_locations_2026-12-22.csv',encoding='utf-8-sig')) if r.get('lat')}
V={r['k']:r for r in json.load(open('out/vacant_map_internal/lots.json'))}
PATH={'Journal Square':(40.7327,-74.0628),'Grove St':(40.7196,-74.0431),'Exchange Pl':(40.7162,-74.0329),'Newport':(40.7268,-74.0348)}
def near(l):
    if l not in G: return ('',9)
    a=G[l]; return min(((n,math.hypot((a[0]-b[0])*69,(a[1]-b[1])*52.4)) for n,b in PATH.items()),key=lambda x:x[1])
done={'7902','7903','7904','7905','8001','6502','6701','8101','7801','7802'}
g=lambda l:L[l]['portfolio_id'] or L[l]['owner']
# 1 planning cases spanning different owners
C=collections.defaultdict(set)
for l,v in V.items():
    for c in re.findall(r'\b[PZ](?:20)?\d\d-\d{3,4}\b',v.get('ap') or '')[:1]:
        if l in L: C[c].add(l)
print('A. ONE PLANNING CASE, DIFFERENT OWNERS')
out=[]
for c,s in C.items():
    o=collections.Counter(g(l) for l in s)
    if len(o)>1 and len({l.split('-')[0] for l in s})<=3 and not {l.split('-')[0] for l in s}&done:
        n=min((near(l) for l in s),key=lambda x:x[1]); hm=max([V[l].get('pp') or 0 for l in s]); out.append((n[1],n[0],c,s,o,hm))
for d,n,c,s,o,hm in sorted(out,key=lambda x:x[0]): print(f"{d:.2f} mi {n} | {c} | homes {hm} |",V[next(iter(s))]['ap'][:60],'|','; '.join(f"{l} {L[l]['address']} [{L[l]['owner'][:26]}]" for l in sorted(s))[:420])
# 2 assemblages with gaps
A=collections.defaultdict(list)
for a in csv.DictReader(open('assemblages.csv',encoding='utf-8')): A[a['assemblage']].append(a)
print('\nB. ASSEMBLAGES WITH GAPS (3+ owned)')
out=[]
for k,s in A.items():
    ow=[a for a in s if a['role']=='owned']; gp=[a for a in s if a['role']=='gap']
    if len(ow)<3 or not gp or {a['lot_id'].split('-')[0] for a in s}&done: continue
    n=min((near(a['lot_id']) for a in s),key=lambda x:x[1]); out.append((n[1],n[0],k,ow,gp))
for d,n,k,ow,gp in sorted(out,key=lambda x:x[0]): print(f"{d:.2f} mi {n} | {k} {ow[0]['assembler'][:40]} | owned {len(ow)} | gaps:",'; '.join(f"{a['lot_id']} {a['address']} [{a['owner'][:24]}]" for a in gp)[:300])
# 3 clusters of recent purchases by address-named companies
print('\nC. ADDRESS-NAMED COMPANIES BUYING ON ONE BLOCK SINCE 2023')
B=collections.defaultdict(list)
for l,r in L.items():
    if r['owner_type']!='company' or (r['last_deed_date'] or '')<'2023' or float(r['units'] or 0)>12: continue
    num=re.match(r'\d+',r['address'] or ''); w=re.sub(r'^\d+[-0-9A-Z.]*\s*','',r['address']).split(' ')[0]
    B[l.split('-')[0]].append((l,r['address'],r['owner'],g(l),r['last_deed_date'],bool(num and w and re.search(r'\d',r['owner']) and w in r['owner'])))
out=[]
for b,s in B.items():
    if b in done or len(s)<4 or len({x[3] for x in s})<2: continue
    out.append((min(near(x[0])[1] for x in s),near(s[0][0])[0],b,s))
for d,n,b,s in sorted(out,key=lambda x:(x[0]>0.75,-len(x[3])))[:45]: print(f"{d:.2f} mi {n} | block {b} | {len(s)} recent, {sum(x[5] for x in s)} address-named:",'; '.join(f"{x[1]} [{x[2][:24]}] {x[4][:7]}" for x in sorted(s,key=lambda x:x[4]))[:430])
