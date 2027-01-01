import csv,collections,re,glob
csv.field_size_limit(10**9)
R=lambda f:list(csv.DictReader(open(f,encoding='utf-8-sig',errors='replace')))
M={r['block_lot']:r for r in R('partner_inputs/partner_lots.csv')};V={r['lot_id']:r for r in R('bhi_unregistered_review.csv')}
ex=lambda r:float(M.get(r['lot_id'],{}).get('homes_existing') or 0)
L=R('jc_lot_portfolios.csv')
def k(r):
    s=V.get(r['lot_id'],{}).get('reason','none')
    return not('neighboring' in s or s=='condo' or re.search(r'COMMON AREA|COOP|363U',r['building']))
T=[r for r in L if ex(r)>=10 and r['owner_type'] in('company','individual') and 'condo' not in (r['tenure'] or '').lower() and not r['bhi_registrations'] and k(r)]
if __name__=='__main__':
    reg=R('bhi_registry_jc.csv');own={r['bhi_registration']:r for r in R('bhi_owners_jc.csv')}
    bld=collections.defaultdict(set)
    for f in glob.glob('dca_portal_results/*_buildings.csv')+glob.glob('dca_*_buildings.csv'):
        for r in R(f):
            bld[r.get('bhi_registration') or list(r.values())[0]].add(' | '.join(str(v)[:28] for kk,v in r.items() if re.search('addr|unit|name',kk)))
    for r in T:
        a=re.findall(r'\d+',r['address']); st=re.sub(r'[^A-Z ]','',r['address'].upper()).split(); st=[w for w in st if w not in('ST','AVE','STREET','AVENUE','BLVD','DR','PLACE')]
        print('##',r['lot_id'],r['address'],int(ex(r)),r['owner'][:30],r['year_built'],r['portfolio_id'])
        b=r['lot_id'].split('-')[0]
        for x in reg:
            t=x['address'].upper()
            if (x['bhi_block'].lstrip('0')==b.split('.')[0] and (st and st[0][:5] in t)) or (st and st[0][:5] in t and any(abs(int(n)-int(a[0]))<=8 for n in re.findall(r'\b\d+\b',t)[:2])):
                print('    ',x['bhi_registration'],x['bhi_block'],x['bhi_lot'],x['address'],x['units'],x['status'],x['lot_id'],x['match'][:20],own.get(x['bhi_registration'],{}).get('owner_name','')[:30])
