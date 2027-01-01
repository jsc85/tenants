"""Which 'Deed by Municipality' documents could be city affordability agreements (Dec 22 2026): Jersey City documents between the
city and a private owner, or a private owner's own declaration. Left out: redevelopment agency, state/county/utility parties, court orders."""
import csv,re,json
R=json.load(open('county_deeds_by_municipality.json')); import pull_county_index as p
PUB=re.compile(r'RED?E?VE?L?O?P?M?E?N?T? AG|REDEV|JERSEY CITY DEV|DEVEOPMENT AG|PARKING AUTH|UTILIT|HOUSING AUTH|HUDSON COUNTY|COUNTY OF|DEPARTM|STATE OF|ENVIR|PORT AUTH|CONSOLIDATED RAIL|LIBRARY|UNIVERSITY|FEDERAL NATIONAL|SEWER|RAILROAD|NJ TRANSIT|TRANSIT CORP|BOARD OF|BAYONNE|HOBOKEN CITY|UNION CITY|PUBLIC SERVICE')
CITY=re.compile(r'(JERSEY|JEREY) CITY.*\bCITY\b|CITY OF JERSEY|JERSEY CITY OF')
BIZ=re.compile(r'\b(LLC|L L C|LP|L P|INC|CORP\w*|CO|COMPANY|ASSOC\w*|PARTNERS\w*|RENEWAL|TRUST|CONDO\w*)\b')
done={r['book_page'] for r in csv.DictReader(open('county_documents_agreements.csv',encoding='utf-8-sig'))}
def keep(r):
    a,b=(r['DirectName'] or '').upper(),(r['IndirectName'] or '').upper(); leg=r['DocLegalDescription'] or ''
    if not('0906' in leg or 'JERSEY CITY' in a+b+leg.upper()): return False
    if PUB.search(a) or PUB.search(b) or re.search(r'ORDER|JUD|F/J',(r['Comments'] or '').upper()): return False
    ca,cb=bool(CITY.search(a)),bool(CITY.search(b))
    if ca and cb: return bool(re.search(r'\d', leg)) or a==b        # the index shows only the city, on both sides
    return (ca!=cb and bool(BIZ.search(b if ca else a))) or (not ca and not cb and bool(BIZ.search(a)))
if __name__=='__main__':
    k=[r for r in R if keep(r)]; got={r['BookPage'] for r in k}
    aff={b.strip() for r in csv.DictReader(open('out/city_affordability_agreements_2026-12-22.csv',encoding='utf-8-sig')) for b in r['book_page'].split(';')}
    print('known agreements caught',len(aff&got),'of',len(aff),aff-got)
    n=sorted((r for r in k if r['BookPage'] not in done),key=lambda r:r['InstrumentNumber'])
    w=csv.writer(open('county_documents_agreements_2.csv','w',newline='',encoding='utf-8-sig'));w.writerow(['address','book_page','transaction_item_id','date','from','to','legal'])
    for r in n: w.writerow([(re.search(r'Address:\s*(.*)',r['DocLegalDescription'] or '') or [0,''])[1],r['BookPage'],r['TransactionItemId'],p.ms_date(r['RecordDate']),r['DirectName'],r['IndirectName'],r['DocLegalDescription']])
    print(len(n),'to open')
    for r in n: print(p.ms_date(r['RecordDate']),r['BookPage'],r['DirectName'][:34],'>',r['IndirectName'][:30],'|',re.sub(r'Municipality: \d+','',r['DocLegalDescription'] or '')[:62])
