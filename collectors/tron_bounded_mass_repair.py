"""Targeted TRON reverse-ledger pilot for pagination failures.
Conditional estimates only: archive index completeness and historical governance remain separate checks.
No money-trail tracing, no third-party recipient attribution."""
import csv,json,random,time,sys
from pathlib import Path
from collections import Counter,defaultdict
from reconstruct_tron_balances import call,address,norm,dump,verify,TOKEN,HEX,stamp
from mass_tron_balances import head,constant,events,START,CUTOFF
OUT=Path('output');OUT.mkdir(exist_ok=True)
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def transfer_history(w,lo,hi,folder,budget=80):
 """Use bounded timestamp subdivisions instead of dropping a capped page.
    Split only after missing cursor/full page or local page cap.
    Non-pagination errors fail the case; no recursive retries of provider outages."""
 requests=0
 def part(a,b,tag):
  nonlocal requests
  if a>b:return []
  params={'only_confirmed':'true','contract_address':TOKEN,'limit':200,'min_timestamp':a,'max_timestamp':b,'order_by':'block_timestamp,asc'}
  pages=[];seen=set();split=False
  for i in range(8):
   if requests>=budget:raise ValueError('bounded case request budget')
   requests+=1
   j=call('/v1/accounts/41'+w+'/transactions/trc20',params)
   dump(folder/(tag+f'-{i:02}.json'),{'query':params,'response':j})
   if j.get('success') is not True or not isinstance(j.get('data'),list):raise ValueError('bad transfer page')
   pages.extend(j['data']);cur=j.get('meta',{}).get('fingerprint')
   if not cur:
    if len(j['data'])<200:return pages
    split=True;break
   if cur in seen:raise ValueError('repeated cursor')
   seen.add(cur);params={**params,'fingerprint':cur}
  if a==b:raise ValueError('capped single timestamp')
  mid=(a+b)//2
  return part(a,mid,tag+'L')+part(mid+1,b,tag+'R')
 rows=part(lo,hi,'p')
 return rows,requests
