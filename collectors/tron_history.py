"""Historical TRON log collection and deterministic receipt checks."""
import csv, json, os, random, time
from urllib.error import HTTPError, URLError
from datetime import date, datetime, timedelta
from pathlib import Path
from indexed_freezes import tron_events,FIELDS
from stablecoin_freezes import stamp,topic,decode,dump,http,iso
ADDR='0xa614f803b6fd780986a42c78ec9c7f77e6ded13c'
def norm(v):return v.lower().removeprefix('0x')
def write(path,rows,fields=FIELDS):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def receipt(tx,headers):
    for attempt in range(4):
        try:
            r=http('https://api.trongrid.io/walletsolidity/gettransactioninfobyid',{'value':tx},headers)
            if not r: raise ValueError('empty receipt')
            return r
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            if isinstance(exc,HTTPError) and exc.code not in (429,500,502,503,504): raise
            if attempt==3: raise
            retry=exc.headers.get('Retry-After','') if isinstance(exc,HTTPError) else ''
            time.sleep(min(90,max(15,int(retry) if retry.isdigit() else 5*(2**attempt))))
def check(rows,out):
    rng=random.Random(7251)
    sample=rng.sample(rows,min(30,len(rows)))
    burns=sorted((x for x in rows if x['destroyed_units_raw'] is not None),key=lambda r:r['destroyed_units_raw'],reverse=True)[:10]
    sample=list({(r['transaction_hash'],r['log_index']):r for r in sample+burns}.values())
    headers={'TRON-PRO-API-KEY':os.environ['TRONGRID_API_KEY']} if os.getenv('TRONGRID_API_KEY') else {}
    checks=[]
    for row in sample:
        tx=row['transaction_hash'];i=row['log_index'];result={'transaction_hash':tx,'index':i,'status':'failed','detail':''}
        try:
            r=receipt(tx,headers)
            dump(out/'receipts'/f'{tx}.json',r)
            if norm(r.get('id',''))!=norm(tx) or r.get('blockNumber')!=row['block_number']: raise ValueError('receipt identity mismatch')
            if abs(int(r['blockTimeStamp'])/1000-datetime.fromisoformat(row['timestamp_utc']).timestamp())>.001: raise ValueError('timestamp mismatch')
            matches=[]
            for j,l in enumerate(r.get('log',[])):
                if (norm(l['address'])[2:] if len(norm(l['address']))==42 and norm(l['address']).startswith('41') else norm(l['address']))!=norm(ADDR) or not l['topics'] or norm(l['topics'][0])!=norm(topic(row['event'])): continue
                wallet,amount=decode({'topics':['0x'+norm(t) for t in l['topics']],'data':'0x'+norm(l['data'])},row['event'])
                if wallet==row['wallet_hex'] and amount==row['destroyed_units_raw']: matches.append(j)
            if len(matches)!=1: raise ValueError('receipt event not uniquely matched')
            result['status']='matched';result['detail']=f'receipt_index={matches[0]}; indexer_index={i}'
        except Exception as e: result['detail']=str(e)[:200]
        checks.append(result);print('RECEIPT_DETAIL',json.dumps(result),flush=True);time.sleep(1.2)
        write(out/'receipt_checks.csv',checks,['transaction_hash','index','status','detail'])
    write(out/'receipt_checks.csv',checks,['transaction_hash','index','status','detail'])
    return {'sample_size':len(checks),'matched':sum(r['status']=='matched' for r in checks),'failed':sum(r['status']!='matched' for r in checks)}
def main():
    out=Path('output/tron_history');out.mkdir(parents=True,exist_ok=True)
    # October first. A receipt match confirms sampled events, not exhaustive coverage.
    pilot=tron_events(ADDR,stamp('2026-10-01'),stamp('2026-11-01'),out/'pilot_raw')
    write(out/'pilot_events.csv',pilot)
    report={'pilot_receipts':{'status':'not_checked'},'months':{},'validation':'pending; raw collection is not verified'}
    dump(out/'manifest.json',report)
    deadline=time.monotonic()+25*60
    d=date(2019,1,1);end=date(2026,11,1);failed=False
    while d<end:
        if time.monotonic()>deadline:
            report['stopped_at']=d.isoformat();failed=True;break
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
            report['months'][key]={'status':'indexer_collected','events':len(ids),'counts':{e:sum(r['event']==e for r in ids.values()) for e in ('AddedBlackList(address)','RemovedBlackList(address)','DestroyedBlackFunds(address,uint256)')},'destroyed_units_raw':sum(r['destroyed_units_raw'] or 0 for r in ids.values())}
        except Exception as e:
            report['months'][key]={'status':'failed','error':str(e)[:200]};failed=True
        print(key,json.dumps(report['months'][key]),flush=True)
        dump(out/'manifest.json',report);d=nxt
    verification=check(pilot,out);print('RECEIPT_CHECK',json.dumps(verification),flush=True)
    report['pilot_receipts']=verification;dump(out/'manifest.json',report)
    return int(failed or verification['failed']>0 or not verification['sample_size'])
if __name__=='__main__':raise SystemExit(main())
