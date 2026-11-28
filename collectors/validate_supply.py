"""Validate daily circulating supply from the raw GitHub Actions artifact."""
import argparse,csv,json,math,statistics,zipfile
from datetime import date,datetime,timedelta,timezone
from pathlib import Path

def validate(archive,start,end,out):
    expected={start+timedelta(days=i) for i in range((end-start).days+1)}
    rows=[]; summary={}
    with zipfile.ZipFile(archive) as z:
        for n in z.namelist():
            if '/supply/' not in n or not n.endswith('.json'): continue
            j=json.loads(z.read(n));key=Path(n).stem;chain,token=key.split('_')
            if key in summary: raise ValueError(f'Duplicate series: {key}')
            series={}
            for x in j['data']:
                t=datetime.fromtimestamp(int(x['date']),timezone.utc);d=t.date()
                if d not in expected: continue
                v=x.get('totalCirculating',{}).get('peggedUSD')
                usd=x.get('totalCirculatingUSD',{}).get('peggedUSD')
                if d in series or t.time()!=datetime.min.time() or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0: raise ValueError(f'Invalid or duplicate observation: {key} {d}')
                series[d]=(v,usd)
            if set(series)!=expected: raise ValueError(f'Incomplete dates: {key}, {len(expected-set(series))} missing')
            summary[key]={'days':len(series),'october_2026_mean':statistics.mean(v[0] for d,v in series.items() if date(2026,10,1)<=d<=date(2026,10,31)) if date(2026,10,1) in series and date(2026,10,31) in series else None}
            for d,(v,usd) in sorted(series.items()): rows.append([d.isoformat(),chain,token,v,usd,j['source'],j['retrieved_at']])
    if set(summary)!={'ethereum_USDT','ethereum_USDC','tron_USDT'}: raise ValueError('Missing or unexpected series')
    with open(out,'w',newline='') as f:
        w=csv.writer(f);w.writerow(['date_utc','chain','token','circulating_token_units','circulating_usd','source','retrieved_at']);w.writerows(rows)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--start',default='2020-01-01');p.add_argument('--end',default='2026-10-31');p.add_argument('--out',default='daily_supply.csv');a=p.parse_args();validate(a.archive,date.fromisoformat(a.start),date.fromisoformat(a.end),a.out)
