"""Indexed log collection, separate from RPC archive balances."""
import argparse, csv, json, os, time, hashlib, socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from stablecoin_freezes import CONTRACTS, SIGS, stamp, iso, topic, decode, dump, http, RPC, gather

PROVIDER=os.getenv('ETH_INDEX_PROVIDER','routescan')
SCOUT={'routescan':'https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api','etherscan':'https://api.etherscan.io/v2/api'}[PROVIDER]
TRON='https://api.trongrid.io/v1/contracts/TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t/events'
FIELDS=['chain','token','contract','timestamp_utc','block_number','transaction_hash','log_index','index_scope','event','wallet_hex','destroyed_units_raw','source']
def integer(x):
    return int(x,16) if isinstance(x,str) and x.startswith('0x') else int(x)
def get(base,params,headers=None):
    for attempt in range(5):
        try:
            data=http(base+'?'+urlencode(params),headers=headers)
            time.sleep(1.1)
            return data
        except HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==4: raise
            retry=exc.headers.get('Retry-After','')
            time.sleep(min(90,max(20 if exc.code==429 else 2, int(retry) if retry.isdigit() else 5*(2**attempt))))
        except (TimeoutError, URLError) as exc:
            if attempt==4: raise
            time.sleep(5*(2**attempt))
def scout(params):
    auth={}
    if PROVIDER=='etherscan':
        if not os.getenv('ETHERSCAN_API_KEY'): raise ValueError('ETHERSCAN_API_KEY is required')
        auth={'chainid':1,'apikey':os.environ['ETHERSCAN_API_KEY']}
    response=get(SCOUT,{**params,**auth})
    if str(response.get('status'))=='0' and 'rate limit' in str(response.get('result','')).lower():
        raise RuntimeError('Provider reports rate limit in response body')
    if str(response.get('status'))=='1': return response
    if isinstance(response.get('result'),list) and not response['result'] and 'no' in str(response.get('message','')).lower(): return response
    raise RuntimeError(PROVIDER+' response status='+str(response.get('status'))+' message='+str(response.get('message'))[:100])
def block_at(t,direction):
    result=scout(dict(module='block',action='getblocknobytime',timestamp=t,closest=direction))['result']
    return integer(result['blockNumber'] if isinstance(result,dict) else result)
