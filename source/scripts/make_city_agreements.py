"""City affordability agreements read from county register scans (Dec 22 2026): writes out/city_affordability_agreements_2026-12-22.csv
and adds the built rentals and condos to affordable_housing_jc.csv. Counts are what the documents require, not proof of how homes are leased."""
import csv
M="moderate income (50-80% of area median)"; W="workforce (80-120% of area median)"
D=[ # lot, restricted, years, who, documents, note
("13504-10.01",53,30,"10 moderate income (60-80%), 43 "+W,"9629/694; 9629/706","deed restriction ends Oct 14 2051"),
("15004-15.01",57,30,"11 moderate income (60-80%), 46 "+W,"9904/77; 9904/99",""),
("13102-1.03",37,20,M,"9633/873; 9633/879",""),
("10102-1.02",80,20,M,"9681/193","40 homes for 10 years, 40 for 20 years, tied to the tax exemption"),
("15801-49.01",11,30,M,"9639/405",""),
("11502-1.03",16,30,W,"9592/217; 9592/230","8 of the 16 may be at other sites; the document describes a 148-home building, our count is 159: check"),
("9301-18",18,20,W,"9826/96; 9826/118","one clause of the deed restriction says 80% or less instead"),
("22704-7.01",10,30,"4 low income (50% or less), 3 moderate, 3 workforce","9627/813",""),
("19003-13.01",5,30,M,"9592/161; 9592/168",""),
("18206-8.01",9,30,M,"9943/347; 9943/383",""),
("17003-8.01",6,None,M,"10006/91","2026 amendment: some restricted homes had been leased to tenants who were not certified, so other homes were designated. Term is in the original agreement, not read"),
("18206-5.01",7,30,M,"9933/160",""),
("17204-12.01",6,15,"workforce (80-120%), veteran households","9686/875; 9686/896",""),
("17506-11",9,30,M,"9966/661; 9966/752",""),
("20005-25.01",2,30,M,"9800/776; 9800/801",""),
("15802-37",3,15,M,"9800/736; 9800/758",""),
("19002-1",3,40,"low and moderate income","9980/889; 9980/896",""),
("22605-32",3,30,M,"9987/810; 9987/816",""),
("17506-2",4,30,M+", homes for sale","10005/737; 10005/767",""),
("1601-7",2,30,M,"9826/234; 9826/256",""),
("24101-1.01",20,30,"low and moderate income","9616/820","the whole building"),
("22502-1.01",6,30,"low and moderate income","9679/937",""),
("20201-85",1,30,"low income (50% or less)","9800/696; 9800/713",""),
("22405-4",11,30,"low and moderate income, condos for sale","9745/598; 9798/693","federal HOME money"),
("22103-5.01",20,30,"3 very low, 7 low and 10 moderate income","9970/915; 9970/922","opened 2026"),
("25001-66",10,30,"5 low income, 5 moderate income","10008/792; 10008/816","planned; more homes may be restricted under other funding"),
("20102-40.01",6,30,"2 at 50% of area median, 4 at 65%, for young people leaving foster care","9796/170; 9798/676","planned 28-home building at 377 Communipaw (lot 41.01 in the document, next to 373)"),
("20102-36",1,30,"80% of area median or less","9826/144; 9826/199","planned; one home across lots 36 and 37"),
("26302-4",1,30,"affordable, level not recorded here","9987/773; 9987/779","planned")]

