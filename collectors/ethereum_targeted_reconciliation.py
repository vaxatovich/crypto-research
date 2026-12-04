"""Independent Ethereum targeted eth_getLogs audit. Do not mark full history verified from aggregate agreement."""
import csv,json,time,sys,os
from pathlib import Path
from datetime import date,timedelta
from urllib.request import Request,urlopen
from stablecoin_freezes import CONTRACTS,SIGS,topic,decode,dump,stamp,iso
RPC='https://gateway.tenderly.co/public/mainnet'
OUT=Path('output/targeted')
TARGETS=[('USDT','2020-10',125,0,7),('USDT','2021-04',20,0,0),('USDT','2023-08',16,0,0),('USDT','2024-09',45,1,15),('USDC','2024-09',8,0,None)]
COLLISIONS={23286682:{458:'0x7dae7f618260a6519990cc77629c45b320017545a91c035abfd07d50447fd8be'},23286683:{1130:'0x814e93da177d8d757658063b7858ff73dbfdd85831ce1794107463381c0fbb5c',1133:'0x0d0f195dd323968cd1b8c01bc30f0220c431da8cd039c8a964d8cd1c4612cbd7'},23286685:{1526:'0xdc5f20264d2ededc7c1a67a7b0db2b20ee5f17b6ebc47fbac6e6701fb21ccff0',1529:'0x760e2b6855ac9941e10523b5531a4747cfd1b29492125ba1fb10491f544de908'}}
FIELDS=['chain','token','contract','timestamp_utc','block_number','transaction_hash','log_index','index_scope','event','wallet_hex','destroyed_units_raw','source']
def rpc(method,params):
 for attempt in range(3):
  try:
   req=Request(RPC,data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research/1.0'})
   with urlopen(req,timeout=30) as r:j=json.load(r)
   if j.get('error') or j.get('result') is None:raise RuntimeError(str(j.get('error','null result'))[:200])
   time.sleep(.25);return j['result']
  except Exception:
   if attempt==2:raise
   time.sleep(2**attempt)
def integer(x):return int(x,16)
def bounds(d):
 with urlopen('https://coins.llama.fi/block/ethereum/'+str(stamp(str(d))),timeout=25) as r:return int(json.load(r)['height'])
def block(b):
 return rpc('eth_getBlockByNumber',[hex(b),False])
def get_logs(addr,topics,a,b,folder):
 try:
  logs=rpc('eth_getLogs',[{'address':addr,'topics':[topics],'fromBlock':hex(a),'toBlock':hex(b)}])
  if not isinstance(logs,list) or len(logs)>=1000:raise ValueError('capped or invalid')
  for l in logs:
   if l['address'].lower()!=addr or l['topics'][0].lower() not in topics or not a<=integer(l['blockNumber'])<=b or l.get('removed'):raise ValueError('filter mismatch')
  dump(folder/f'{a}-{b}.json',logs);return logs
 except Exception:
  if a==b or b-a<500:raise
  mid=(a+b)//2
  return get_logs(addr,topics,a,mid,folder)+get_logs(addr,topics,mid+1,b,folder)
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 if integer(rpc('eth_chainId',[]))!=1:raise ValueError('wrong chain')
 reports={}
 for token,m,*expected in TARGETS:
  key=token+'-'+m;folder=OUT/key
  try:
   d=date.fromisoformat(m+'-01');n=(d.replace(day=28)+timedelta(days=4)).replace(day=1)
   start,end=stamp(str(d)),stamp(str(n));lo=bounds(d)-128;hi=bounds(n)+128
   addr=next(a for c,t,a in CONTRACTS if c=='ethereum' and t==token);topics={topic(s):s for s in SIGS[token]}
   # Verify bracketing block timestamps, no assumption that time index is exact.
   if not integer(block(lo)['timestamp'])<start or not integer(block(hi)['timestamp'])>=end:raise ValueError('unbracketed dates')
   logs=[]
   for a in range(lo,hi+1,100000):logs+=get_logs(addr,list(topics),a,min(a+99999,hi),folder/'raw')
   seen={};blocks={};rows=[]
   for l in logs:
    b=integer(l['blockNumber'])
    if b not in blocks:
     blocks[b]=block(b);dump(folder/'blocks'/f'{b}.json',blocks[b])
    bb=blocks[b];ts=integer(bb['timestamp'])
    if bb['hash'].lower()!=l['blockHash'].lower():raise ValueError('block hash mismatch')
    if not start<=ts<end:continue
    sig=topics[l['topics'][0].lower()];wallet,amount=decode(l,sig);idx=integer(l['logIndex'])
    row=dict(zip(FIELDS,['ethereum',token,addr,iso(ts),b,l['transactionHash'].lower(),idx,'block',sig,wallet,amount,'tenderly_rpc']))
    k=(b,idx)
    if k in seen and seen[k]!=row:raise ValueError('conflicting log')
    seen[k]=row
   rows=list(seen.values());counts=[sum(r['event']==sig for r in rows) for sig in SIGS[token]]
   with (folder/'events.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
   reports[key]={'status':'collected','counts':counts,'reference':expected[:len(counts)],'matches_reference':counts==expected[:len(counts)]}
  except Exception as e:reports[key]={'status':'failed','error':str(e)[:300]}
  print('TARGET_RESULT',key,json.dumps(reports[key]),flush=True);dump(OUT/'summary.json',reports)
 collisions=[]
 addr=next(a for c,t,a in CONTRACTS if c=='ethereum' and t=='USDT')
 for b,idxs in COLLISIONS.items():
  try:
   logs=get_logs(addr,[topic(s) for s in SIGS['USDT']],b,b,OUT/'collisions')
   bb=block(b);dump(OUT/'collisions'/f'block-{b}.json',bb)
   for idx,tx in idxs.items():
    rec=rpc('eth_getTransactionReceipt',[tx]);dump(OUT/'collisions'/f'{tx}.json',rec)
    matches=[l for l in logs if integer(l['logIndex'])==idx]
    direct=[l for l in rec['logs'] if integer(l['logIndex'])==idx]
    ok=len(matches)==len(direct)==1 and matches[0]['transactionHash'].lower()==tx and rec['transactionHash'].lower()==tx and rec['blockHash'].lower()==bb['hash'].lower()==matches[0]['blockHash'].lower() and matches[0]['address'].lower()==direct[0]['address'].lower()==addr and matches[0]['topics']==direct[0]['topics'] and matches[0]['data']==direct[0]['data'] and integer(rec['status'])==1
    collisions.append({'block':b,'index':idx,'tx':tx,'verified':ok})
  except Exception as e:collisions.append({'block':b,'error':str(e)[:250],'verified':False})
  dump(OUT/'collision_results.json',collisions)
 print('COLLISION_RESULTS',json.dumps(collisions),flush=True)
 return int(not all(x.get('matches_reference') for x in reports.values()) or len(collisions)!=5 or not all(x['verified'] for x in collisions))
if __name__=='__main__':sys.exit(main())
