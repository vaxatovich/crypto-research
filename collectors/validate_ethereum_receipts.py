"""Independent RPC receipt validation of indexed October pilot; not coverage proof."""
import csv,json,random,sys
from pathlib import Path
from stablecoin_freezes import RPC,CONTRACTS,SIGS,topic,decode,dump,number,iso
import urllib.request,time,json
class IndependentRPC:
 def call(self,method,params):
  errors=[]
  for url in ('https://ethereum-rpc.publicnode.com','https://eth.drpc.org','https://rpc.flashbots.net','https://1rpc.io/eth'):
   try:
    req=urllib.request.Request(url,data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research/1.0'})
    with urllib.request.urlopen(req,timeout=12) as res: data=json.load(res)
    if not isinstance(data.get('result'),dict):raise ValueError(str(data.get('error','null result'))[:160])
    return data['result']
   except Exception as e:errors.append(url+': '+str(e)[:100])
  raise RuntimeError('; '.join(errors))
 def block(self,b):return self.call('eth_getBlockByNumber',[hex(b),False])
def main():
 rpc=IndependentRPC();out=Path('output/receipt_audit');results=[]
 for token in ('USDT','USDC'):
  address=next(a for c,t,a in CONTRACTS if c=='ethereum' and t==token)
  paths=list(Path('input',token).rglob('events.csv'))
  if len(paths)!=1:raise ValueError('missing or ambiguous input')
  rows=list(csv.DictReader(paths[0].open()))
  if not rows:raise ValueError('empty input')
  ids={(r['transaction_hash'].lower(),int(r['log_index'])) for r in rows}
  if len(ids)!=len(rows):raise ValueError('duplicate input')
  rng=random.Random(7251)
  chosen=rng.sample(sorted(rows,key=lambda r:(r['transaction_hash'],int(r['log_index']))),min(30,len(rows)))
  chosen+= [r for r in rows if r['event'].startswith('Destroyed') and r not in chosen]
  for r in chosen:
   tx=r['transaction_hash'];idx=int(r['log_index']);item={'token':token,'tx':tx,'index':idx}
   try:
    rec=rpc.call('eth_getTransactionReceipt',[tx]);dump(out/token/(tx+'.json'),rec)
    if rec['transactionHash'].lower()!=tx.lower() or number(rec['status'])!=1:raise ValueError('receipt identity/status')
    b=number(rec['blockNumber'])
    if b!=int(r['block_number']):raise ValueError('block mismatch')
    block=rpc.block(b);dump(out/'blocks'/f'{b}.json',block)
    if block['hash'].lower()!=rec['blockHash'].lower() or iso(number(block['timestamp']))!=r['timestamp_utc']:raise ValueError('block hash/time mismatch')
    matches=[l for l in rec['logs'] if number(l['logIndex'])==idx]
    if len(matches)!=1:raise ValueError('log index mismatch')
    l=matches[0]
    if l['address'].lower()!=address or r['event'] not in SIGS[token] or l['topics'][0].lower()!=topic(r['event']):raise ValueError('contract/topic mismatch')
    w,d=decode(l,r['event'])
    if w!=r['wallet_hex'].lower() or ('' if d is None else str(d))!=r['destroyed_units_raw']:raise ValueError('ABI value mismatch')
    # Check whether the index omitted another relevant event in this receipt.
    for other in rec['logs']:
     if other['address'].lower()==address and other['topics'] and other['topics'][0].lower() in {topic(s) for s in SIGS[token]}:
      if (tx.lower(),number(other['logIndex'])) not in ids:raise ValueError('index omitted event within sampled receipt')
    item['status']='verified'
   except Exception as e:item.update(status='failed',error=str(e)[:200])
   results.append(item);dump(out/'results.json',results);print('RECEIPT',json.dumps(item),flush=True)
 print('SUMMARY',json.dumps({t:{'tested':sum(r['token']==t for r in results),'verified':sum(r['token']==t and r['status']=='verified' for r in results)} for t in ('USDT','USDC')}),flush=True)
 return int(any(r['status']!='verified' for r in results))
if __name__=='__main__':sys.exit(main())
