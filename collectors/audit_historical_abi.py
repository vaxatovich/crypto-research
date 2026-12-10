"""Audit historical USDC blacklist state transitions, upgrade migration, and USDT deprecation.
Block-boundary reads do not identify an intra-block state if multiple actions occur."""
import csv,json,sys,time
from collections import Counter,defaultdict
from pathlib import Path
from stablecoin_freezes import topic,dump,http,decode
OUT=Path('output');OUT.mkdir(exist_ok=True)
USDC='0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
USDT='0xdac17f958d2ee523a2206206994597c13d831ec7'
RPC={'tenderly':'https://gateway.tenderly.co/public/mainnet','drpc':'https://eth.drpc.org'}
UPGRADES=[
('2020-08-27','0xe6f0f754398d89583da8e4229c5d7aaa00739a3ae334ecfc2839ac396b4836e3','0xb7277a6e95992041568d9391d09d0122023778a2'),
('2021-04-26','0xe2e40640ffd5f76538cd23660cf56f00bfebd5fe925ebad6b8067c4cee18a2c3','0xa2327a938febf5fec13bacfb16ae10ecbc4cbdcf'),
('2024-01-08','0xae3ad89e569f27d47a8a02999a6d937c12aaa6bc50e66650e7cbd3244bde9951','0x43506849d7c04f9138d1a2050bbf3a0c054402dd')]
def rpc(p,m,args):
 for i in range(3):
  try:
   r=http(RPC[p],{'jsonrpc':'2.0','id':1,'method':m,'params':args})
   if r.get('error') or r.get('result') is None:raise RuntimeError(str(r.get('error','null'))[:180])
   time.sleep(.12);return r['result']
  except Exception:
   if i==2:raise
   time.sleep(2**i)
def call(p,addr,sig,b,w=None):
 v=rpc(p,'eth_call',[{'to':addr,'data':topic(sig)[:10]+('0'*24+w[2:] if w else '')},hex(b)])
 assert len(v)==66
 return int(v,16)
def flag(p,b,w): 
 v=call(p,USDC,'isBlacklisted(address)',b,w);assert v in (0,1);return v
def rows():
 allrows=[]
 for p in Path('input/history').glob('ethereum-history-USDC-*'):
  y=int(p.name[-4:])
  if y not in (2020,2021):continue
  for f in p.rglob('events.csv'):
   allrows+=list(csv.DictReader(f.open()))
 for p in Path('input/recovery').glob('ethereum-canonical-repair-USDC-*'):
  allrows+=list(csv.DictReader((p/'merged_events.csv').open()))
 for p in Path('input/targeted').rglob('events.csv'):
  if p.parent.name=='USDC-2024-09':
   allrows=[r for r in allrows if not r['timestamp_utc'].startswith('2024-09')]+list(csv.DictReader(p.open()))
 assert len(allrows)==1156,len(allrows)
 assert len({(r['transaction_hash'],r['log_index']) for r in allrows})==1156
 return sorted(allrows,key=lambda r:(int(r['block_number']),int(r['log_index'])))
