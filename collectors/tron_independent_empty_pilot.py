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
# Positive control: USDT contract-wide transfer feed, then address filters derived from actual returned transfers.
base='https://apilist.tronscanapi.com/api/token_trc20/transfers?'
def probe(params):
 url=base+urllib.parse.urlencode(params)
 req=urllib.request.Request(url,headers={'User-Agent':'crypto-research/1.0','Accept':'application/json','TRON-PRO-API-KEY':key})
 try:
  with urllib.request.urlopen(req,timeout=20) as f: return {'params':params,'response':json.load(f)}
 except Exception as e: return {'params':params,'error':str(e)}
 finally: time.sleep(1)
common={'limit':20,'start':0,'contract_address':'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'}
checks=[probe(common)]
transfers=checks[0].get('response',{}).get('token_transfers',[])
if transfers:
 t=transfers[0]
 for field in ('from_address','to_address'):
  a=t.get(field)
  if a:
   for param in ('relatedAddress','fromAddress' if field=='from_address' else 'toAddress'):
    checks.append(probe(dict(common,**{param:a})))
(out/'positive-controls.json').write_text(json.dumps(checks,indent=2))
if not transfers: raise SystemExit('Contract-wide positive control returned no transfers')
for i,r in enumerate(sample[:5]):
 result={'event':r,'checks':[]}
 for direction in ('fromAddress','toAddress'):
  try:
   address=b58(r['wallet'])
   q=urllib.parse.urlencode({'limit':20,'start':0,'contract_address':'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t',direction:address,'sort':'block_timestamp'})
   url='https://apilist.tronscanapi.com/api/token_trc20/transfers?'+q
   req=urllib.request.Request(url,headers={'User-Agent':'crypto-research/1.0','Accept':'application/json','TRON-PRO-API-KEY':key})
   with urllib.request.urlopen(req,timeout=20) as f: data=json.load(f)
   result['checks'].append({'direction':direction,'url':url,'response':data})
  except Exception as e:result['checks'].append({'direction':direction,'error':str(e)})
  time.sleep(1)
 (out/f'{i:02}.json').write_text(json.dumps(result,indent=2))
print('Pilot only; no zero balances certified',len(sample))
