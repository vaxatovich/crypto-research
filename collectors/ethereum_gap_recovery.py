import csv,json,subprocess,sys
from pathlib import Path
from datetime import date,timedelta
token,year=sys.argv[1],int(sys.argv[2])
root=Path('prior')
out=Path('output');out.mkdir(exist_ok=True)
d=date(year,1,1);end=min(date(year+1,1,1),date(2026,11,1))
rows={};report={};fields=None
while d<end:
 n=min(end,(d.replace(day=28)+timedelta(days=4)).replace(day=1))
 key=f'{d}_{n}'; segment='ethereum_'+token
 def read_month(base):
  global fields
  p=base/key/'indexed'
  m=json.loads((p/'manifest.json').read_text())[segment]
  if m['status']!='indexed_logs_collected_not_independently_verified': raise ValueError('failed manifest')
  with (p/'events.csv').open() as f:
   reader=csv.DictReader(f);fields=reader.fieldnames; batch=list(reader)
  if len(batch)!=m['total']: raise ValueError('count mismatch')
  ids=set()
  for row in batch:
   k=(row['transaction_hash'].lower(),int(row['log_index']))
   if k in ids or k in rows or row['token']!=token or row['chain']!='ethereum' or not str(d)<=row['timestamp_utc'][:10]<str(n): raise ValueError('invalid identity or interval')
   ids.add(k)
  return batch
 try:
  try:
   batch=read_month(root);source='prior'
  except (OSError,ValueError,KeyError):
   source='retry'
   subprocess.run([sys.executable,'collectors/indexed_freezes.py','--start',str(d),'--end',str(n),'--chain','ethereum','--token',token],timeout=360,check=True)
   batch=read_month(out)
  for row in batch: rows[(row['transaction_hash'].lower(),int(row['log_index']))]=row
  report[key]={'status':'collected_unverified','source':source,'count':len(batch)}
 except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
  report[key]={'status':'missing','error':str(e)[:300]}
 (out/'recovery_manifest.json').write_text(json.dumps(report,indent=2))
 if fields:
  with (out/'merged_events.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows.values())
 d=n
sys.exit(any(x['status']=='missing' for x in report.values()))
