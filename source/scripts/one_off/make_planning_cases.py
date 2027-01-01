"""Planning cases and agency plans added Dec 23 2026 (from the other chat's list, each city case checked in the city portal).
Writes partner_inputs/planning_cases_2026-12-23.csv, read by build_vacant_map.py. homes go on the first lot of a project.
Undecided applications are marked pending and never replace an approved home count. Usage: python make_planning_cases.py"""
import json,csv
O=json.load(open('/tmp/q/other.json')); C=json.load(open('/tmp/q/en/cases.json')); rows=[]
FIX={'P2024-0203':20,'Z2025-0075':20}
def add(lots,homes,st,text,addr,show='yes',src=''):
    for i,l in enumerate(lots):
        rows.append(dict(lot_id=l,address=addr,homes_planned=(homes if i==0 else 0) if homes is not None else '',status=st,text=text if i==0 or homes is None else text+'; homes counted on '+lots[0],show=show,source=src))
import re
for i,(s,c,l) in enumerate(O[:39]):
    cn=re.match(r'\S+?(?=,)',c[-1]).group(0); v=C[cn]; h=FIX.get(cn,int(c[3].replace(',',''))); cs=v['CaseStatus']; ap=cs.startswith('Approved')
    d=v['ApplyDate'][:10]
    add(l,h,'approved' if ap else 'pending',f"{cn} ({h} homes, filed {d}, {'approved, not started' if ap else 'incomplete application' if cs in('Incomplete','Submitted - Online') else 'undecided'})",c[0],src='city portal '+cn)
J='Jersey City Redevelopment Agency'
A=lambda l,h,t,a,s: add(l,h,'pending',t,a,src=s)
A(['10103-12','11601-1'],1050,'KRE, 1,050 homes in two towers with a fire station and school (named by the redevelopment agency Aug 2025; no application found)','465 Marin Blvd / 450 Manila Ave',J+' Aug 19 2025')
A(['15809-1'],1000,'Park Avenue Landing, up to 1,000 homes (redevelopment agency, Dec 15 2026; no application found)','Liberty Harbor North Parcel 17',J+' Dec 15 2026')
A([f'8001-{n}' for n in range(24,30)],983,'Namdar, 983 homes (redevelopment agency, Nov 2025; no application found)','544-558 Summit Ave',J+' Nov 2025')
A(['6002-7'],1201,'Holland Park, about 1,200 homes in three towers (redevelopment agency, Oct 20 2026)','677 Grove St',J+' Oct 20 2026')
A(['9501-22','9501-21'],320,'Pathside, KRE and Ironstate, 320 homes (named by the redevelopment agency Sep 2025; no application found)','84 Sip Ave',J+' Sep 16 2025')
A([f'20001-{n}' for n in range(18,23)],47,'47 homes (agency-owned; cleanup under way; 2017 plan taken as lapsed)','408-420 Communipaw Ave',J+' Dec 2026')
A([f'10602-{n}' for n in range(10,17)],713,'713 homes, 72 affordable (recorded agreement; no application found)','168 Sip Ave','County Bk 9973 Pg 910, Bk 10026 Pg 161')
A(['17503-1.01'],152,'152 homes (redevelopment agency land; recorded agreement; demolition application in review)','125 Monitor St','County Bk 9613 Pg 181, amended Bk 9954 Pg 767; CNST-26-0363')
A(['21509-3'],99,'P2024-0213 (99 homes, filed 2024-11-19, undecided)','33 Pacific Ave','city portal P2024-0213')
A(['21701-13.01','21701-1'],740,'Westview phase 3, 740 homes (2,780 in four buildings in all; redevelopment agency, Oct 20 2026)','80 Water St',J+' Oct 20 2026')
A(['9402-20','9402-16','9402-17','9402-19'],616,'P2026-0157 (616 homes, 51 stories, filed 2026-10-02, undecided)','96-106 Cottage St / 2973 Kennedy Blvd','city portal P2026-0157')
add(['15907-3'],None,'approved','P2024-0118 (300-home tower, approved Oct 2024); new application P2026-0169 (228 homes, 46 affordable, filed Oct 27 2026, incomplete)','20 South Cove Dr','no','city portal P2024-0118, P2026-0169')
add(['13002-12'],240,'approved','240 homes approved; new application P2026-0203 (340 homes, 29 stories, filed 2026-12-14, undecided)','127 Morgan St',src='city portal P2026-0203')
add(['7302-3.17'],363,'approved','363 homes approved; new application P2026-0195 (253 homes, 38 stories, filed 2026-11-25, undecided)','62 Long Slip',src='city portal P2026-0195')
add(['7104-3'],378,'approved','P2025-0068 (378 homes and 407 hotel rooms, 17 stories, approved)','597 Marin Blvd',src='city portal P2025-0068')
add(['16703-9'],15,'approved','P2023-0044 (15 homes, approved; extended by P2026-0051)','35 Fairview Ave',src='city portal P2023-0044, P2026-0051')
add(['15701-3'],0,'none','','457 Grand St','no','P2023-0044 is on 16703-9 (35 Fairview Ave)')
UC={'9404-34':('808 Pavonia Ave',None,'pile cap and slab inspections Dec 2026'),'11612-1':('107 Morgan St',None,'633 homes on the permits; amendment P2026-0126 lowers it to 613, resolution pending; slab inspections Dec 2026'),'7902-25.01':('701 Newark Ave',360,'permit Jul 2026; foundation inspections'),'15801-24':('250 Morris Blvd / 201 Grove St',300,'concrete inspections Nov 2026'),'6004-1.01':('676 Monmouth St',281,'fire inspections Nov 2026'),'22103-5.01':('301 West Side Ave',202,'200 homes in the new building and 2 beside it; near completion'),'21801-2':('70 Mallory Ave',189,'temporary certificate Dec 2026'),'6005-13.01':('680 Monmouth St',184,'one building with 676 Monmouth St'),'15201-1.01':('11 Ingwersen Pl',80,'slab inspections Dec 2026'),'9802-35.01':('387 Eighth St',75,'near completion'),'12308-8':('185 Academy St',70,'permit B-25-0939; framing and plumbing inspections Oct 2026'),'17905-24':('604-606 Communipaw Ave',69,'permit Mar 2026'),'23802-1.01':('176 West Side Ave',67,'near completion'),'16203-1.01':('136 Delaware Ave',54,'54 homes on the permits; final-stage inspections Dec 2026'),'12704-15':('165 Newark Ave',51,'permit Aug 2026; foundation inspections'),'17506-8.01':('403 Whiton St',49,'framing inspections Dec 2026'),'7902-51.01':('42-46 Cottage St',45,'near completion'),'12701-8.01':('303-311 First St',43,'certificate of occupancy process'),'6603-31':('88 Highway 139 / 19 Perry St',22,'permit B-26-1288; footings Dec 2026')}
for l,(a,h,t) in UC.items(): add([l],h,'under construction','approved; under construction ('+t+')',a,'no','city portal permits and inspections, Dec 23 2026')
for r in rows: assert r['status']!='pending' or 'approv' not in r['text'],r
w=csv.DictWriter(open('partner_inputs/planning_cases_2026-12-23.csv','w',newline=''),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows); print(len(rows))