D+=[ # second batch, from the county's "Deed by Municipality" document type
("11502-9.01",15,30,W,"9592/180; 9592/188","up to 8 of the 15 may be at other sites"),
("11502-6",8,30,W,"9688/808; 9688/829; 9779/474; 9779/509","144 First St"),
("11611-1.01",15,30,W,"9734/98","335 Washington St / 110 Morgan St"),
("11509-2",8,29,"moderate income, live/work homes","9831/742","term counts from the first occupancy certificate for one of these homes"),
("19003-1.02",11,15,M,"9639/423; 9639/433; 9878/409; 9878/506","The Hazel: 6 of 114 homes in one building, 5 of 87 in the other"),
("10803-29.01",9,30,M+", veterans preference","9649/853; 9649/881",""),
("17205-3.01",2,30,M,"9656/179; 9656/186",""),
("17206-12",4,30,M,"9678/479; 9678/504",""),
("4603-8.01",2,30,W,"9686/210; 9686/216",""),
("20003-17.01",2,30,"low income (30-50% of area median)","9687/420; 9687/432",""),
("7102-7",13,30,M,"9707/23; 9707/35",""),
("17506-8.01",8,30,M,"9710/194; 9710/205",""),
("17505-19.01",2,15,"low or moderate income","9722/464",""),
("18703-1.01",2,20,W,"9725/958; 9725/964","503-509 Communipaw Ave"),
("15201-18.01",1,30,M,"9741/863; 9741/876",""),
("15201-19.01",1,30,M,"9741/920; 9741/932",""),
("15201-64.01",2,30,M,"9741/882; 9741/894",""),
("15201-1.01",6,30,M,"9741/900; 9741/914",""),
("20901-60",4,20,"low and moderate income, supportive housing","8973/252",""),
("30101-26",4,20,"low and moderate income","8902/663",""),
("29601-39",6,20,"3 at 50% of area median, 3 at 80%","9087/83",""),
("15004-28",4,30,"low and moderate income","9087/71",""),
("21201-9.01",42,30,"low and moderate income","9416/387","the restriction covers 54 homes; 687 Ocean (42) and 61 Virginia (12) add up to 54, so it is assumed to cover both"),
("21102-44.01",12,30,"low and moderate income","9416/387","see 687 Ocean Ave"),
("17504-16",1,30,M,"9851/482; 9851/502",""),
("15201-34.01",5,15,"2 moderate income, 3 workforce, rentals in a condo building","9924/913; 9924/957",""),
("22605-1",2,30,"moderate income","9925/70; 9925/92",""),
("23703-16",1,30,"low income","9832/431",""),
("23802-1.01",10,30,"5 low income, 5 moderate income","9970/986; 9971/1",""),
("13204-69",2,40,"1 low income, 1 moderate income","9992/439; 9992/446","the tax list still shows no homes; the state registers 18"),
("29504-36",2,40,"income-restricted, 80% of area median or less","9992/494; 9992/501",""),
("15603-7",2,30,"1 low income, 1 moderate income","10002/986; 10003/1",""),
("28201-18.01",1,40,"low income","10006/116; 10006/122","the agreement describes a 6-home building"),
("13204-50",2,40,"1 very low income, 1 moderate income","10007/690; 10007/696",""),
("24102-82",2,15,"low and moderate income, condos for sale","9796/153; 9796/188; 9881/700",""),
("7103-12.01",15,30,"low income","9755/236","610-620 Grove St; the tax list shows a shelter built 2023 and no homes"),
("9203-1",49,40,"affordable, level not stated","10005/457","planned 490-home building; 10%")]
D+=[ # third batch, Dec 23: redevelopment agency and housing authority documents (536 screened)
("12606-1",131,30,"60% of area median or less","9085/362","Brunswick Estates: 391-413 and 451-489 Montgomery St (lots 12606-1 and 13603-3) are one 131-home complex; all homes are counted on 12606-1"),
("22602-6",8,20,"low and moderate income","9292/769","agreement and state registration both say 8 homes; the tax list said 4"),
("25201-71",2,20,"low and moderate income","9078/470; 9229/302","474 and 480 Ocean Ave: 4 homes in all"),
("25201-1",2,20,"low and moderate income","9078/470; 9229/302","474 and 480 Ocean Ave: 4 homes in all"),
("6902-29",2,30,M,"9544/897","from the redevelopment agreement; 2 more workforce homes belong to a later phase at 367 Tenth St, not confirmed as built"),
("17505-4.01",2,15,"moderate income (80% of area median or less)","9446/557","15 years, or until the tax break ends if sooner"),
("18604-9",2,15,"moderate income (80% of area median or less)","9240/118","term counts from the deed (2017)")]
D=[(l,n,30,w,b,note) if l=="17003-8.01" else (l,n,y,w,b,note) for l,n,y,w,b,note in D]
D=[(l,n,y,w,b,"covers this 148-home building (the state also registers 148; the tax list says 159). 8 of the 16 may be at other sites" if l=="11502-1.03" else note) for l,n,y,w,b,note in D]
EXPIRED=[("11603-42","110 FIRST ST.",10,"5 low and 5 moderate income","9826/273","restriction ended June 9 2025, ten years after the first occupancy certificate"),("20201-55","223-225 WHITON ST.",2,"low income, two-family","9667/342; 9906/12","1999 restriction released by the city")]
NOT=[("6903-3.01","9544/490; 9545/304","special assessment agreement"),("6903-2.01","9544/375","special assessment agreement"),("6903-3.04","9544/458","special assessment agreement"),("6903-3.03","9544/412","special assessment agreement"),("21504-4.04","10007/42","easement"),("17301-12","9629/612","construction and conservation easement"),("21902.02-4","9518/607","declaration with the university; no affordability terms found")]
L={r["lot_id"]:r for r in csv.DictReader(open("jc_lot_portfolios.csv",encoding="utf-8"))}
rows=[]
for l,n,y,w,b,note in D:
    r=L[l]; rows.append(dict(address=r["address"],lot_id=l,homes=int(float(r["units"])),built="planned" if (l in ("9203-1","20102-40.01")) or "proposed" in r["units_source"] and "existing per" not in r["units_source"] else "built",restricted_homes=n,years=y or "",who=w,book_page=b,note=note,owner=r["owner"]))
