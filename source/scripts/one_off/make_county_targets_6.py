"""County index targets from the city's vacant property list (Vacant Building List, Oct 8, 2026): owners of the listed
lots whose names were never searched. Public and religious owners left out. Priority 1: companies; 2: individuals.
Writes county_targets_6.csv."""
import csv, glob, collections, re, sys
sys.path.insert(0, ".")
from pull_county_index import clean_names
S = set()
for f in glob.glob('county_targets_[1-5].csv'):
    for r in csv.DictReader(open(f, encoding='utf-8')):
        S.update(clean_names(r['search_names']))
for f in glob.glob('county_index_results*.csv'):
    for r in csv.DictReader(open(f, encoding='utf-8')): S.add(r['search_name'].strip().upper())
S = {s for s in S if len(s) >= 5}
S -= {'ANNA', 'ALBERT', 'OGDEN', 'U S BANK TRUST NATIONAL'}   # Nov 25 run: one-word or bank searches, results dropped
def searched(n): return any(n == s or n.startswith(s + " ") for s in S)
PUBLIC = re.compile(r"JERSEY CITY|CITY OF|HOUSING AUTH|REDEVELOPMENT|STATE OF|COUNTY OF|HUDSON COUNTY|BOARD OF ED|UNITED STATES|"
                    r"N J TRANSIT|NJ TRANSIT|PORT AUTH|PSE&G|PUBLIC SERVICE|CONRAIL|RAILROAD|RAILWAY|TURNPIKE|DEPT|DEPARTMENT|"
                    r"BANK|MORTGAGE|SAVINGS|FEDERAL NATIONAL|FANNIE|FREDDIE|TRUST NATIONAL|CHURCH|PARISH|DIOCESE|ARCHDIOCESE|TEMPLE|MOSQUE|MASJID|CONGREGATION|CEMETERY|UNKNOWN|OWNER UNKNOWN", re.I)
COMPANY = re.compile(r"\b(LLC|L L C|INC|CORP|LP|LTD|CO|ASSOC\w*|TRUST|REALTY|RLTY|PROPERT\w*|HOLDING\w*|GROUP|DEVELOP\w*|"
                     r"PARTNERS|VENTURES|CAPITAL|INVEST\w*|ENTERPRISES?|MANAGEMENT|BUILDERS|URBAN RENEWAL|UR)\b", re.I)
L = {r['lot_id']: r for r in csv.DictReader(open('jc_lot_portfolios.csv', encoding='utf-8'))}
src = collections.defaultdict(set)
for name, tag in (('vacant_building_list', 'city vacant property list (Oct 8, 2026)'),):
    for r in csv.DictReader(open(f'city_lists/{name}.csv', encoding='utf-8')):
        if r['lot_id']: src[r['lot_id']].add(tag)
own = collections.defaultdict(lambda: dict(lots=[], src=set(), addr=[], pf=set()))
for lid, tags in src.items():
    o = (L.get(lid, {}).get('owner') or '').strip()
    if not o or PUBLIC.search(o): continue
    x = own[o]; x['lots'].append(lid); x['src'] |= tags; x['addr'].append(L[lid]['address']); x['pf'].add(L[lid]['portfolio_id'])
rows = []
for o, x in own.items():
    names = [n for n in clean_names(o) if not searched(n)]
    if not names: continue
    comp = bool(COMPANY.search(o)) or L[x['lots'][0]].get('owner_type') == 'company'
    pr = 1 if comp else 2
    rows.append(dict(priority=pr, purpose='on the city vacant property list; liens, foreclosures, tax sale, who is behind it',
                     search_names='; '.join(names), address='; '.join(x['addr'][:3]) + (' ...' if len(x['addr']) > 3 else ''),
                     group=' '.join(sorted(p for p in x['pf'] if p)), lots=len(x['lots']), homes=sum(int(float(L[l]['units'] or 0)) for l in x['lots']),
                     what_to_pull='index only first'))
rows.sort(key=lambda r: (r['priority'], -r['lots'], -r['homes']))
with open('county_targets_6.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print('owners on the vacant property list:', len(own), '| targets:', len(rows))
for p in (1, 2):
    rr = [r for r in rows if r['priority'] == p]
    print(p, len(rr), 'owners', sum(len(r['search_names'].split('; ')) for r in rr), 'searches', sum(r['lots'] for r in rr), 'lots')
