"""What the county shows on each assemblage's gap lots, and on lots the assembler may have sold (from pull_county_index.py --block).
Usage: python gap_lot_check.py county_blocks_leads2.csv county_blocks_leads.csv"""
import csv,re,collections,sys
csv.field_size_limit(10**9)
L={r['lot_id']:r for r in csv.DictReader(open('jc_lot_portfolios.csv',encoding='utf-8'))}
R=[]
for f in sys.argv[1:]: R+=list(csv.DictReader(open(f,encoding='utf-8-sig')))
I=collections.defaultdict(list)
for r in R:
    t=r['DocTypeDescription']; m=re.search(r'Lot:\s*(.*?)\s*T?Blk:\s*(\S+)',r['DocLegalDescription'])
    if not m or not re.match('DEED|NOTICE OF SET|CONTRACT|AGREE|LIS|LEASE|EASE',t) or 'UNIT' in r['DocLegalDescription'].upper(): continue
    a,b,c=r['RecordDate'].split('/'); d=f'{c}-{int(a):02d}-{int(b):02d}'
    for l in set(re.findall(r'\d+(?:\.\d+)?',m[1])): I[m[2].strip(',')+'-'+l].append((d,t[:18],r['BookPage'],r['DirectName'][:30],r['IndirectName'][:34]))
BAD=r'BANK|MORTGAG|LENDING|LENDER|LOAN|CREDIT|FUNDING|FINANC|ROCKET|FEDERAL|SAVINGS|SERVICING|MERS|CAPITAL ONE|FARGO|HOMEBRIDGE|GUARANTEED RATE|REFI'
A=collections.defaultdict(list)
for a in csv.DictReader(open('assemblages.csv',encoding='utf-8')): A[a['assemblage']].append(a)
n=0
print('GAP LOTS')
for k,s in sorted(A.items(),key=lambda x:-len(x[1])):
    ow=[a for a in s if a['role']=='owned']; gp=[a for a in s if a['role']=='gap']
    if len(ow)<3: continue
    for g in gp:
        n+=1; ev=[e for e in sorted(set(I.get(g['lot_id'],[]))) if e[0]>='2022' and not re.search(BAD,e[4])]
        if ev:
            print(f"{k} {ow[0]['assembler'][:34]} ({len(ow)}) GAP {g['lot_id']} {g['address']} [{g['owner'][:30]}]")
            for e in ev[-3:]: print('     ',*e)
print(n,'gaps\n\nSALES OUR OWNER NAME DOES NOT SHOW (all lots on these blocks, since Aug 2025)')
w=lambda s:set(re.findall(r'[A-Z0-9]{3,}',s.upper()))-{'LLC','INC','CORP','REALTY','PROPERTIES','HOLDINGS','AVE','AVENUE','STREET','THE','TRUST','GROUP','REVOCABLE','LIVING','FAMILY'}
for l,ev in sorted(I.items()):
    if l not in L or L[l]['owner_type']=='condo/association': continue
    e=[x for x in sorted(set(ev)) if x[1].startswith('DEED') and x[0]>='2025-08']
    if e and not (w(e[-1][4])&w(L[l]['owner'])): print(l,L[l]['address'],'['+L[l]['owner'][:30]+']',L[l]['portfolio_id'],*e[-1])