def main():
 rr=rows();state={};anomalies=[];byblock=Counter((r['wallet_hex'],r['block_number']) for r in rr)
 for r in rr:
  new=r['event']=='Blacklisted(address)';w=r['wallet_hex'];old=state.get(w,False)
  if old==new:anomalies.append({**r,'expected_state':int(new)})
  state[w]=new
 assert len(anomalies)==84,len(anomalies)
 for p in RPC:assert int(rpc(p,'eth_chainId',[]),16)==1
 report=[]
 for date,tx,expected in UPGRADES:
  item={'date':date,'tx':tx,'expected_implementation':expected,'providers':{}}
  for p in RPC:
   try:
    rec=rpc(p,'eth_getTransactionReceipt',[tx]);dump(OUT/'upgrades'/p/(tx+'.json'),rec)
    b=int(rec['blockNumber'],16);assert rec['transactionHash'].lower()==tx and int(rec['status'],16)==1
    logs=[l for l in rec['logs'] if l['address'].lower()==USDC and l['topics'][0].lower()==topic('Upgraded(address)')]
    assert len(logs)==1
    impl='0x'+(logs[0]['topics'][1] if len(logs[0]['topics'])>1 else logs[0]['data'])[-40:].lower()
    assert impl==expected
    slot=topic('org.zeppelinos.proxy.implementation')
    before=rpc(p,'eth_getStorageAt',[USDC,slot,hex(b-1)])
    after=rpc(p,'eth_getStorageAt',[USDC,slot,hex(b)])
    assert '0x'+after[-40:].lower()==expected
    header=rpc(p,'eth_getBlockByNumber',[hex(b),False]);assert header['hash']==rec['blockHash']
    code=rpc(p,'eth_getCode',[expected,hex(b)]);assert len(code)>2
    from Crypto.Hash import keccak
    h=keccak.new(digest_bits=256);h.update(bytes.fromhex(code[2:]))
    item['providers'][p]={'block':b,'block_hash':header['hash'],'timestamp':int(header['timestamp'],16),'before':before,'after':after,'code_hash':h.hexdigest(),'self_before':flag(p,b-1,USDC),'self_after':flag(p,b,USDC),'blacklist_logs_in_receipt':sum(l['address'].lower()==USDC and l['topics'][0].lower() in (topic('Blacklisted(address)'),topic('UnBlacklisted(address)')) for l in rec['logs'])}
   except Exception as e:item['providers'][p]={'error':repr(e)[:250]}
  report.append(item);dump(OUT/'upgrade_results.json',report);print('UPGRADE',json.dumps(item),flush=True)
 # Compare all previously active addresses before and after the migration, not just one example.
 last=report[-1]['providers'].get('tenderly',{});migration=[]
 if 'block' in last:
  b=last['block'];st={}
  for r in rr:
   if int(r['block_number'])>=b:break
   st[r['wallet_hex']]=r['event']=='Blacklisted(address)'
  for w in sorted(w for w,v in st.items() if v):
   item={'wallet':w,'block':b}
   try:
    item.update(before=flag('tenderly',b-1,w),after=flag('tenderly',b,w))
   except Exception as e:item['error']=repr(e)[:150]
   migration.append(item);dump(OUT/'migration.json',migration)
 # Audit all apparent no-op logs using a full relevant block event set and prior/post flags.
 checks=[]
 for r in anomalies:
  b=int(r['block_number']);w=r['wallet_hex'];expected=r['expected_state']
  item={k:r[k] for k in ('wallet_hex','event','block_number','transaction_hash','log_index','expected_state')}
  try:
   rec=rpc('drpc','eth_getTransactionReceipt',[r['transaction_hash']])
   logs=[l for l in rec['logs'] if int(l['logIndex'],16)==int(r['log_index']) and l['address'].lower()==USDC and l['topics'][0].lower()==topic(r['event'])]
   assert len(logs)==1 and decode(logs[0],r['event'])==(w,None) and int(rec['status'],16)==1
   blocklogs=rpc('drpc','eth_getLogs',[{'address':USDC,'fromBlock':hex(b),'toBlock':hex(b),'topics':[[topic('Blacklisted(address)'),topic('UnBlacklisted(address)')],'0x'+'0'*24+w[2:]]}])
   assert isinstance(blocklogs,list) and any(int(l['logIndex'],16)==int(r['log_index']) for l in blocklogs)
   item.update(before=flag('drpc',b-1,w),after=flag('drpc',b,w),same_block_logs=len(blocklogs))
   item['status']='confirmed_noop' if len(blocklogs)==1 and item['before']==item['after']==expected else 'needs_order_or_state_review'
   dump(OUT/'anomaly_raw'/(r['transaction_hash']+'.json'),{'receipt':rec,'blocklogs':blocklogs})
  except Exception as e:item.update(status='unavailable',error=repr(e)[:200])
  checks.append(item);dump(OUT/'anomalies.json',checks)
 # USDT deprecation flag and code at representative historical freeze blocks.
 tether=[]
 for b in (11132996,18715950,25440370,26309277):
  item={'block':b}
  for p in RPC:
   try:
    code=rpc(p,'eth_getCode',[USDT,hex(b)])
    from Crypto.Hash import keccak
    h=keccak.new(digest_bits=256);h.update(bytes.fromhex(code[2:]))
    item[p]={'deprecated':call(p,USDT,'deprecated()',b),'code_hash':h.hexdigest()}
   except Exception as e:item[p]={'error':repr(e)[:200]}
  tether.append(item);dump(OUT/'tether_checks.json',tether)
 summary={'event_rows':len(rr),'apparent_noops':len(anomalies),'anomalies':dict(Counter(x['status'] for x in checks)),'migration':dict(Counter(str((x.get('before'),x.get('after'))) for x in migration)),'migration_total':len(migration),'upgrade_results':report,'tether_checks':tether}
 dump(OUT/'summary.json',summary);print('ABI_SUMMARY',json.dumps(summary),flush=True)
if __name__=='__main__':main()
