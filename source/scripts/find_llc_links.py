"""New landlord-group links from every signal at once (Dec 23): state registry officers / owners / office addresses, county
documents (co-signers; one loan covering lots of two groups), tax mailing addresses and buyer addresses from deeds.
Each pair of groups gets one row with all its evidence; pairs with 2+ independent signals come first. Nothing is merged.
Usage: python find_llc_links.py CANDIDATES.csv OUT.csv     (CANDIDATES from county_link_candidates.py)"""
import csv,re,collections,itertools,glob,sys
csv.field_size_limit(10**9)
rd=lambda f:list(csv.DictReader(open(f,encoding='utf-8-sig')))
L=rd('jc_lot_portfolios.csv'); D={r['lot_id']:r for r in L}; P={r['portfolio_id']:r for r in rd('jc_portfolios.csv')}
G=collections.defaultdict(list)
for r in L:
    if r['portfolio_id'] and r['owner_type'] in('company','individual','trust','nonprofit','estate','trust/estate'): G[r['portfolio_id']].append(r)
hom=lambda g:sum(float(r['units'] or 0) for r in G[g])
name=lambda g:(P.get(g,{}).get('portfolio_name') or G[g][0]['owner'])[:60]
bad=re.compile(r'\b(LLC|INC|CORP|CO|LP|LTD|MANAGEMENT|MGMT|REALTY|GROUP|PROPERTIES|ASSOC\w*|TRUST|SERVICES?|COMPANY|HOLDINGS?|AGENT|ESQ|LAW|CPA|CONDO\w*)\b')
def person(n):
    n=re.sub(r'[^A-Z ]',' ',n.upper()); w=[x for x in n.split() if x not in('MR','MRS','MS','DR','JR','SR','II','III')]
    if bad.search(n) or len([x for x in w if len(x)>1])<2: return ''
    w=[x for x in w if len(x)>1]; return ' '.join(sorted((w[0],w[-1])))
SUF={'STREET':'ST','AVENUE':'AVE','ROAD':'RD','DRIVE':'DR','BOULEVARD':'BLVD','LANE':'LN','PLACE':'PL','COURT':'CT','PLAZA':'PLZ','SUITE':'STE','HIGHWAY':'HWY','FLOOR':'FL','NORTH':'N','SOUTH':'S','EAST':'E','WEST':'W','TURNPIKE':'TPKE','PARKWAY':'PKWY','ROUTE':'RT'}
def akey(a):
    a=a.upper(); z=re.findall(r'\b(\d{5})(?:-\d{4})?\b',a); z=z[-1] if z else ''
    w=[SUF.get(x,x) for x in re.sub(r'[^A-Z0-9 ]',' ',a.split(',')[0]).split()]; s=' '.join(w)
    if re.match(r'P ?O',s): m=re.search(r'\d+',s); return f'PO BOX {m[0]}|{z}' if m else ''
    m=re.match(r'(\d+[A-Z]?(?: \d+)?) (.*?)(?: (?:STE|UNIT|APT|FL|RM|NO)\b.*)?$',s); return f'{m[1]} {m[2]}|{z}' if m and z else ''
# the registry can still list the seller: leave out lots whose owner came from a deed or whose last deed is recent, and lots whose state owner differs
SOLD={r['lot_id'] for r in rd('deed_owner_updates.csv')}|{r['lot_id'] for r in rd('deed_buyer_addresses.csv')}|{r['lot_id'] for r in rd('owner_overrides.csv') if r['owner_override'] and re.search('deed|sold|sale',(r['source']+r['note']).lower())}
STOP=set('LLC INC CORP CO LP LTD THE OF AND REALTY RLTY AVE AVENUE ST STREET JC NJ HOLDINGS HOLDING PROPERTIES PROPERTY ASSOC ASSOCIATES GROUP SAINT'.split())
def fresh(r):
    if r['lot_id'] in SOLD or (r['last_deed_date'] or '')>='2025-06': return False
    v=(r['bhi_owner_vs_tax'] or '').lower()
    if v.startswith('differs'): return False
    if v=='similar':
        t=lambda x:set(re.findall(r'[A-Z0-9]+',x.upper()))-STOP
        return bool(t(r['owner'])&t(r['bhi_owner']))
    return True
S=collections.defaultdict(lambda:collections.defaultdict(set))   # signal kind -> key -> groups
W=collections.defaultdict(set)
def put(k,key,g,why):
    if key and g in G: S[k][key].add(g); W[(k,key,g)].add(why)
bhi={}
for r in L:
    for b in re.split(r'[;, ]+',r['bhi_registrations'] or ''):
        if b: bhi[b]=r
