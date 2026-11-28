"""Pilot only: reconstruct balances at freezes from subsequent verified destruction amounts.
Uses bounded TRC20 transfer histories, not current balances. Not a representative sample.
The output is conditional on completeness of the transfer index and historical ABI review.
"""
import csv, json, time, os, hashlib, random, re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError

TOKEN='TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'
HEX='a614f803b6fd780986a42c78ec9c7f77e6ded13c'
BASE='https://api.trongrid.io'
ALPHABET='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
TOPICS={'AddedBlackList(address)':'42e160154868087d6bfdc0ca23d96a1c1cfa32f1b72ba9ba27b69b98a0d819dc','DestroyedBlackFunds(address,uint256)':'61e6e66b0d6339b2980aecc6ccc0039736791f0ccde9ed512e789a7fbdd698c6'}
def norm(s):return s.lower().removeprefix('0x')
def address(s):
 h=norm(s)
 if len(h)==42 and h.startswith('41'):h=h[2:]
 if re.fullmatch('[0-9a-f]{40}',h):return h
 n=0
 for c in s:n=n*58+ALPHABET.index(c)
 raw=n.to_bytes((n.bit_length()+7)//8,'big')
 if len(raw)!=25 or raw[0]!=65 or hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4]!=raw[-4:]:raise ValueError('bad address')
 return raw[1:21].hex()
def stamp(s):return int(datetime.fromisoformat(s).timestamp()*1000)
def call(path,params=None,body=None):
 url=BASE+path+('?' + urlencode(params) if params else '')
 headers={'User-Agent':'crypto-research/0.2','Content-Type':'application/json'}
 if os.getenv('TRONGRID_API_KEY'):headers['TRON-PRO-API-KEY']=os.environ['TRONGRID_API_KEY']
 for attempt in range(4):
  try:
   req=Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers)
   with urlopen(req,timeout=25) as r:j=json.load(r)
   time.sleep(1.2)
   return j
  except (HTTPError,URLError,TimeoutError) as e:
   if isinstance(e,HTTPError) and e.code not in (429,500,502,503,504):raise
   if attempt==3:raise
   time.sleep(15*(attempt+1))
def dump(path,o):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(o,indent=2))
def verify(row,out):
 tx=row['transaction_hash'];rec=call('/walletsolidity/gettransactioninfobyid',body={'value':tx})
 dump(out/('receipt_'+tx+'.json'),rec)
 if norm(rec.get('id',''))!=norm(tx) or rec.get('blockNumber')!=int(row['block_number']) or rec.get('blockTimeStamp')!=stamp(row['timestamp_utc']) or rec.get('receipt',{}).get('result')!='SUCCESS':raise ValueError('receipt mismatch')
 l=rec['log'][int(row['log_index'])]
 if address(l['address'])!=HEX or norm(l['topics'][0])!=TOPICS[row['event']]:raise ValueError('event mismatch')
 data=norm(l.get('data',''))
 if len(data)%64:raise ValueError('malformed data')
 words=[norm(t) for t in l['topics'][1:]]+[data[i:i+64] for i in range(0,len(data),64)]
 if len(words)!=(2 if row['event'].startswith('Destroyed') else 1) or words[0]!='0'*24+address(row['wallet_hex']):raise ValueError('wallet mismatch')
 if row['event'].startswith('Destroyed') and int(words[1],16)!=int(row['destroyed_units_raw']):raise ValueError('amount mismatch')
