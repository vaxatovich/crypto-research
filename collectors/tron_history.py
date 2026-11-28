"""Historical TRON log collection and deterministic receipt checks."""
import csv, json, os, random, time
from datetime import date, timedelta
from pathlib import Path
from indexed_freezes import tron_events,FIELDS
from stablecoin_freezes import stamp,topic,decode,dump,http,iso
ADDR='0xa614f803b6fd780986a42c78ec9c7f77e6ded13c'
def norm(v):return v.lower().removeprefix('0x')
def write(path,rows,fields=FIELDS):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def check(rows,out):
    rng=random.Random(7251)
    sample=rng.sample(rows,min(30,len(rows)))
    burns=sorted((x for x in rows if x['destroyed_units_raw'] is not None),key=lambda r:r['destroyed_units_raw'],reverse=True)[:10]
    sample=list({(r['transaction_hash'],r['log_index']):r for r in sample+burns}.values())
    headers={'TRON-PRO--API-KEY':os.environ['TRONGRID_API_KEY']} if os.getenv('TRONGRID_API_KEY') else {}
    checks=[]
    for row in sample:
        tx=row['transaction_hash'];i=row['log_index'];result={'transaction_hash':tx,'index':i,'status':'failed','detail':''}
        try:
            r=http('https://api.trongrid.io/walletsolidity/gettransactioninfobyid',{'value':tx},headers)
            dump(out/'receipts'/f'{tx}.json',r)
            if norm(r.get('id',''))!=norm(tx) or r.get('blockNumber')!=row['block_number']: raise ValueError('receipt identity mismatch')
            if abs(int(r['blockTimeStamp'])/1000-__import__('datetime').datetime.fromisoformat(row['timestamp_utc']).timestamp())>.001: raise ValueError('timestamp mismatch')
            matches=[]
            for j,l in enumerate(r.get('log',[])):
                if (norm(l['address'])[2:] if len(norm(l['address']))==42 and norm(l['address']).startswith('41') else norm(l['address']))!=norm(ADDR) or not l['topics'] or norm(l['topics'][0])!=norm(topic(row['event'])): continue
                wallet,amount=decode({'topics':['0x'+norm(t) for t in l['topics']],'data':'0x'+norm(l['data'])},row['event'])
                if wallet==row['wallet_hex'] and amount==row['destroyed_units_raw']: matches.append(j)
            if len(matches)!=1: raise ValueError('receipt event not uniquely matched')
            result['status']='matched';result['detail']=f'receipt_index={matches[0]}; indexer_index={i}'
        except Exception as e: result['detail']=str(e)[:200]
        checks.append(result);time.sleep(.35)
    write(out/'receipt_checks.csv',checks,['transaction_hash','index','status','detail'])
    return {'sample_size':len(checks),'matched':sum(r['status']=='matched' for r in checks),'failed':sum(r['status']!='matched' for r in checks)}
def main():
    out=Path('output/tron_history');out.mkdir(parents=True,exist_ok=True)
    # October first. A receipt match confirms sampled events, not exhaustive coverage.
    pilot=tron_events(ADDR,stamp('2026-10-01'),stamp('2026-11-01'),out/'pilot_raw')
    write(out/'pilot_events.csv',pilot)
    verification=check(pilot,out);print('RECEIPT_CHECK',json.dumps(verification),flush=True)
    report={'pilot_receipts':verification,'months':{}}
    dump(out/'manifest.json',report)
    if verification['failed'] or not verification['sample_size']: return 1
    d=date(2019,1,1);end=date(2026,11,1);failed=False
    while d<end:
        nxt=(d.replace(day=28)+timedelta(days=4)).replace(day=1)
        key=d.isoformat()[:7]
        try:
            rows=pilot if key=='2026-10' else tron_events(ADDR,stamp(d.isoformat()),stamp(nxt.isoformat()),out/'raw'/key)
            ids={}
            for r in rows:
                k=(r['transaction_hash'],r['log_index'])
                if k in ids and r!=ids[k]:raise ValueError('conflicting duplicate')
                ids[k]=r
            write(out/'monthly'/f'{key}.csv',list(ids.values()))
            report['months'][key]={'status':'indexer_collected','events':len(ids)}
        except Exception as e:
            report['months'][key]={'status':'failed','error':str(e)[:200]};failed=True
        print(key,json.dumps(report['months'][key]),flush=True)
        dump(out/'manifest.json',report);d=nxt
    return int(failed)
if __name__=='__main__':raise SystemExit(main())