for r in rd('dca_officers.csv'):
    lot=D.get(r['lot_id']) or bhi.get(r['bhi_registration'])
    if not lot or not lot['portfolio_id']: continue
    # the registry may still list a seller: skip when the lot sold after the last registration owner match
    g=lot['portfolio_id']; ro=r['role']; stale=not fresh(lot)
    if re.search('Officer|Partner|Member|Owner|President',ro) and not stale: put('officer',person(r['name']),g,f"{r['name']} ({ro}) at {lot['address']}")
    if not stale and not re.search('Emergency|Janitor|Super',ro): put('state address',akey(r['address']),g,f"{r['address'].split(',')[0]} ({ro}, {lot['address']})")
for r in L:
    g=r['portfolio_id']
    if g not in G: continue
    put('mail/state address',akey(r['mailing_raw'] or ''),g,f"tax bill {r['address']}")
    if fresh(r): put('mail/state address',akey(r['bhi_owner_address'] or ''),g,f"state owner address {r['address']}")
for k,v in S.pop('state address',{}).items():
    for g in v:
        S['mail/state address'][k].add(g); W[('mail/state address',k,g)]|=W[('state address',k,g)]
E=collections.defaultdict(lambda:collections.defaultdict(list))
LIM={'officer':5,'mail/state address':5}
for kind,m in S.items():
    for key,gs in m.items():
        if 2<=len(gs)<=LIM[kind]:
            for a,b in itertools.combinations(sorted(gs),2): E[(a,b)][kind].append(f"{key}: {sorted(W[(kind,key,a)])[0]} / {sorted(W[(kind,key,b)])[0]}")
for r in rd(sys.argv[1]):
    if r['strength'] in('strong','possible'):
        a,b=sorted((r['group_a'],r['group_b']))
        k='county co-signers' if int(r['co_party_docs'] or 0) else 'county deeds/loans between'
        E[(a,b)][k].append(f"{r['co_party_docs']} co-signed, {r['deeds_between']} deeds, {r['private_loans']} loans: "+r['evidence'][:260])
# one instrument covering lots of two groups (block searches), after both groups' last purchase
I=collections.defaultdict(set); T={}
for f in glob.glob('county_blocks_*.csv'):
    for r in rd(f):
        if 'DirectName' not in r or not re.match('MORT|UCC|ASSIGNMENT OF|MODIF',r['DocTypeDescription']): continue
        m=re.search(r'Lot:\s*(.*?)\s*T?Blk:\s*(\S+)',r['DocLegalDescription'])
        if not m: continue
        a,b,c=r['RecordDate'].split('/'); T[r['InstrumentNumber']]=(f'{c}-{int(a):02d}-{int(b):02d}',r['DirectName'],r['IndirectName'])
        for l in re.findall(r'\d+(?:\.\d+)?',m[1]): I[r['InstrumentNumber']].add(m[2].strip(',')+'-'+l)
for ins,ls in I.items():
    d,x,y=T[ins]; gs=collections.defaultdict(list)
    for l in ls:
        r=D.get(l)
        if r and r['portfolio_id'] in G and (r['last_deed_date'] or '')<=d and d>='2015': gs[r['portfolio_id']].append(l)
    if 2<=len(gs)<=4:
        for a,b in itertools.combinations(sorted(gs),2): E[(a,b)]['one loan, both groups'].append(f"{d} {x} -> {y}: {gs[a][0]}, {gs[b][0]}")
dec=collections.defaultdict(set)
for r in rd('linking_approved.csv'):
    for a,b in itertools.combinations(sorted(set(re.findall(r'P\d{5}',r['portfolio_ids'] or ''))),2): dec[(a,b)].add(r['decision'])
out=[]
for (a,b),k in E.items():
    if a==b: continue
    ind=len([x for x in k if x!='county deeds/loans between'])+(0.5 if 'county deeds/loans between' in k else 0)
    out.append(dict(signals=ind,kinds='; '.join(sorted(k)),group_a=a,name_a=name(a),lots_a=len(G[a]),homes_a=int(hom(a)),group_b=b,name_b=name(b),lots_b=len(G[b]),homes_b=int(hom(b)),evidence=' || '.join(f'{x}: '+' | '.join(sorted(set(v))[:3]) for x,v in sorted(k.items())),decided=';'.join(dec.get((a,b),[]))))
out.sort(key=lambda r:(-r['signals'],-min(r['homes_a'],r['homes_b'])))
w=csv.DictWriter(open(sys.argv[2],'w',newline='',encoding='utf-8'),fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(len(out),collections.Counter(r['signals'] for r in out)); print(collections.Counter(r['kinds'] for r in out).most_common(12))
