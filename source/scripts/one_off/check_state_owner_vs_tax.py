import csv,collections,re,glob,difflib
csv.field_size_limit(10**9)
R=lambda f:list(csv.DictReader(open(f,encoding='utf-8-sig',errors='replace')))
L=R('jc_lot_portfolios.csv');LL={r['lot_id']:r for r in L};u=lambda r:float(r['units'] or 0)
SUB=[(r'\bURBAN RENEWAL\b','UR'),(r'\bREALTY\b','RLTY'),(r'\bAVENUE\b','AVE'),(r'\bAV\b','AVE'),(r'\bSTREET\b','ST'),(r'\bBOULEVARD\b','BLVD'),(r'\bASSOCIATES?\b','ASSOC'),(r'\bASSOCIATION\b','ASSOC'),(r'\bPROPERTIES\b','PROP'),(r'\bMANAGEMENT\b','MGMT'),(r'\bAPARTMENTS?\b','APTS'),(r'\bAPT\b','APTS'),(r'\bDEVELOPMENT\b','DEV'),(r'\bCOMPANY\b','CO'),(r'\bPARTNERSHIP|PARTNERS\b','PRTN'),(r'\bTHE\b',''),(r'\bNEW JERSEY\b','NJ'),(r'\bJOHN F\.? KENNEDY\b|\bJFK\b','KENNEDY')]
def z(s):
    s=re.sub(r"[^A-Z0-9 ]",' ',(s or '').upper().replace("'",'').replace('.',''))
    for a,b in SUB: s=re.sub(a,b,s)
    s=re.sub(r'\b(L L C|LLC|INC|CORP|LP|LTD|LLP|L P|CO|C O.*)\b',' ',s); return re.sub(r'\s+','',s)
own=collections.defaultdict(set)
for r in L:
    for n in [r['owner'],r['owner_raw']]:
        if len(z(n))>=5: own[z(n)].add(r['lot_id'])
D=collections.defaultdict(dict)
import sys; sys.path.insert(0,'.'); import county_records
for _ in (1,):
    for r in county_records.index_rows():
        if r['doc_type'].startswith('DEED'):
            a,b=(r['name'],r['cross_party']) if r['party']=='From' else (r['cross_party'],r['name'])
            D[z(b)][r['book_page']]=(r['record_date'],a,b)
off=collections.defaultdict(set)
for o in R('dca_officers.csv'): off[o['lot_id']].add(o['name'])
rows=[]
for r in L:
    if u(r)<5 or r['bhi_owner_vs_tax']!='differs' or r['owner_type']=='condo/association': continue
    t,s=z(r['owner']),z(r['bhi_owner'])
    k=''
    q=difflib.SequenceMatcher(None,t,s).ratio()
    sg={LL[l]['portfolio_id'] for l in own.get(s,())}
    if q>=.8 or (len(s)>5 and (s in t or t in s)): k='A spelling'
    elif r['portfolio_id'] and r['portfolio_id'] in sg: k='B same group'
    elif any(z(a)[:10]==t[:10] and d>=(r['last_deed_date'] or '') for d,a,b in D.get(s,{}).values()): k='C county deed tax owner to state owner (missed sale?)'
    elif any(z(a)[:10]==s[:10] for d,a,b in D.get(t,{}).values()): k='D state stale: state owner sold to tax owner'
    elif sg-{''}: k='E state owner is in another group'
    elif (r['last_deed_date'] or '')>='2019': k='F deed since 2019, no county match'
    else: k='G unexplained'
    rows.append((k,r,sorted(sg),q))
if __name__=='__main__':
    print(collections.Counter(k for k,*_ in rows))
    for k,r,sg,q in sorted(rows,key=lambda x:(x[0],-u(x[1]))):
        if k[0] in 'CEFG': print(k[0],r['lot_id'],r['address'][:20],int(u(r)),'|',r['owner'][:30],r['portfolio_id'],r['parent'][:14],'|',r['bhi_owner'][:32],sg[:2],'|',r['last_deed_date'],'|',';'.join(sorted(off[r['lot_id']]))[:40],'|',r['mailing_raw'][:22],'/',r['bhi_owner_address'][:22])
