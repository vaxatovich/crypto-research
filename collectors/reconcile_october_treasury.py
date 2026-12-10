"""Reconcile October treasury balances, without equating native supply to chain circulation."""
import csv,json,sys,time
from pathlib import Path
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from collections import Counter
from stablecoin_freezes import http,dump
OUT=Path('output');OUT.mkdir(exist_ok=True)
RPC={'tenderly':'https://mainnet.gateway.tenderly.co','drpc':'https://eth.drpc.org'}
CONTRACT={'USDT':'0xdac17f958d2ee523a2206206994597c13d831ec7','USDC':'0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'}
# Published DefiLlama adapter config, not a claim of exhaustive issuer ownership.
TREASURY={'USDT':'0x5754284f345afc66a98fbb0a0afe71e0f007b949','USDC':'0x55fe002aeff02f77364de339a1292923a15844b8'}
def rpc(p,m,args):
 for i in range(3):
  try:
   r=http(RPC[p],{'jsonrpc':'2.0','id':1,'method':m,'params':args})
   if r.get('error') or r.get('result') is None:raise ValueError(str(r.get('error','null'))[:160])
   time.sleep(.35);return r['result']
  except Exception:
   if i==2:raise
   time.sleep(3*(i+1))
def main():
 supplies={}
 for f in Path('input/llama').rglob('ethereum_*.json'):
  token=f.stem.split('_')[-1]
  if token in CONTRACT:
   j=json.loads(f.read_text())
   supplies[token]={datetime.fromtimestamp(int(r['date']),timezone.utc).date().isoformat():r for r in j['data']}
 assert set(supplies)==set(CONTRACT)
 anchors={}
 for f in Path('input/anchor').rglob('2026-10-*.json'):
  j=json.loads(f.read_text());d=j['date']
  assert d not in anchors
  anchors[d]=j['observations']
 assert set(anchors)=={date(2026,10,i).isoformat() for i in range(1,32)}
 for p in RPC:assert int(rpc(p,'eth_chainId',[]),16)==1
 results=[]
 for d,obs in sorted(anchors.items()):
  for token in CONTRACT:
   rr=[r for r in obs if r['token']==token]
   assert len(rr)==2 and all(r['status']=='candidate' for r in rr)
   a=rr[0]
   for k in ('block','block_hash','timestamp','next_timestamp','total_supply_atomic'):
    assert rr[1][k]==a[k]
   b=a['block'];total=int(a['total_supply_atomic'])
   cutoff=int(datetime.combine(date.fromisoformat(d)+timedelta(days=1),datetime.min.time(),timezone.utc).timestamp())
   assert a['timestamp']<cutoff<=a['next_timestamp']
   item={'date':d,'token':token,'block':b,'block_hash':a['block_hash'],'total_supply_raw':str(total),'treasury':TREASURY[token],'providers':{}}
   for p in RPC:
    try:
     header=rpc(p,'eth_getBlockByNumber',[hex(b),False])
     assert header['hash'].lower()==a['block_hash'].lower() and int(header['number'],16)==b and int(header['timestamp'],16)==a['timestamp']
     raw=rpc(p,'eth_call',[{'to':CONTRACT[token],'data':'0x70a08231'+'0'*24+TREASURY[token][2:]},hex(b)])
     assert isinstance(raw,str) and len(raw)==66 and raw.startswith('0x')
     val=int(raw,16);assert 0<=val<=total
     item['providers'][p]={'block_hash':header['hash'],'balance_raw':str(val),'raw':raw}
    except Exception as e:item['providers'][p]={'error':repr(e)[:200]}
   pp=item['providers'];match=all('balance_raw'in pp[p] for p in RPC) and pp['tenderly']['balance_raw']==pp['drpc']['balance_raw']
   item['status']='two_provider_treasury_match' if match else 'unresolved'
   if match:
    treasury=int(pp['tenderly']['balance_raw']);proxy=Decimal(total-treasury)/10**6
    item.update(treasury_raw=str(treasury),native_less_configured_treasury=str(proxy))
    # Compare both label conventions explicitly; do not choose better-fitting date after inspection.
    for label,day in [('same_date',d),('next_utc_date',(date.fromisoformat(d)+timedelta(days=1)).isoformat())]:
     ref=supplies[token][day];circ=Decimal(str(ref['totalCirculating']['peggedUSD']))
     unrel=ref.get('totalUnreleased',{}).get('peggedUSD')
     item[label]={'reference_date':day,'circulating':str(circ),'reported_unreleased':unrel,'residual_native_less_treasury_minus_circulation':str(proxy-circ),'treasury_minus_reported_unreleased':str(Decimal(treasury)/10**6-Decimal(str(unrel))) if unrel is not None else None}
   results.append(item);dump(OUT/'results.json',results)
   print('TREASURY_CHECK',d,token,item['status'],flush=True)
 counts=dict(Counter(r['status'] for r in results))
 summary={'pairs':len(results),'counts':counts,'definition':'native totalSupply minus one configured unreleased address; not complete circulating supply reconstruction'}
 for token in CONTRACT:
  rows=[r for r in results if r['token']==token and r['status']=='two_provider_treasury_match']
  if rows:
   n=Decimal(len(rows))
   summary[token]={'n':len(rows),'mean_total_supply':str(sum(Decimal(r['total_supply_raw'])/10**6 for r in rows)/n),'mean_treasury':str(sum(Decimal(r['treasury_raw'])/10**6 for r in rows)/n),'mean_native_less_treasury':str(sum(Decimal(r['native_less_configured_treasury']) for r in rows)/n)}
   for label in ('same_date','next_utc_date'):
    summary[token][label]={'mean_circulating':str(sum(Decimal(r[label]['circulating']) for r in rows)/n),'mean_residual':str(sum(Decimal(r[label]['residual_native_less_treasury_minus_circulation']) for r in rows)/n)}
 dump(OUT/'summary.json',summary);print('TREASURY_SUMMARY',json.dumps(summary),flush=True)
 return int(counts.get('unresolved',0)>0)
if __name__=='__main__':sys.exit(main())
