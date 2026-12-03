"""TRON full-history ledger reconstruction, sharded by wallet, conditional estimates only."""
import argparse,csv,json,hashlib,time,sys
from pathlib import Path
from collections import defaultdict,Counter
from datetime import datetime,timezone
from reconstruct_tron_balances import call,address,norm,dump,verify,TOKEN,HEX,stamp
START=1546300800000
CUTOFF=int(datetime(2026,11,1,tzinfo=timezone.utc).timestamp()*1000)
def pages(path,params,out,cap=50):
 seen=set()
 for i in range(cap):
  j=call(path,params);dump(out/f'{i:03}.json',{'query':params,'response':j})
  if j.get('success') is not True or not isinstance(j.get('data'),list):raise ValueError('bad page')
  yield from j['data']
  cursor=j.get('meta',{}).get('fingerprint')
  if not cursor:
   if len(j['data'])>=int(params['limit']):raise ValueError('full page without cursor')
   return
  if cursor in seen:raise ValueError('repeated cursor')
  seen.add(cursor);params={**params,'fingerprint':cursor}
 raise ValueError('page cap')
def head():
 b=call('/walletsolidity/getnowblock',body={})
 return int(b['block_header']['raw_data']['number']),int(b['block_header']['raw_data']['timestamp'])
def constant(origin,method,parameter=''):
 j=call('/walletsolidity/triggerconstantcontract',body={'owner_address':'41'+origin,'contract_address':'41'+HEX,'function_selector':method,'parameter':parameter,'visible':False})
 v=j.get('constant_result',[])
 if j.get('result',{}).get('result') is not True or len(v)!=1 or len(v[0])!=64:raise ValueError('constant call failed')
 return int(v[0],16)
def events(name,start,end,out):
 return list(pages('/v1/contracts/'+TOKEN+'/events',{'only_confirmed':'true','event_name':name,'min_timestamp':start,'max_timestamp':end,'limit':200,'order_by':'block_timestamp,asc'},out))