for l,a,n,w,b,note in EXPIRED: rows.append(dict(address=a,lot_id=l,homes=int(float(L[l]["units"])),built="ended",restricted_homes=n,years="",who=w,book_page=b,note=note,owner=L[l]["owner"]))
rows.sort(key=lambda r:(["built","planned","ended"].index(r["built"]),-r["restricted_homes"]))
w=csv.DictWriter(open("out/city_affordability_agreements_2026-12-22.csv","w",newline="",encoding="utf-8-sig"),fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
f="affordable_housing_jc.csv"; b=open(f,"rb").read(3)==b"\xef\xbb\xbf"; A=list(csv.DictReader(open(f,encoding="utf-8-sig"))); H=list(A[0]); l0=lambda r:r["lot_id"]
l0=lambda r:r["lot_id"]
A=[r for r in A if not r["program"].startswith("City affordable housing agreement")]; have={r["lot_id"] for r in A}
for r in rows:
    if r["built"]!="built" or r["lot_id"] in have: continue
    whole=r["restricted_homes"]>=r["homes"] and l0(r)!="13204-69"
    A.append(dict(lot_id=r["lot_id"],development=r["address"].title().rstrip(".")+("" if whole else " (part of the building)"),program="City affordable housing agreement"+(f", {r['years']} years" if r["years"] else "")+": "+r["who"],units=str(r["restricted_homes"]),manager=""))
w=csv.DictWriter(open(f,"w",newline="",encoding="utf-8-sig" if b else "utf-8"),fieldnames=H);w.writeheader();w.writerows(A)
bl=[r for r in rows if r["built"]=="built"]; print(len(bl),"built:",sum(r["restricted_homes"] for r in bl),"restricted of",sum(r["homes"] for r in bl),"| planned",sum(r["built"]=="planned" for r in rows),sum(r["restricted_homes"] for r in rows if r["built"]=="planned"))
for r in rows: print(r["address"],r["homes"],r["restricted_homes"],r["years"],r["built"])
