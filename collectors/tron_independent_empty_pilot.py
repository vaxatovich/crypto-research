"""Independent TronScan index pilot; empty responses never prove zero."""
import csv,json,time,urllib.request,urllib.parse,random,os
from pathlib import Path
key=os.environ.get('TRONSCAN_API_KEY','')
if not key: raise SystemExit('TRONSCAN_API_KEY missing')
rows=list(csv.DictReader(open('input/requires_validation.csv')))
cohort=[r for r in rows if r['status']=='empty_history_unverified' and r['freeze_utc'].startswith('2025-07')]
def b58(h):
 import hashlib
 b=bytes.fromhex(h.removeprefix('0x'))
 if len(b)==20:b=b'\x41'+b
 assert len(b)==21 and b[0]==65
 n=int.from_bytes(b+hashlib.sha256(hashlib.sha256(b).digest()).digest()[:4],'big')
 s=''
 while n:n,k=divmod(n,58);s='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'[k]+s
 return s
out=Path('output');out.mkdir(exist_ok=True)
sample=random.Random(20261201).sample(sorted(cohort,key=lambda r:(r['tx'],r['index'])),30)
# Historical controls and bounded batch. Raw responses retained; no balance certification.
from datetime import datetime,timezone
base='https://apilist.tronscanapi.com/api/token_trc20/transfers?'
def probe(params):
 req=urllib.request.Request(base+urllib.parse.urlencode(params),headers={'User-Agent':'crypto-research/1.0','Accept':'application/json','TRON-PRO-API-KEY':key})
 try:
  with urllib.request.urlopen(req,timeout=20) as f:return {'params':params,'response':json.load(f)}
 except Exception as e:return {'params':params,'error':str(e)}
 finally:time.sleep(0.6)
common={'limit':20,'start':0,'contract_address':'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'}
def ms(s):return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()*1000)
def transfers(p):return p.get('response',{}).get('token_transfers',[])
controls=[]
for day in ('2025-07-12','2023-01-01','2020-06-01'):
 start=ms(day)
 window=dict(common,start_timestamp=start,end_timestamp=start+86400000-1)
 p=probe(window);q=probe(dict(window,start=20))
 a,b=transfers(p),transfers(q)
 def ident(t):return (t.get('transaction_id'),t.get('from_address'),t.get('to_address'),t.get('quant'))
 valid=bool(a and b and all(start<=int(t.get('block_ts',0))<start+86400000 for t in a+b) and not(set(map(ident,a))&set(map(ident,b))))
 filtered=[]
 if a:
  t=a[0]
  for field,param in [('from_address','fromAddress'),('to_address','toAddress')]:
   if t.get(field):filtered.append(probe(dict(window,**{param:t[field]})))
 controls.append({'day':day,'pages':[p,q],'filters':filtered,'pagination_valid':valid,'filter_match':bool(a and len(filtered)==2 and all(ident(a[0]) in set(map(ident,transfers(x))) for x in filtered))})
(out/'historical-controls.json').write_text(json.dumps(controls,indent=2))
if not all(c['pagination_valid'] and c['filter_match'] for c in controls):raise SystemExit('Historical control gate failed; batch not attempted')
batch=random.Random(20261210).sample(sorted(cohort,key=lambda r:(r['tx'],r['index'])),min(120,len(cohort)))
for i,r in enumerate(batch):
 address=b58(r['wallet'])
 pages=[]
 # Compare direction-specific queries with the related-address index.
 for param in ('fromAddress','toAddress'):
  pages.append(probe(dict(common,**{param:address},start_timestamp=ms('2020-01-01'),end_timestamp=ms('2026-11-01')-1)))
 for offset in range(0,200,20):
  p=probe(dict(common,start=offset,relatedAddress=address,start_timestamp=ms('2020-01-01'),end_timestamp=ms('2026-11-01')-1))
  pages.append(p)
  if 'error' in p or len(transfers(p))<20:break
 (out/f'batch-{i:03}.json').write_text(json.dumps({'event':r,'pages':pages,'status':'unverified_raw_history'},indent=2))
print('Raw histories only; historical balances not certified',len(batch))