def main():
 p=argparse.ArgumentParser();p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,required=True);a=p.parse_args()
 out=Path('output');out.mkdir(exist_ok=True);hist=defaultdict(list)
 for f in sorted(Path('input/tron-history/monthly').glob('*.csv')):
  for r in csv.DictReader(f.open()):hist[address(r['wallet_hex'])].append(r)
 if not hist:raise ValueError('no history')
 assert sum(r['event']=='AddedBlackList(address)' and START<=stamp(r['timestamp_utc'])<CUTOFF for rr in hist.values() for r in rr)==9178
 contract=call('/wallet/getcontract',body={'value':'41'+HEX,'visible':False});dump(out/'contract.json',contract)
 origin=address(contract['origin_address']);h0=head()
 ownership=events('OwnershipTransferred',START,h0[1],out/'ownership')
 owners={origin,'0'*40,HEX,f'{constant(origin,"owner()"):040x}'}
 for e in ownership:owners.update(address(e['result'][str(i)]) for i in (0,1))
 if events('Deprecate',START,h0[1],out/'deprecate') or constant(origin,'deprecated()')!=0:raise ValueError('deprecated token')
 post=defaultdict(list)
 for e in events('DestroyedBlackFunds',CUTOFF,h0[1],out/'post_cutoff_burns'):
  post[address(e['result']['0'])].append((int(e['block_timestamp']),int(e['result']['1'])))
 wallets=sorted(w for w,rr in hist.items() if int(hashlib.sha256(w.encode()).hexdigest(),16)%a.shards==a.shard and any(r['event']=='AddedBlackList(address)' and stamp(r['timestamp_utc'])<CUTOFF for r in rr))
 fields=['wallet','tx','index','freeze_utc','balance_raw','status','snapshot_raw','ledger_raw','snapshot_block_min','snapshot_block_max','snapshot_time_min','snapshot_time_max','transfer_count','error']
 results=[];start=time.monotonic()
 for i,w in enumerate(wallets):
  rr=hist[w];freezes=[r for r in rr if r['event']=='AddedBlackList(address)' and START<=stamp(r['timestamp_utc'])<CUTOFF]
  items=[{'wallet':'0x'+w,'tx':r['transaction_hash'],'index':r['log_index'],'freeze_utc':r['timestamp_utc'],'status':'unavailable'} for r in freezes]
  try:
   if time.monotonic()-start>75*60:raise TimeoutError('shard deadline')
   if w in owners:raise ValueError('issuer or special wallet; nonstandard supply mutations')
   folder=out/'wallets'/w
   b0=head();balance=constant(origin,'balanceOf(address)','0'*24+w);b1=head()
   if b1[1]<b0[1] or b1[1]-b0[1]>60000:raise ValueError('unstable snapshot')
   params={'only_confirmed':'true','contract_address':TOKEN,'limit':200,'min_timestamp':START,'max_timestamp':b1[1],'order_by':'block_timestamp,asc'}
   changes=defaultdict(int);seen=set();transfers=0
   for r in pages('/v1/accounts/41'+w+'/transactions/trc20',params,folder/'transfer_pages'):
    if r.get('type')=='Approval':continue
    if r.get('type')!='Transfer' or address(r['token_info']['address'])!=HEX:raise ValueError('bad transfer schema')
    fr,to=address(r['from']),address(r['to']);t=int(r['block_timestamp']);v=int(r['value'])
    if not START<=t<=b1[1] or w not in (fr,to) or v<0:raise ValueError('filter mismatch')
    if b0[1]<=t<=b1[1]:raise ValueError('ambiguous snapshot boundary')
    k=(r['transaction_id'],fr,to,v,t)
    if k in seen:raise ValueError('ambiguous duplicate transfer')
    seen.add(k);transfers+=1;changes[t]+=v*(int(to==w)-int(fr==w))
   burns=defaultdict(list)
   for r in rr:
    if r['event']=='DestroyedBlackFunds(address,uint256)':burns[stamp(r['timestamp_utc'])].append(int(r['destroyed_units_raw']))
   for t,v in post[w]:
    if t<=b1[1]:burns[t].append(v)
   if any(t in changes or len(v)>1 or b0[1]<=t<=b1[1] for t,v in burns.items()):raise ValueError('ambiguous burn boundary')
   queries=defaultdict(list)
   for r,item in zip(freezes,items):queries[stamp(r['timestamp_utc'])].append(item)
   running=0
   for t in sorted(set(changes)|set(burns)|set(queries)):
    for item in queries[t]:
     item.update(snapshot_raw=balance,snapshot_block_min=b0[0],snapshot_block_max=b1[0],snapshot_time_min=b0[1],snapshot_time_max=b1[1],transfer_count=transfers)
     if t in changes or t in burns:item['status']='ambiguous_freeze_boundary'
     else:item.update(balance_raw=running,status='candidate_ledger_reconciled' if transfers else 'empty_history_unverified')
    running+=changes.get(t,0)
    if t in burns:
     if running!=burns[t][0]:raise ValueError('burn anchor mismatch')
     running-=burns[t][0]
    if running<0:raise ValueError('negative ledger')
   if running!=balance:raise ValueError('ledger mismatch')
   for item in items:item['ledger_raw']=running
  except Exception as e:
   for item in items:item.update(balance_raw='',status='unavailable',error=str(e)[:200])
  results+=items
  # No row is final before post-snapshot burn and governance checks below.
  with (out/'balances_preliminary.csv').open('a',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=fields)
   if i==0:writer.writeheader()
   writer.writerows(items)
  if (i+1)%20==0:print('PROGRESS',i+1,len(wallets),dict(Counter(r['status'] for r in results)),flush=True)
 try:
  h1=head()
  late=events('DestroyedBlackFunds',h0[1]+1,h1[1],out/'late_burns')
  new=defaultdict(list)
  for e in late:new[address(e['result']['0'])].append(int(e['block_timestamp']))
  governance=events('OwnershipTransferred',h0[1]+1,h1[1],out/'late_ownership')+events('Deprecate',h0[1]+1,h1[1],out/'late_deprecation')
  for item in results:
   if item['status'] in ('candidate_ledger_reconciled','empty_history_unverified') and (governance or any(t<=item['snapshot_time_max'] for t in new[address(item['wallet'])])):
    item.update(status='snapshot_reconciliation_required',balance_raw='')
 except Exception as e:
  for item in results:
   if item['status']=='candidate_ledger_reconciled':item.update(status='snapshot_reconciliation_required',balance_raw='',error=str(e)[:200])
 with (out/'balances.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(results)
 summary={'wallets':len(wallets),'freeze_events':len(results),'counts':dict(Counter(r['status'] for r in results)),'exact_event_balance_verified':False}
 dump(out/'summary.json',summary);print('TRON_MASS_SUMMARY',json.dumps(summary),flush=True)
if __name__=='__main__':main()
