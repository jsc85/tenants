import csv,re,collections
R=lambda f:list(csv.DictReader(open(f,encoding='utf-8-sig')))
D=R('out/jersey_city_priced_deeds_2026-07-01_to_12-29.csv');P={r['lot_id']:r for r in R('jc_lot_portfolios.csv')};Q={r['portfolio_id']:r for r in R('jc_portfolios.csv')}
A={r['lot_id']:r for r in csv.DictReader(open('research_files/before_deeds_2026-12-22/lots.csv'))}; g0={r['portfolio_id']:r for r in csv.DictReader(open('research_files/before_deeds_2026-12-22/portfolios.csv'))}
T={r['block_lot'] for r in csv.DictReader(open('research_files/county_documents_2026-12-22/register_search_targets.csv',encoding='utf-8-sig'))}
rv={r['lot_id']:r['reason'] for r in R('deed_owner_review.csv')}
nz=lambda s:re.sub(r'[^A-Z0-9]','',s.upper()); out=[]; up={r['lot_id'] for r in R('deed_owner_updates.csv')}
for d in D:
    if 'SEALED' in d['buyer']+d['seller'] or 'REDACT' in d['legal_description'].upper(): continue
    ls=[l for l in d['block_lots'].split('; ') if l]
    big=any(float(P[l]['units'] or 0)>=5 for l in ls if l in P); co=re.search(r'\b(LLC|INC|CORP|LP|LTD)\b',d['seller'].upper())
    if big and (not co and not any(l in up for l in ls) or 'CONDOMINIUM' in d['seller'] or 'SHEARWATER' in d['address']): continue
    t5=d['on_512_list'] and co and not re.search(r'\bUNIT\b(?!.*201 HUDSON)|387 EIGHT',d['address'])
    if not t5 and (d['mentions_unit']) or nz(d['seller'])==nz(d['buyer']) or not t5 and any(rv.get(l,'').startswith(('condo','several','seller is not','buyer is a')) for l in ls): continue
    k=[l for l in ls if l in P]; sg=sorted({g0[A[l]['portfolio_id']]['portfolio_name'] for l in k if A[l]['portfolio_id'] in g0 and int(g0[A[l]['portfolio_id']]['lots'])>1 and A[l]['owner_type']!='individual'})
    pb=lambda l:'proposed' in P[l]['units_source']; h=sum(float(P[l]['units'] or 0) for l in k if not pb(l)); hp=sum(float(P[l]['units'] or 0) for l in k if pb(l))
    out.append(dict(recorded=d['recorded'],book_page=d['book_page'],instrument=d['instrument'],address=d['address'],block_lots=d['block_lots'],homes_on_lots='' if '201 HUDSON' in d['address'] else int(h),homes_planned=int(hp),seller=d['seller'],buyer=d['buyer'],landlord_group_before_sale='; '.join(sg),on_512_list='yes' if d['on_512_list'] or set(ls)&T else 'no',doc_type=d['doc_type']))
out.sort(key=lambda r:-(r['homes_on_lots'] or 0))
w=csv.DictWriter(open('out/jersey_city_property_sales_2026-07-01_to_12-29.csv','w',newline='',encoding='utf-8-sig'),fieldnames=list(out[0]));w.writeheader();w.writerows(out)
print(len(out),collections.Counter(r['on_512_list'] for r in out),sum((r['homes_on_lots'] or 0)>=5 for r in out)); [print(r['homes_on_lots'],r['address'][:44],'|',r['seller'][:34],'>',r['buyer'][:34],r['book_page'],r['on_512_list']) for r in out[:34]]

print(sum((r['homes_on_lots'] or 0)>=5 for r in out),'standing 5+;',sum(r['homes_planned']>0 for r in out),'planned sites')
