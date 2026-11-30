"""Independent dRPC checks of a reproducible sample, all ambiguous blocks and large outliers."""
import csv,json,random,sys
from pathlib import Path
from collections import Counter
from urllib.request import Request,urlopen
from stablecoin_freezes import CONTRACTS,topic,decode,dump
OUT=Path('output')
def rpc(method,params):
 req=Request('https://eth.drpc.org',data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research/1.0'})
 with urlopen(req,timeout=25) as r:j=json.load(r)
 if j.get('error') or j.get('result') is None:raise ValueError(str(j.get('error','null result'))[:200])
 return j['result']
def integer(x):return int(x,16)
def main():
 rows=[]
 for p in Path('input').rglob('balances.csv'):
  with p.open() as f:rows.extend(csv.DictReader(f))
 assert len(rows)==4109 and len({(r['tx'],r['index']) for r in rows})==4109
 assert integer(rpc('eth_chainId',[]))==1
 sample={}
 for token in ('USDT','USDC'):
  rr=sorted((r for r in rows if r['token']==token),key=lambda r:(r['tx'],int(r['index'])))
  for r in random.Random(7251).sample(rr,30)+sorted(rr,key=lambda r:int(r['prior_raw']),reverse=True)[:10]+[r for r in rr if r['status']=='ambiguous_boundary']:
   sample[(r['tx'],r['index'])]=r
 results=[]
 for r in sample.values():
  token=r['token'];addr=next(a for c,t,a in CONTRACTS if c=='ethereum' and t==token);b=int(r['block']);idx=int(r['index']);w=r['wallet'];tx=r['tx'];sig='AddedBlackList(address)' if token=='USDT' else 'Blacklisted(address)'
  item={'token':token,'tx':tx,'index':idx,'block':b,'wallet':w,'status':'failed'}
  try:
   rec=rpc('eth_getTransactionReceipt',[tx]);dump(OUT/'receipts'/f'{tx}.json',rec)
   hit=[l for l in rec['logs'] if integer(l['logIndex'])==idx and l['address'].lower()==addr and l['topics'][0].lower()==topic(sig)]
   assert rec['transactionHash'].lower()==tx.lower() and integer(rec['blockNumber'])==b and integer(rec['status'])==1 and len(hit)==1 and decode(hit[0],sig)==(w,None)
   block=rpc('eth_getBlockByNumber',[hex(b),False]);assert block['hash']==rec['blockHash']
   data={'to':addr,'data':'0x70a08231'+'0'*24+w[2:]}
   for label,tag in [('prior',hex(b-1)),('post',hex(b))]:
    v=rpc('eth_call',[data,tag]);assert len(v)==66;item[label]=integer(v)
   assert item['prior']==int(r['prior_raw']) and item['post']==int(r['post_raw'])
   # Compare actual same-block log identities and payload for wallet-related events.
   logs=rpc('eth_getLogs',[{'address':addr,'fromBlock':hex(b),'toBlock':hex(b)}]);assert isinstance(logs,list) and len(logs)<1000
   dump(OUT/'blocks'/f'{token}-{b}.json',logs)
   relevant=[l for l in logs if ('0'*24+w[2:]) in (''.join(l['topics'])+l['data']).lower()]
   assert len(relevant)==int(r['other_wallet_logs'])+1
   assert any(integer(l['logIndex'])==idx and l['transactionHash'].lower()==tx.lower() for l in relevant)
   item['status']='independent_boundary_match'
  except Exception as e:item['error']=type(e).__name__+':'+str(e)[:200]
  results.append(item);dump(OUT/'results.json',results)
  print('CHECK',json.dumps(item),flush=True)
 print('FINAL_AUDIT',json.dumps({'sample':len(results),'counts':dict(Counter(x['status'] for x in results))}),flush=True)
 return int(any(x['status']!='independent_boundary_match' for x in results))
if __name__=='__main__':sys.exit(main())