def main():
 ff=list(Path('input/consolidated').rglob('balances_consolidated.csv'));assert len(ff)==1
 balances=read(ff[0]);assert len(balances)==9178
 hist=defaultdict(list);source={}
 for f in sorted(Path('input/history').rglob('monthly/*.csv')):
  for r in read(f):
   k=(norm(r['transaction_hash']),int(r['log_index']))
   if k in source:
    assert r==source[k];continue
   source[k]=r;hist[address(r['wallet_hex'])].append(r)
 assert sum(r['event']=='AddedBlackList(address)' and '2020-01-01'<=r['timestamp_utc'][:10]<'2026-11-01' for r in source.values())==9178
 # Only unresolved pagination cases not attempted in the prior pilot.
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--shard',type=int,required=True);parser.add_argument('--shards',type=int,required=True);args=parser.parse_args()
 pilotfiles=list(Path('input/pilot').rglob('results.json'));assert len(pilotfiles)==1
 pilot=json.loads(pilotfiles[0].read_text());assert len(pilot)==26
 attempted={(norm(r['tx']),int(r['index'])) for r in pilot}
 missing=sorted([r for r in balances if r['error'] in ('page cap','full page without cursor') and (norm(r['tx']),int(r['index'])) not in attempted],key=lambda r:(r['tx'],int(r['index'])))
 assert len(missing)==139,len(missing)
 sample={(norm(r['tx']),int(r['index'])):r for i,r in enumerate(missing) if i%args.shards==args.shard}
 rng=random.Random(7251+args.shard)
 controls=sorted((r for r in balances if r['status']=='candidate_ledger_reconciled' and r['year']=='2026' and int(r['shard'])%args.shards==args.shard),key=lambda r:(r['tx'],r['index']))
 for r in rng.sample(controls,2):sample[(norm(r['tx']),int(r['index']))]=r
 dump(OUT/'sample.json',list(sample.values()))
 contract=call('/wallet/getcontract',body={'value':'41'+HEX,'visible':False});dump(OUT/'contract.json',contract)
 origin=address(contract['origin_address']);h0=head()
 owner_events=events('OwnershipTransferred',START,h0[1],OUT/'ownership')
 owners={origin,'0'*40,HEX,f'{constant(origin,"owner()"):040x}'}
 for e in owner_events:owners.update(address(e['result'][str(i)]) for i in (0,1))
 if events('Deprecate',START,h0[1],OUT/'deprecate') or constant(origin,'deprecated()')!=0:raise ValueError('deprecated token')
 late=events('DestroyedBlackFunds',CUTOFF,h0[1],OUT/'post_cutoff_burns')
 post=defaultdict(list)
 for e in late:post[address(e['result']['0'])].append((int(e['block_timestamp']),int(e['result']['1'])))
 result=[]
 for k,r in sample.items():
  w=address(r['wallet']);start=stamp(r['freeze_utc']);folder=OUT/'cases'/f'{k[0]}-{k[1]}'
  item={'wallet':r['wallet'],'tx':r['tx'],'index':r['index'],'original_status':r['status'],'original_error':r['error'],'original_balance_raw':r['balance_raw'],'status':'unavailable'}
  try:
   if w in owners:raise ValueError('issuer/special address')
   a=source[k];assert a['event']=='AddedBlackList(address)' and address(a['wallet_hex'])==w and stamp(a['timestamp_utc'])==start
   verify(a,folder)
   if any(x['event']=='DestroyedBlackFunds(address,uint256)' and stamp(x['timestamp_utc'])==start for x in hist[w]):raise ValueError('burn at freeze boundary')
   burns=sorted((x for x in hist[w] if x['event']=='DestroyedBlackFunds(address,uint256)' and stamp(x['timestamp_utc'])>start),key=lambda x:stamp(x['timestamp_utc']))
   if burns:
    anchor=burns[0];end=stamp(anchor['timestamp_utc']);assert end>start
    assert sum(stamp(x['timestamp_utc'])==end for x in burns)==1
    verify(anchor,folder);anchor_raw=int(anchor['destroyed_units_raw']);item.update(anchor_type='pre_destroy',anchor_tx=anchor['transaction_hash'],anchor_raw=str(anchor_raw))
    same_snapshot=None
   else:
    def saved_head(name):
     response=call('/walletsolidity/getnowblock',body={});dump(folder/name,response)
     return int(response['block_header']['raw_data']['number']),int(response['block_header']['raw_data']['timestamp'])
    b0=saved_head('snapshot_before.json')
    query={'owner_address':'41'+origin,'contract_address':'41'+HEX,'function_selector':'balanceOf(address)','parameter':'0'*24+w,'visible':False}
    response=call('/walletsolidity/triggerconstantcontract',body=query);dump(folder/'snapshot_balance.json',{'query':query,'response':response})
    v=response.get('constant_result',[]);assert response.get('result',{}).get('result') is True and len(v)==1 and len(v[0])==64
    anchor_raw=int(v[0],16);b1=saved_head('snapshot_after.json')
    if not h0[1]<=b0[1]<=b1[1] or b1[1]-b0[1]>60000 or b0[0]>b1[0]:raise ValueError('unstable snapshot')
    end=b1[1];same_snapshot=(b0[1],b1[1]);item.update(anchor_type='current_state',anchor_raw=str(anchor_raw),snapshot_start=b0,snapshot_end=b1)
   raw,n=transfer_history(w,start,end,folder/'transfer_pages');seen=set();changes=defaultdict(int);count=0
   for x in raw:
    if x.get('type')=='Approval':continue
    if x.get('type')!='Transfer' or address(x['token_info']['address'])!=HEX:raise ValueError('bad transfer schema')
    fr,to=address(x['from']),address(x['to']);t=int(x['block_timestamp']);v=int(x['value'])
    if not start<=t<=end or w not in (fr,to) or v<0:raise ValueError('filter mismatch')
    if t==start or (item['anchor_type']=='pre_destroy' and t==end) or (same_snapshot and same_snapshot[0]<=t<=same_snapshot[1]):raise ValueError('ambiguous boundary ordering')
    tid=(x['transaction_id'],fr,to,v,t)
    if tid in seen:raise ValueError('ambiguous duplicate transfer')
    seen.add(tid);count+=1;changes[t]+=v*(int(to==w)-int(fr==w))
   # Reverse through intervening post-cutoff burns, checking exact zero after destruction.
   intervening=[]
   if same_snapshot:
    if any(t>=same_snapshot[0] for t,v in post[w]):raise ValueError('snapshot burn boundary')
    intervening=[(t,v) for t,v in post[w] if start<t<same_snapshot[0]]
   if any(t in changes for t,v in intervening) or len({t for t,v in intervening})!=len(intervening):raise ValueError('ambiguous burn')
   bm=dict(intervening);running=anchor_raw
   for t in sorted(set(changes)|set(bm),reverse=True):
    if t in bm:
     if running!=0:raise ValueError('reverse burn anchor mismatch')
     running+=bm[t]
    running-=changes.get(t,0)
    if running<0:raise ValueError('negative reverse ledger')
   if not count and anchor_raw==0 and not intervening:raise ValueError('empty zero snapshot is not historical evidence')
   item.update(status='conditional_reverse_candidate',balance_raw=str(running),transfer_count=count,requests=n,control_match=(running==int(r['balance_raw'])) if r['status']=='candidate_ledger_reconciled' else None)
  except Exception as e:item.update(status='unavailable',error=str(e)[:220])
  result.append(item);dump(OUT/'results.json',result);print('REPAIR_CASE',json.dumps(item),flush=True)
 # Verify no governance changes or additional burns during snapshot collection.
 h1=head()
 governance=events('OwnershipTransferred',h0[1]+1,h1[1],OUT/'late_ownership')+events('Deprecate',h0[1]+1,h1[1],OUT/'late_deprecation')
 new=events('DestroyedBlackFunds',h0[1]+1,h1[1],OUT/'late_burns')
 for item in result:
  if item['status']!='conditional_reverse_candidate':continue
  if governance or (item['anchor_type']=='current_state' and any(address(e['result']['0'])==address(item['wallet']) and int(e['block_timestamp'])<=item['snapshot_end'][1] for e in new)):
   item.update(status='unavailable',error='late governance or burn invalidates anchor')
 dump(OUT/'results.json',result)
 summary={'shard':args.shard,'sample':len(result),'counts':dict(Counter(r['status'] for r in result)),'recovered_pagination_candidates':sum(r['status']=='conditional_reverse_candidate' and r['original_status']=='unavailable' for r in result),'positive_control_matches':sum(r['status']=='conditional_reverse_candidate' and r['control_match'] is True for r in result),'positive_control_mismatch':sum(r['status']=='conditional_reverse_candidate' and r['control_match'] is False for r in result),'independent_exact_state_verified':False}
 dump(OUT/'summary.json',summary);print('BOUNDED_REPAIR_SUMMARY',json.dumps(summary),flush=True)
if __name__=='__main__':main()
