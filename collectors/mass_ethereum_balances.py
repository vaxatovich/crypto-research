"""Mass Ethereum prior-block balance snapshots; preserve unverified and ambiguous cases."""
import argparse,csv,json,os,sys,time
from pathlib import Path
from collections import defaultdict
from urllib.request import Request,urlopen
from stablecoin_freezes import CONTRACTS,SIGS,topic,decode,dump,iso
PROVIDERS=['https://gateway.tenderly.co/public/mainnet','https://eth.drpc.org']
def rpc(method,params,preferred=0):
 errors=[]
 for u in PROVIDERS[preferred:]+PROVIDERS[:preferred]:
  try:
   req=Request(u,data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research/1.0'})
   with urlopen(req,timeout=15) as r:j=json.load(r)
   if j.get('error') or j.get('result') is None:raise ValueError(str(j.get('error','null result'))[:120])
   time.sleep(.15);return j['result'],u
  except Exception as e:errors.append(type(e).__name__+':'+str(e)[:100]);time.sleep(.4)
 raise RuntimeError('; '.join(errors))
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def integer(x):return int(x,16)
def get_input(token,year):
 root=Path('input/year');target=Path('input/targeted');audit=Path('input/disputed')
 if (root/'merged_events.csv').exists():
  rows=read(root/'merged_events.csv')
  for p in root.rglob('partial_events.csv'):rows.extend(read(p))
 else:
  rows=[]
  for p in root.rglob('events.csv'):rows.extend(read(p))
 # Replace complete independently audited months.
 for p in target.rglob('events.csv'):
  m=p.parent.name
  if not m.startswith(token+'-'+str(year)):continue
  month=m[len(token)+1:];rows=[r for r in rows if not r['timestamp_utc'].startswith(month)]+read(p)
 # Recover four canonical events in USDT years; seven incompatible claims yield no logs.
 if token=='USDT':
  addr=next(a for c,t,a in CONTRACTS if c=='ethereum' and t==token)
  tmap={topic(s):s for s in SIGS[token]}
  for p in audit.glob('0x*.json'):
   a=json.loads(p.read_text())
   for v in a.get('providers',{}).values():
    rec=v.get('receipt',{}).get('result');block=v.get('block',{}).get('result')
    if not rec or not block:continue
    ts=iso(integer(block['timestamp']))
    if ts[:4]!=str(year):break
    if rec['blockHash']!=block['hash'] or rec['blockNumber']!=block['number'] or integer(rec['status'])!=1:continue
    for l in rec['logs']:
     if l['address'].lower()!=addr or not l['topics'] or l['topics'][0].lower() not in tmap:continue
     sig=tmap[l['topics'][0].lower()];w,amount=decode(l,sig)
     rows.append({'chain':'ethereum','token':token,'contract':addr,'timestamp_utc':ts,'block_number':str(integer(l['blockNumber'])),'transaction_hash':rec['transactionHash'].lower(),'log_index':str(integer(l['logIndex'])),'event':sig,'wallet_hex':w,'destroyed_units_raw':'' if amount is None else str(amount)})
    break
 ids={}
 for r in rows:
  if r['token']!=token or r['chain']!='ethereum' or r['timestamp_utc'][:4]!=str(year):raise ValueError('input mismatch')
  k=(r['transaction_hash'].lower(),int(r['log_index']))
  if k in ids:
   for field in ('event','wallet_hex','block_number','destroyed_units_raw','timestamp_utc'):
    if ids[k][field]!=r[field]:raise ValueError('conflicting duplicate '+str(k))
  ids[k]=r
 rows=list(ids.values())
 assert len(rows)==len({(int(r['block_number']),int(r['log_index'])) for r in rows})
 return sorted((r for r in rows if r['event'] in ('AddedBlackList(address)','Blacklisted(address)')),key=lambda r:(int(r['block_number']),int(r['log_index'])))
def main():
 p=argparse.ArgumentParser();p.add_argument('--token',required=True);p.add_argument('--year',type=int,required=True);p.add_argument('--expected',type=int,required=True);a=p.parse_args()
 out=Path('output');out.mkdir(exist_ok=True)
 rows=get_input(a.token,a.year)
 print('INPUT_FREEZES',len(rows),'EXPECTED',a.expected,flush=True)
 if len(rows)!=a.expected:raise ValueError('input count does not match reconciled reference')
 dump(out/'input.json',rows)
 addr=next(v for c,t,v in CONTRACTS if c=='ethereum' and t==a.token)
 for u in PROVIDERS:
  # check chain on actual endpoint, not on fallback.
  req=Request(u,data=b'{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}',headers={'Content-Type':'application/json'})
  try:
   with urlopen(req,timeout=10) as f:assert int(json.load(f)['result'],16)==1
  except Exception as e:print('CHAIN_PROBE',u,type(e).__name__,flush=True)
 fields=['token','year','wallet','tx','block','index','prior_raw','post_raw','status','prior_provider','post_provider','other_wallet_logs','receipt_match','error']
 counts=defaultdict(int);cached={};start=time.monotonic()
 with (out/'balances.csv').open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
  for r in rows:
   b=int(r['block_number']);idx=int(r['log_index']);w=r['wallet_hex'];tx=r['transaction_hash'].lower()
   item={'token':a.token,'year':a.year,'wallet':w,'tx':tx,'block':b,'index':idx,'status':'unavailable'}
   try:
    if time.monotonic()-start>65*60:raise TimeoutError('job deadline')
    data={'to':addr,'data':'0x70a08231'+'0'*24+w[2:]}
    if b not in cached:
     logs,provider=rpc('eth_getLogs',[{'address':addr,'fromBlock':hex(b),'toBlock':hex(b)}])
     if not isinstance(logs,list) or len(logs)>=1000:raise ValueError('block log response invalid or capped')
     dump(out/'raw'/'blocks'/f'{b}.json',{'provider':provider,'logs':logs})
     cached[b]=logs
    logs=cached[b]
    hits=[l for l in logs if integer(l['logIndex'])==idx and l['transactionHash'].lower()==tx and l['address'].lower()==addr and l['topics'][0].lower()==topic(r['event'])]
    if len(hits)!=1 or decode(hits[0],r['event'])!=(w,None):raise ValueError('event mismatch')
    item['receipt_match']='block_log_match'
    others=[l for l in logs if integer(l['logIndex'])!=idx and ('0'*24+w[2:]) in (''.join(l.get('topics',[]))+l.get('data','')).lower()]
    item['other_wallet_logs']=len(others)
    for label,tag in [('prior',hex(b-1)),('post',hex(b))]:
     v,p=rpc('eth_call',[data,tag])
     if not isinstance(v,str) or len(v)!=66:raise ValueError('malformed balance')
     item[label+'_raw']=integer(v);item[label+'_provider']=p
    # Prior/post equality and no observed wallet-related token logs is a conservative candidate,
    # not proof of exact intra-transaction state; historical ABI and global balance changes remain to audit.
    item['status']='candidate_equal_boundary' if not others and item['prior_raw']==item['post_raw'] else 'ambiguous_boundary'
   except Exception as e:item['error']=str(e)[:200]
   counts[item['status']]+=1;writer.writerow(item);f.flush()
   if sum(counts.values())%50==0:print('PROGRESS',dict(counts),flush=True)
 dump(out/'summary.json',{'expected':a.expected,'counts':dict(counts),'exact_event_balance_verified':False})
 print('MASS_SUMMARY',json.dumps(dict(counts)),flush=True)
if __name__=='__main__':main()
