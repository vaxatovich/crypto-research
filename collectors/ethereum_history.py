"""Run month-sized checkpointed history jobs; successful retrieval is not coverage proof."""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from datetime import date,timedelta
def main():
 p=argparse.ArgumentParser();p.add_argument('--year',type=int,required=True);p.add_argument('--token',choices=['USDT','USDC'],required=True);a=p.parse_args()
 d=date(a.year,1,1);end=min(date(a.year+1,1,1),date(2026,11,1))
 out=Path('output');out.mkdir(exist_ok=True);manifest=out/'year_manifest.json'
 summary={'year':a.year,'token':a.token,'provider':os.getenv('ETH_INDEX_PROVIDER','routescan'),'coverage_verified':False,'months':{}}
 failed=False;deadline=time.monotonic()+42*60
 while d<end:
  n=min(end,(d.replace(day=28)+timedelta(days=4)).replace(day=1));key=d.isoformat()[:7]
  remaining=deadline-time.monotonic()
  if remaining<30:
   summary['months'][key]={'status':'not_attempted_deadline'};failed=True
  else:
   try:
    proc=subprocess.run([sys.executable,'collectors/indexed_freezes.py','--start',d.isoformat(),'--end',n.isoformat(),'--chain','ethereum','--token',a.token],timeout=min(360,remaining),check=False)
    path=out/f'{d.isoformat()}_{n.isoformat()}'/'indexed'/'manifest.json'
    report=json.loads(path.read_text()) if path.exists() else {}
    summary['months'][key]={'status':'collected_unverified' if proc.returncode==0 else 'failed','returncode':proc.returncode,'manifest':report}
    failed|=proc.returncode!=0
   except subprocess.TimeoutExpired:
    summary['months'][key]={'status':'timed_out_partial_raw_retained'};failed=True
  manifest.write_text(json.dumps(summary,indent=2));print('MONTH_RESULT',key,json.dumps(summary['months'][key]),flush=True);d=n
 return int(failed)
if __name__=='__main__':raise SystemExit(main())
