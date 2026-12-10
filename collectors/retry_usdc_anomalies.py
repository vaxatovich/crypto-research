"""Retry only the 22 rate-limited USDC state checks, preserving completed checks."""
import csv,json,time,sys
from collections import Counter
from pathlib import Path
from audit_historical_abi import rpc,flag,USDC
from stablecoin_freezes import topic,decode,dump
OUT=Path('output');OUT.mkdir(exist_ok=True)
def main():
 p=list(Path('input').rglob('anomalies.json'));assert len(p)==1
 prior=json.loads(p[0].read_text());assert len(prior)==84
 assert Counter(r['status'] for r in prior)=={'confirmed_noop':62,'unavailable':22}
 result=[]
 for r in prior:
  if r['status']=='confirmed_noop':result.append(r);continue
  b=int(r['block_number']);w=r['wallet_hex'];expected=r['expected_state'];tx=r['transaction_hash'];idx=int(r['log_index'])
  item={k:v for k,v in r.items() if k not in ('status','error')}
  errors=[]
  for provider in ('tenderly','drpc'):
   try:
    assert int(rpc(provider,'eth_chainId',[]),16)==1
    rec=rpc(provider,'eth_getTransactionReceipt',[tx]);assert rec['transactionHash'].lower()==tx.lower() and int(rec['blockNumber'],16)==b and int(rec['status'],16)==1
    header=rpc(provider,'eth_getBlockByNumber',[hex(b),False]);assert rec['blockHash']==header['hash']
    logs=[l for l in rec['logs'] if int(l['logIndex'],16)==idx and l['address'].lower()==USDC and l['topics'][0].lower()==topic(r['event'])]
    assert len(logs)==1 and decode(logs[0],r['event'])==(w,None)
    bl=rpc(provider,'eth_getLogs',[{'address':USDC,'fromBlock':hex(b),'toBlock':hex(b),'topics':[[topic('Blacklisted(address)'),topic('UnBlacklisted(address)')],'0x'+'0'*24+w[2:]]}])
    assert isinstance(bl,list) and any(int(l['logIndex'],16)==idx and l['transactionHash'].lower()==tx.lower() for l in bl)
    assert all(l['blockHash']==header['hash'] and l['address'].lower()==USDC for l in bl)
    before,after=flag(provider,b-1,w),flag(provider,b,w)
    dump(OUT/'raw'/(tx+'.json'),{'receipt':rec,'header':header,'block_logs':bl,'before':before,'after':after,'provider':provider})
    item.update(before=before,after=after,same_block_logs=len(bl),provider=provider,status='confirmed_noop' if len(bl)==1 and before==after==expected else 'needs_order_or_state_review')
    break
   except Exception as e:errors.append(provider+':'+repr(e)[:250]);time.sleep(3)
  if 'status' not in item:item.update(status='unavailable',error='; '.join(errors))
  result.append(item);dump(OUT/'retry_progress.json',result);print('RETRY',json.dumps(item),flush=True);time.sleep(.5)
 assert len(result)==84
 dump(OUT/'anomalies.json',result)
 counts=dict(Counter(r['status'] for r in result));byevent={e:dict(Counter(r['status'] for r in result if r['event']==e)) for e in set(r['event'] for r in result)}
 dump(OUT/'summary.json',{'counts':counts,'by_event':byevent})
 print('RETRY_SUMMARY',json.dumps({'counts':counts,'by_event':byevent}),flush=True)
 return int(counts.get('unavailable',0)>0)
if __name__=='__main__':sys.exit(main())
