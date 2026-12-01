"""Consolidate candidate balances; no claim of independent historical-state validation."""
import csv,json,hashlib
from pathlib import Path
from collections import Counter,defaultdict
OUT=Path('output');OUT.mkdir(exist_ok=True)
def read(p):
 with p.open(newline='') as f:return list(csv.DictReader(f))
def tx(v):return v.lower().removeprefix('0x')
def wallet(v):return v.lower().removeprefix('0x')
def key(r,kind):
 return (tx(r['tx'] if kind=='balance' else r['transaction_hash']),int(r['index'] if kind=='balance' else r['log_index']))
def save(name,rows):
 if not rows:return
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
history={}
origins={}
duplicates=[]
for p in Path('input/history').rglob('*.csv'):
 for r in read(p):
  if r.get('event')!='AddedBlackList(address)' or not '2020-01-01'<=r['timestamp_utc'][:10]<'2026-11-01':continue
  k=key(r,'event')
  if k in history:
   duplicates.append({'key':list(k),'first_file':origins[k],'second_file':str(p),'identical':history[k]==r,'first':history[k],'second':r})
   continue
  history[k]=r
  origins[k]=str(p)
(OUT/'history_duplicate_audit.json').write_text(json.dumps(duplicates,indent=2))
if any(not d['identical'] for d in duplicates):raise ValueError('conflicting history duplicates; see audit artifact')
print('Identical history duplicate rows:',len(duplicates),flush=True)
assert len(history)==9178,len(history)
balance={}
shards=[]
for n in range(32):
 folder=Path('input/balances')/f'historical-tron-balances-{n}'
 p=folder/'balances.csv';summary=json.loads((folder/'summary.json').read_text());rows=read(p)
 assert len(rows)==summary['freeze_events']
 assert dict(Counter(r['status'] for r in rows))==summary['counts']
 for r in rows:
  k=key(r,'balance')
  if k not in history or k in balance:raise ValueError('unknown or duplicate freeze '+str(k))
  h=history[k];w=wallet(r['wallet'])
  assert w==wallet(h['wallet_hex']) and r['freeze_utc']==h['timestamp_utc']
  assert int(hashlib.sha256(w.encode()).hexdigest(),16)%32==n
  if r['status']=='candidate_ledger_reconciled':
   assert int(r['balance_raw'])>=0 and int(r['ledger_raw'])==int(r['snapshot_raw']) and int(r['transfer_count'])>0
  if r['status']=='empty_history_unverified':
   assert int(r['balance_raw'])==0 and int(r['snapshot_raw'])==0 and int(r['transfer_count'])==0
  balance[k]={**r,'shard':n,'block_number':h['block_number'],'year':h['timestamp_utc'][:4]}
 shards.append({'shard':n,'rows':len(rows),'candidate':summary['counts'].get('candidate_ledger_reconciled',0)})
assert balance.keys()==history.keys()
rows=sorted(balance.values(),key=lambda r:(r['freeze_utc'],int(r['block_number']),r['tx'],int(r['index'])))
save('balances_consolidated.csv',rows)
save('requires_validation.csv',[r for r in rows if r['status']!='candidate_ledger_reconciled'])
save('shards.csv',shards)
annual=[]
for y in sorted({r['year'] for r in rows}):
 rr=[r for r in rows if r['year']==y]
 cc=[r for r in rr if r['status']=='candidate_ledger_reconciled']
 annual.append({'year':y,'freeze_events':len(rr),'candidate_count':len(cc),'empty_history':sum(r['status']=='empty_history_unverified' for r in rr),'unavailable':sum(r['status']=='unavailable' for r in rr),'ambiguous_boundary':sum(r['status']=='ambiguous_freeze_boundary' for r in rr),'candidate_balance_sum_raw':str(sum(int(r['balance_raw']) for r in cc)),'candidate_coverage':len(cc)/len(rr)})
save('annual_coverage.csv',annual)
errors=Counter(r['error'] for r in rows if r['status']=='unavailable')
summary={'events':len(rows),'status_counts':dict(Counter(r['status'] for r in rows)),'unavailable_errors':dict(errors),'annual':annual,'exact_state_verified':False}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2))
print('CONSOLIDATION_SUMMARY',json.dumps(summary),flush=True)
