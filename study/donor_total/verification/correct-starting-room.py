from pathlib import Path
import json, fractions, math
Q=fractions.Fraction
p=Q(1,10**6)
def raw(s): return {(e['seed'],e['side'],e.get('donor'),e['arm']):Q(e['fraction']) for e in json.loads((Path('study')/s/'results/raw.json').read_bytes())['rows']}
OO,DD,DO,OD=map(raw,['body_mirror','donor_mirror','scaled_donor','donor_total'])
S=[(51,53),(52,55),(54,55),(57,56),(58,56),(60,56)];out=[]
for i,j in S:
 def margins(c):
  q=lambda a:c[(i,'Y',None,'hist_'+a) if c is OO else (i,'Y',j,a)]
  h=q('H');w=sum(q(a) for a in 'NESW')/4;m=q('mean');b=c[i,'Y',None,'blind'];t=OO[i,'Y',None,'real_H'];return [h-w-p,h-m-p,h-b-p,h-t+p,p-w+m]
 a,b,c,z=map(margins,(OO,DD,DO,OD));hyp=[u-(w-v) for u,v,w in zip(a,b,c,strict=True)]; passes=lambda m:all(x>0 for x in m[:3]) and all(x>=0 for x in m[3:]);assert passes(a) and not passes(b) and passes(c)
 out.append({'recipient':i,'donor':j,'hypothetical_margins_pp':[float(100*w) for w in hyp], 'hypothetical_pass':passes(hyp),'measured_OD_pass':passes(z),'measured_OD_margins_pp':[float(100*w) for w in z],'actual_OD_H_minus_M_pp':float(100*(z[1]+p))})
print(json.dumps(dict(units='percentage points of edible food present',order=['aligned over shifts','aligned over mean','aligned over blind','aligned against real','shift ceiling vs mean'],base='OO',calculation='OO - (DO - DD) component-wise, exact rationals from binary64 meal fractions; display rounded to float after multiplying by 100. Not measured OD.',transfer_passes=sum(x['hypothetical_pass'] for x in out),shift_only=sum(x['hypothetical_margins_pp'][0]>0 for x in out),measured_passes=sum(x['measured_OD_pass'] for x in out),rows=out),indent=2))