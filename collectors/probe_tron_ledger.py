"""Full-ledger positive-control pilot; only ordinary wallets, no claim of population coverage."""
import csv,json,random
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
from Crypto.Hash import keccak
from reconstruct_tron_balances import call,address,norm,dump,verify,TOKEN,HEX,stamp
CUTOFF=1793491200000 # 2026-11-01 00:00:00 UTC; checked below
START=1546300800000 # 2019-01-01
def sig(s):
 h=keccak.new(digest_bits=256);h.update(s.encode());return h.hexdigest()
def pages(path,params,out,cap=30):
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
def positive_receipt(r,w,out):
 tx=r['transaction_id'];rec=call('/walletsolidity/gettransactioninfobyid',body={'value':tx});dump(out/'transfer_receipt.json',rec)
 if norm(rec.get('id',''))!=norm(tx) or int(rec['blockTimeStamp'])!=int(r['block_timestamp']):raise ValueError('transfer receipt identity')
 match=0
 for l in rec.get('log',[]):
  t=l.get('topics',[])
  if len(t)!=3 or address(l['address'])!=HEX or norm(t[0])!=sig('Transfer(address,address,uint256)'):continue
  if norm(t[1])[-40:]==address(r['from']) and norm(t[2])[-40:]==address(r['to']) and int(norm(l.get('data','0')) or '0',16)==int(r['value']):match+=1
 if match!=1:raise ValueError('positive control receipt mismatch or ambiguous transfer')
def main():
 out=Path('output/ledger_probe');out.mkdir(parents=True,exist_ok=True)
 assert CUTOFF==int(datetime(2026,11,1,tzinfo=timezone.utc).timestamp()*1000)
 history=defaultdict(list)
 for p in Path('input/tron-history/monthly').glob('*.csv'):
  for r in csv.DictReader(p.open()):history[address(r['wallet_hex'])].append(r)
 if not history:raise ValueError('missing history')
 contract=call('/wallet/getcontract',body={'value':'41'+HEX,'visible':False});dump(out/'contract.json',contract)
 origin=address(contract['origin_address'])
 h0=head()
 ownership=events('OwnershipTransferred',START,h0[1],out/'ownership')
 owners={origin,'0'*40,HEX}
 for e in ownership:owners.update(address(e['result'][str(i)]) for i in (0,1))
 current_owner=f'{constant(origin,"owner()"):040x}'
 owners.add(current_owner)
 dep=events('Deprecate',START,h0[1],out/'deprecate')
 if dep or constant(origin,'deprecated()')!=0:raise ValueError('deprecated implementation: stop')
 print('CONTRACT_CHECK',json.dumps({'excluded_owners':len(owners),'ownership_events':len(ownership),'deprecations':len(dep)}),flush=True)
 # Latest state snapshot can move across blocks. Reject any wallet movement in the bracket.
 rng=random.Random(7251);sample=[]
 for year in ['2020','2022','2024','2025','2026']:
  eligible=[]
  for w,rr in history.items():
   if w in owners or any(r['event'].startswith('Destroyed') for r in rr):continue
   adds=sorted([r for r in rr if r['event']=='AddedBlackList(address)' and r['timestamp_utc'][:4]==year],key=lambda r:r['timestamp_utc'])
   if adds:eligible.append((w,adds[0]))
  if eligible:sample.extend(rng.sample(sorted(eligible,key=lambda p:p[0]),min(2,len(eligible))))
 print('SAMPLE',len(sample),flush=True)
 results=[]
 for i,(w,freeze) in enumerate(sample):
  folder=out/f'case_{i:02}';row={'wallet':'0x'+w,'freeze_tx':freeze['transaction_hash'],'freeze_utc':freeze['timestamp_utc']}
  try:
   verify(freeze,folder)
   b0=head();balance=constant(origin,'balanceOf(address)','0'*24+w);b1=head()
   if b1[0]<b0[0] or b1[1]<b0[1] or b1[1]-b0[1]>60000:raise ValueError('unstable snapshot')
   # If owner/deprecation state changed after the contract-wide probe, stop this case.
   if events('OwnershipTransferred',h0[1],b1[1],folder/'new_ownership') or events('Deprecate',h0[1],b1[1],folder/'new_deprecation'):raise ValueError('contract governance changed during probe')
   new_burns=events('DestroyedBlackFunds',CUTOFF,b1[1],folder/'new_burns')
   if any(address(e['result']['0'])==w for e in new_burns):raise ValueError('wallet has destruction after dataset cutoff')
   params={'only_confirmed':'true','contract_address':TOKEN,'limit':200,'min_timestamp':START,'max_timestamp':b1[1],'order_by':'block_timestamp,asc'}
   transfers=[];seen=set();net=0;pre=0;ft=stamp(freeze['timestamp_utc'])
   for r in pages('/v1/accounts/41'+w+'/transactions/trc20',params,folder/'transfer_pages'):
    if r.get('type')=='Approval':continue
    if r.get('type')!='Transfer' or address(r['token_info']['address'])!=HEX:raise ValueError('unexpected transfer schema')
    fr,to=address(r['from']),address(r['to']);t=int(r['block_timestamp']);v=int(r['value'])
    if not START<=t<=b1[1] or w not in (fr,to) or v<0:raise ValueError('filter mismatch')
    if b0[1]<=t<=b1[1] or t==ft:raise ValueError('ambiguous snapshot or freeze-block ordering')
    key=(r['transaction_id'],fr,to,v,t)
    if key in seen:raise ValueError('ambiguous duplicate transfer')
    seen.add(key);transfers.append(r)
    delta=v*(int(to==w)-int(fr==w));net+=delta
    if t<ft:pre+=delta
   if not transfers:raise ValueError('no positive transfer control')
   positive_receipt(transfers[len(transfers)//2],w,folder)
   if net!=balance or pre<0:raise ValueError(f'ledger mismatch: reconstructed={net}, snapshot={balance}')
   row.update(status='ledger_reconciled_conditional',transfers=len(transfers),snapshot_raw=balance,ledger_total_raw=net,estimated_pre_freeze_raw=pre,snapshot_blocks=[b0,b1])
  except Exception as e:row.update(status='failed',error=str(e)[:300])
  results.append(row);dump(out/'results.json',results);print('LEDGER_CASE',json.dumps(row),flush=True)
 print('LEDGER_SUMMARY',json.dumps({'cases':len(results),'reconciled':sum(r['status']=='ledger_reconciled_conditional' for r in results)}),flush=True)
if __name__=='__main__':main()