def eth_events(token,address,start,end,out):
    # Use the time-to-block index first, avoiding a binary search over pruned blocks.
    try:
        lo=max(0,integer(http(f'https://coins.llama.fi/block/ethereum/{start}')['height'])-128)
        hi=integer(http(f'https://coins.llama.fi/block/ethereum/{end}')['height'])+128
        print('ETH bounds from DefiLlama',lo,hi,flush=True)
    except Exception as e:
        print('DefiLlama block lookup failed',type(e).__name__,flush=True)
        lo,hi=block_at(start,'before'),block_at(end,'after')
    rows=[]
    rpc=RPC('ethereum'); receipts={}; indexed=[]
    span=int(os.getenv('ETH_BLOCK_SPAN','50000'))
    if not 1<=span<=1000000: raise ValueError('invalid block span')
    for sig in SIGS[token]:
        h=topic(sig)
        def collect(a,b):
            params=dict(module='logs',action='getLogs',fromBlock=a,toBlock=b,address=address,topic0=h,page=1,offset=1000)
            try:
                response=scout(params)
            except (TimeoutError, URLError) as exc:
                if a==b or (isinstance(exc,HTTPError) and exc.code in (401,403,429)): raise
                mid=(a+b)//2; return collect(a,mid)+collect(mid+1,b)
            logs=response['result']
            if not isinstance(logs,list): raise ValueError('unexpected log schema')
            print('INDEX_RANGE',PROVIDER,token,sig,a,b,len(logs),flush=True)
            dump(out/f'{sig.split("(")[0]}_{a}_{b}.json',{'query':params,'retrieved_at':iso(time.time()),'response':response})
            if len(logs)>=1000:
                if a==b: raise ValueError('single block at result limit')
                mid=(a+b)//2; return collect(a,mid)+collect(mid+1,b)
            return logs
        for a in range(lo,hi+1,span):
            for l in collect(a,min(hi,a+span-1)):
                if l['address'].lower()!=address or l['topics'][0].lower()!=h or not lo<=integer(l['blockNumber'])<=hi: raise ValueError('filter mismatch')
                ts=integer(l['timeStamp'])
                if not start<=ts<end: continue
                indexed.append((l,sig,ts))
    # Group by transaction: malformed, missing or conflicting indices must use
    # the canonical receipt, including all relevant events in that receipt.
    groups={}
    for l,sig,ts in indexed:
        groups.setdefault(l['transactionHash'].lower(),[]).append((l,sig,ts))
    topic_map={topic(sig):sig for sig in SIGS[token]}
    unresolved=[]
    for tx,entries in groups.items():
        local={};needs_receipt=False
        for l,sig,ts in entries:
            try:
                clean=dict(l,topics=[x for x in l['topics'] if x and x!='0x'])
                wallet,destroyed=decode(clean,sig)
                idx=integer(l['logIndex'])
                row=dict(zip(FIELDS,['ethereum',token,address,iso(ts),integer(l['blockNumber']),tx,idx,'block',sig,wallet,destroyed,PROVIDER]))
                if idx in local and local[idx]!=row: needs_receipt=True
                local[idx]=row
            except (ValueError,KeyError,TypeError,IndexError):
                needs_receipt=True
        if not needs_receipt:
            rows.extend(local.values());continue
        try:
            rec=rpc.call('eth_getTransactionReceipt',[tx])
            dump(out/'receipt_recovery'/f'{tx}.json',rec)
            b=integer(rec['blockNumber'])
            if rec['transactionHash'].lower()!=tx or integer(rec['status'])!=1 or any(integer(l['blockNumber'])!=b for l,_,_ in entries):
                raise ValueError('receipt identity mismatch')
            block=rpc.block(b)
            if block['hash'].lower()!=rec['blockHash'].lower(): raise ValueError('receipt block hash mismatch')
            ts=integer(block['timestamp'])
            if not start<=ts<end: raise ValueError('receipt block outside month')
            canonical={}
            for v in rec['logs']:
                if v['address'].lower()!=address or not v.get('topics') or v['topics'][0].lower() not in topic_map or v.get('removed'): continue
                sig=topic_map[v['topics'][0].lower()]
                wallet,destroyed=decode(v,sig);idx=integer(v['logIndex'])
                if idx in canonical: raise ValueError('duplicate canonical index')
                canonical[idx]=dict(zip(FIELDS,['ethereum',token,address,iso(ts),b,tx,idx,'block',sig,wallet,destroyed,PROVIDER]))
            if not canonical or not {sig for _,sig,_ in entries}.issubset({r['event'] for r in canonical.values()}): raise ValueError('receipt missing indexed event type')
            rows.extend(canonical.values())
            print('CANONICAL_RECOVERY',token,tx,len(canonical),flush=True)
        except Exception as exc:
            unresolved.append({'tx':tx,'error':str(exc)[:250],'indexed_records':len(entries)})
            print('UNRESOLVED_RECEIPT',token,tx,str(exc)[:250],flush=True)
    if unresolved:
        dump(out/'unresolved.json',unresolved)
        # Preserve clean rows, without certifying the month complete.
        with (out/'partial_events.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
        raise ValueError(f'{len(unresolved)} transactions unresolved; clean rows and raw pages retained')
    return rows
def eth_rpc_events(token,address,start,end,out):
    rpc=RPC('ethereum')
    lo=max(0,integer(http(f'https://coins.llama.fi/block/ethereum/{start}')['height'])-128)
    hi=integer(http(f'https://coins.llama.fi/block/ethereum/{end}')['height'])+128
    hashes={topic(sig):sig for sig in SIGS[token]}
    logs=gather(rpc,address,hashes,lo,hi,out/'rpc_raw',5000)
    blocks={};rows=[]
    for l in logs:
        b=integer(l['blockNumber'])
        if b not in blocks:
            blocks[b]=rpc.block(b)
            dump(out/'blocks'/f'{b}.json',blocks[b])
        block=blocks[b]
        if block['hash'].lower()!=l['blockHash'].lower(): raise ValueError('block hash mismatch')
        ts=integer(block['timestamp'])
        if not start<=ts<end: continue
        sig=hashes[l['topics'][0].lower()]
        wallet,destroyed=decode(l,sig)
        rows.append(dict(zip(FIELDS,['ethereum',token,address,iso(ts),b,l['transactionHash'],integer(l['logIndex']),'block',sig,wallet,destroyed,'ethereum_rpc'])))
    return rows

def tron_wallet(x):
    original=str(x)
    x=original.lower()
    if x.startswith('0x'): x=x[2:]
    if len(x)==42 and x.startswith('41'): x=x[2:]
    if len(x)==40 and all(c in '0123456789abcdef' for c in x): return '0x'+x
    alphabet='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
    if original.startswith('T') and len(original)==34 and all(c in alphabet for c in original):
        n=0
        for c in original: n=n*58+alphabet.index(c)
        raw=n.to_bytes((n.bit_length()+7)//8,'big')
        if len(raw)==25 and raw[0]==65 and hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4]==raw[-4:]:
            return '0x'+raw[1:21].hex()
    raise ValueError('unexpected TRON address encoding')
def tron_events(address,start,end,out):
    rows=[]
    headers={'TRON-PRO-API-KEY':os.environ['TRONGRID_API_KEY']} if os.getenv('TRONGRID_API_KEY') else {}
    for sig in SIGS['USDT']:
        name=sig.split('(')[0]
        params=dict(event_name=name,only_confirmed='true',min_timestamp=start*1000,max_timestamp=end*1000-1,order_by='block_timestamp,asc',limit=200)
        seen=set();page=0
        while True:
            response=get(TRON,params,headers)
            if response.get('success') is not True or not isinstance(response.get('data'),list): raise ValueError('unexpected TronGrid schema')
            page+=1;dump(out/f'{name}_{page:04}.json',{'query':params,'retrieved_at':iso(time.time()),'response':response})
            for l in response['data']:
                if l['event_name']!=name or l['contract_address'] not in ('TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t','41'+address[2:],address): raise ValueError('TRON filter mismatch')
                ts=integer(l['block_timestamp'])/1000
                if not start<=ts<end: raise ValueError('TRON timestamp outside query')
                result=l['result']; wallet=tron_wallet(result['0']); destroyed=integer(result['1']) if name=='DestroyedBlackFunds' else None
                rows.append(dict(zip(FIELDS,['tron','USDT',address,iso(ts),integer(l['block_number']),l['transaction_id'],integer(l['event_index']),'transaction',sig,wallet,destroyed,'trongrid'])))
            fp=response.get('meta',{}).get('fingerprint')
            if not fp:
                if len(response['data'])>=200: raise ValueError('full page without cursor')
                break
            if fp in seen or page>=500: raise ValueError('pagination incomplete')
            seen.add(fp);params['fingerprint']=fp
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--chain',choices=['ethereum','tron']);p.add_argument('--token',choices=['USDT','USDC']);a=p.parse_args()
    start,end=stamp(a.start),stamp(a.end);out=Path('output')/f'{a.start}_{a.end}'/'indexed';out.mkdir(parents=True,exist_ok=True)
    manifest={};rows=[];failed=False
    for chain,token,address in CONTRACTS:
        key=f'{chain}_{token}'
        if a.chain and chain!=a.chain: continue
        if a.token and token!=a.token: continue
        try:
            if chain=='ethereum':
                batch=eth_events(token,address,start,end,out/'raw'/key)
            else: batch=tron_events(address,start,end,out/'raw'/key)
            ids={}
            for r in batch:
                k=(r['transaction_hash'].removeprefix('0x').lower(),r['log_index'])
                if k in ids and r!=ids[k]: raise ValueError('conflicting duplicate')
                ids[k]=r
            batch=list(ids.values());rows+=batch
            counts={sig:sum(r['event']==sig for r in batch) for sig in SIGS[token]}
            manifest[key]={'status':'indexed_logs_collected_not_independently_verified','counts':counts,'total':len(batch)}
        except Exception as e:
            manifest[key]={'status':'failed','error':str(e)[:400]};failed=True
        dump(out/'manifest.json',manifest)
        with (out/'events.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    print(json.dumps(manifest,indent=2));return int(failed)
if __name__=='__main__': raise SystemExit(main())