def reconstruct(a,b,out):
 verify(a,out);verify(b,out)
 w=address(a['wallet_hex']);start=stamp(a['timestamp_utc']);end=stamp(b['timestamp_utc'])
 params={'only_confirmed':'true','contract_address':TOKEN,'limit':200,'min_timestamp':start,'max_timestamp':end,'order_by':'block_timestamp,asc'}
 cursors=set();seen=set();net=0;count=0
 for page in range(1,21):
  j=call('/v1/accounts/41'+w+'/transactions/trc20',params=params)
  dump(out/f'transfers_{page:03}.json',{'query':params,'response':j})
  if j.get('success') is not True or not isinstance(j.get('data'),list):raise ValueError('unexpected transfer response')
  for r in j['data']:
   if r.get('type')=='Approval':continue
   if r.get('type')!='Transfer':raise ValueError('unexpected record type')
   if address(r['token_info']['address'])!=HEX:raise ValueError('wrong token')
   t=int(r['block_timestamp']);fr=address(r['from']);to=address(r['to']);val=int(r['value'])
   if not start<=t<=end or val<0 or w not in (fr,to):raise ValueError('transfer filter mismatch')
   if t in (start,end):raise ValueError('ambiguous boundary transaction ordering')
   k=(r['transaction_id'],fr,to,val,t)
   if k in seen:raise ValueError('ambiguous duplicate transfer record')
   seen.add(k);count+=1;net+=val*(int(to==w)-int(fr==w))
  cursor=j.get('meta',{}).get('fingerprint')
  if not cursor:
   if len(j['data'])>=200:raise ValueError('full page without cursor')
   break
  if cursor in cursors:raise ValueError('repeated cursor')
  cursors.add(cursor);params['fingerprint']=cursor
 else:raise ValueError('page limit')
 burned=int(b['destroyed_units_raw']);estimate=burned-net
 if estimate<0:raise ValueError('negative reconstructed balance')
 return {'transfer_count':count,'net_transfers_raw':net,'burn_anchor_raw':burned,'estimated_freeze_balance_raw':estimate,'status':'conditional_estimate_not_verified'}
def main():
 out=Path('output/reconstruction');out.mkdir(parents=True,exist_ok=True)
 rows=defaultdict(list)
 for p in sorted(Path('input/tron-history/monthly').glob('*.csv')):
  for r in csv.DictReader(p.open()):rows[r['wallet_hex']].append(r)
 if not rows:raise ValueError('missing historical artifact')
 candidates=defaultdict(list)
 for w,rr in rows.items():
  rr.sort(key=lambda r:(int(r['block_number']),r['transaction_hash'],int(r['log_index'])))
  for a,b in zip(rr,rr[1:]):
   if a['event']!='AddedBlackList(address)' or b['event']!='DestroyedBlackFunds(address,uint256)':continue
   elapsed=stamp(b['timestamp_utc'])-stamp(a['timestamp_utc'])
   if not (0<elapsed<=14*86400000 and int(b['block_number'])>int(a['block_number']) and int(b['destroyed_units_raw'])>0):continue
   if sum(r['block_number']==a['block_number'] for r in rr)>1 or sum(r['block_number']==b['block_number'] for r in rr)>1:continue
   candidates[a['timestamp_utc'][:4]].append((a,b))
 rng=random.Random(7251);sample=[]
 for y,pairs in sorted(candidates.items()):
  sample.extend(rng.sample(pairs,min(2,len(pairs))))
 print('CANDIDATES',json.dumps({y:len(v) for y,v in candidates.items()}),'SAMPLE',len(sample),flush=True)
 results=[]
 for i,(a,b) in enumerate(sample):
  row={'wallet':a['wallet_hex'],'freeze_tx':a['transaction_hash'],'burn_tx':b['transaction_hash'],'freeze_utc':a['timestamp_utc'],'burn_utc':b['timestamp_utc']}
  try:row.update(reconstruct(a,b,out/f'case_{i:02}'))
  except Exception as e:row.update(status='failed',error=str(e)[:250])
  results.append(row);dump(out/'results.json',results);print('RECONSTRUCTION',json.dumps(row),flush=True)
 print('RESULTS',json.dumps({'cases':len(results),'conditional_estimates':sum(r['status']=='conditional_estimate_not_verified' for r in results)}),flush=True)
if __name__=='__main__':main()
