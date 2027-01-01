import csv,collections,re
csv.field_size_limit(10**9)
R=lambda f:list(csv.DictReader(open(f,encoding='utf-8-sig',errors='replace')))
L=R('jc_lot_portfolios.csv');u=lambda r:float(r['units'] or 0)
blk=collections.defaultdict(list)
for r in L: blk[r['lot_id'].split('-')[0]].append(r)
reg=R('bhi_registry_jc.csv');B={x['bhi_registration']:x for x in reg}
same=lambda a,b: (a['portfolio_id'] and a['portfolio_id']==b['portfolio_id']) or a['owner'][:12]==b['owner'][:12]
n=lambda b:int(re.match(r'\d+',b)[0])
out=[]
for r in L:
    if u(r)<5 or not r['bhi_units_vs_ours'].startswith('differs'): continue
    s=float(r['bhi_units'] or 0);o=u(r);d=s-o
    if abs(d)<max(3,.1*max(s,o)): k='small';note=''
    else:
        b=r['lot_id'].split('-')[0]; near=[x for bb in blk if abs(n(bb)-n(b))<=2 for x in blk[bb] if x['lot_id']!=r['lot_id'] and same(x,r)]
        un=[x for x in near if not x['bhi_registrations'] and u(x)>0]; k='open';note=''
        if d>0:
            t=sum(map(u,un))
            if un and abs(o+t-s)<=max(2,.12*s): k='covers other lots'; note='+'.join(f"{x['address']} {int(u(x))}" for x in un[:5])
            else:
                for x in un:
                    if abs(o+u(x)-s)<=max(1,.06*s): k='covers other lots';note=f"{x['address']} {int(u(x))}"
                if k=='open': note='near unregistered: '+'; '.join(f"{x['address'][:18]} {int(u(x))}" for x in un[:4])
    out.append((k,r,s,note))
if __name__=='__main__':
    print(collections.Counter(k for k,*_ in out))
    for k,r,s,no in sorted(out,key=lambda x:-abs(x[2]-u(x[1]))):
        if k=='covers other lots': print('C',r['address'][:22],int(u(r)),int(s),no[:120])
    for k,r,s,no in sorted(out,key=lambda x:-abs(x[2]-u(x[1]))):
        if k=='open': print('O',r['lot_id'],r['address'][:22],int(u(r)),int(s),r['units_source'][16:40],r['building'][:18],r['year_built'],r['tenure'][:8],'|',r['owner'][:20],'|',no[:90])
