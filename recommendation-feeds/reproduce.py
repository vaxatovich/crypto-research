"""Reproduce the main descriptive results from the public snapshot."""
from pathlib import Path
import csv, math, statistics, datetime
base=Path(__file__).resolve().parent
with (base/'observations.csv').open(encoding='utf-8') as f:
    rows=list(csv.DictReader(f))
assert len(rows)==136
for name in ('CRYPTUS','Coin Bureau','Finematics'):
    group=[r for r in rows if r['channel']==name]
    for label,sub in [('all',group),('age_ge_7',[r for r in group if (datetime.date.fromisoformat(r['snapshot'])-datetime.date.fromisoformat(r['published'])).days>=7]),('views_ge_5000',[r for r in group if int(r['views'])>=5000])]:
        v=sorted([int(r['views']) for r in sub],reverse=True)
        k=math.ceil(len(v)/5)
        top_v={r['row'] for r in sorted(sub,key=lambda r:(-int(r['views']),int(r['row'])))[:k]}
        top_c={r['row'] for r in sorted(sub,key=lambda r:(-int(r['comments'])/int(r['views']),int(r['row'])))[:k]}
        print(name,label,'n=',len(v),'top_n=',k,'top_share=',round(100*sum(v[:k])/sum(v),4),'max/median=',round(v[0]/statistics.median(v),4),'overlap=',len(top_v&top_c))
print('Pilot studies: source Table B1, https://doi.org/10.37016/mr-2020-193')
with (base/'instagram_pilots.csv').open(encoding='utf-8') as f:
    for r in csv.DictReader(f):
        print(r['version'],*[round(1000*int(r[k])/int(r['impressions']),2) for k in ('thruplays','completed','clicks')])
