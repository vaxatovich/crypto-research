"""Read-only pilot: contract logs and prior-block balance snapshots, not final research data."""
import argparse, csv, json, os, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

CONTRACTS = [('ethereum','USDT','0xdac17f958d2ee523a2206206994597c13d831ec7'),
             ('ethereum','USDC','0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'),
             ('tron','USDT','0xa614f803b6fd780986a42c78ec9c7f77e6ded13c')]
SIGS = {'USDT':['AddedBlackList(address)','RemovedBlackList(address)','DestroyedBlackFunds(address,uint256)'],
        'USDC':['Blacklisted(address)','UnBlacklisted(address)']}
DEFAULT = {'ethereum':'https://ethereum-rpc.publicnode.com,https://eth.llamarpc.com',
           'tron':'https://api.trongrid.io/jsonrpc,https://tron-evm-rpc.publicnode.com'}
EXPECTED_CHAIN = {'ethereum':1,'tron':728126428}

def stamp(s): return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
def iso(t): return datetime.fromtimestamp(t,timezone.utc).isoformat()
def number(s): return int(s,16) if isinstance(s,str) else int(s)
def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)); tmp.replace(path)
def http(url,payload=None,headers=None):
    h={'User-Agent':'crypto-research/0.1','Content-Type':'application/json',**(headers or {})}
    with urlopen(Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers=h),timeout=25) as r:
        return json.load(r)
def topic(sig):
    from Crypto.Hash import keccak
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return '0x'+h.hexdigest()

class RPC:
    def __init__(self,chain):
        self.chain=chain; self.urls=os.getenv(chain.upper()+'_RPC_URLS',DEFAULT[chain]).split(','); self.urls=[u.strip() for u in self.urls if u.strip()]; self.last_host=None; self.valid=set()
    def call(self,method,params):
        errors=[]
        for url in self.urls:
            host=urlsplit(url).hostname
            try:
                headers={'TRON-PRO-API-KEY':os.environ['TRONGRID_API_KEY']} if self.chain=='tron' and host=='api.trongrid.io' and os.getenv('TRONGRID_API_KEY') else {}
                def send(m,p):
                    resp=http(url,{'jsonrpc':'2.0','id':1,'method':m,'params':p},headers)
                    if 'error' in resp or resp.get('result') is None: raise RuntimeError('RPC error or null result')
                    return resp['result']
                if url not in self.valid:
                    if number(send('eth_chainId',[]))!=EXPECTED_CHAIN[self.chain]: raise ValueError('wrong chain ID')
                    self.valid.add(url)
                result=send(method,params); self.last_host=host; time.sleep(.08); return result
            except Exception as e: errors.append(f'{host}: {type(e).__name__}'); time.sleep(.4)
        raise RuntimeError(f'{method}: '+', '.join(errors))
    def block(self,n): return self.call('eth_getBlockByNumber',[hex(n),False])
    def lower_bound(self,t):
        lo,hi=0,number(self.call('eth_blockNumber',[]))
        if number(self.block(hi)['timestamp'])<t: raise ValueError('requested end date beyond chain tip')
        while lo<hi:
            mid=(lo+hi)//2
            if number(self.block(mid)['timestamp'])<t: lo=mid+1
            else: hi=mid
        return lo

def decode(log,signature):
    # Known ABI layouts: one address, indexed or unindexed, and optional uint256.
    words=[x[2:] for x in log['topics'][1:]]
    data=log['data'][2:]
    if len(data)%64: raise ValueError('bad data length')
    words += [data[i:i+64] for i in range(0,len(data),64)]
    n=2 if signature.startswith('Destroyed') else 1
    if len(words)!=n or len(words[0])!=64 or words[0][:24]!='0'*24: raise ValueError('unexpected ABI layout')
    return '0x'+words[0][-40:].lower(), int(words[1],16) if n==2 else None

def gather(rpc,address,hashes,lo,hi,folder,step):
    """Persist successful inclusive intervals; split rejected intervals; never silently skip."""
    def one(a,b):
        path=folder/f'{a}-{b}.json'
        if path.exists():
            saved=json.loads(path.read_text()); return saved['logs']
        try:
            logs=rpc.call('eth_getLogs',[{'address':address,'fromBlock':hex(a),'toBlock':hex(b),'topics':[list(hashes)]}])
            if not isinstance(logs,list) or len(logs)>=1000: raise ValueError('unexpected or potentially capped response')
            for l in logs:
                if l['address'].lower()!=address or l['topics'][0].lower() not in hashes or not a<=number(l['blockNumber'])<=b or l.get('removed'): raise ValueError('log filter mismatch')
        except Exception:
            if a==b: raise
            mid=(a+b)//2
            # Avoid exploding on a total provider outage: first test one block.
            rpc.call('eth_getLogs',[{'address':address,'fromBlock':hex(a),'toBlock':hex(a),'topics':[list(hashes)]}])
            return one(a,mid)+one(mid+1,b)
        dump(path,{'from_block':a,'to_block':b,'provider':rpc.last_host,'retrieved_at':iso(time.time()),'logs':logs}); return logs
    all_logs=[]
    for a in range(lo,hi+1,step): all_logs+=one(a,min(a+step-1,hi))
    return all_logs

def csv_write(path,rows,fields):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

FIELDS=['chain','token','contract','timestamp_utc','block_number','block_hash','transaction_hash','transaction_index','log_index','event','wallet_hex','destroyed_units_raw','prior_block_balance_raw','balance_status']

def collect(args):
    start,end=stamp(args.start),stamp(args.end)
    if end<=start: raise ValueError('end must be greater than start')
    out=Path(args.out)/f'{args.start}_{args.end}';out.mkdir(parents=True,exist_ok=True)
    manifest={'start_utc':iso(start),'end_utc_exclusive':iso(end),'runs':{},'limitations':['Prior-block balance is not exact pre-event state; same-block adjustments not implemented.','Log coverage is provider-reported; independent reconciliation required.','ABI mapping requires historical implementation checks.']}
    rows=[]; failed=False
    for chain,token,address in CONTRACTS:
        key=f'{chain}_{token}';status={};manifest['runs'][key]=status
        if args.chain and chain!=args.chain: status['status']='not_selected';continue
        try:
            rpc=RPC(chain); lo,hi=rpc.lower_bound(start),rpc.lower_bound(end)-1
            hashes={topic(s):s for s in SIGS[token]};status.update(from_block=lo,to_block=hi)
            logs=gather(rpc,address,hashes,lo,hi,out/'raw'/key,5000)
            seen={}; local=[]; blocks={}; failures=0; attempts=0
            for l in sorted(logs,key=lambda v:(number(v['blockNumber']),number(v['logIndex']))):
                identity=(l['transactionHash'].lower(),number(l['logIndex']))
                if identity in seen:
                    if seen[identity]!=l: raise ValueError('conflicting duplicate')
                    continue
                seen[identity]=l
                b=number(l['blockNumber']);sig=hashes[l['topics'][0].lower()];wallet,destroyed=decode(l,sig)
                if b not in blocks: blocks[b]=rpc.block(b)
                block=blocks[b]; t=number(block['timestamp'])
                if not start<=t<end or block['hash'].lower()!=l['blockHash'].lower(): raise ValueError('block mismatch')
                balance=None; bs='not_attempted'
                if args.balance_limit and attempts<args.balance_limit and failures<3 and not sig.startswith('Destroyed'):
                    attempts+=1
                    try:
                        raw=rpc.call('eth_call',[{'to':address,'data':'0x70a08231'+'0'*24+wallet[2:]},hex(b-1)])
                        if len(raw)!=66: raise ValueError('invalid balanceOf response')
                        balance=number(raw);bs='prior_block_only';failures=0
                    except Exception: failures+=1;bs='archive_query_failed'
                local.append(dict(zip(FIELDS,[chain,token,address,iso(t),b,l['blockHash'],l['transactionHash'],number(l['transactionIndex']),number(l['logIndex']),sig,wallet,destroyed,balance,bs])))
            rows+=local;status.update(status='logs_collected_not_independently_verified',unique_logs=len(local),balance_attempts=attempts,balance_success=sum(r['balance_status']=='prior_block_only' for r in local))
        except Exception as e: status.update(status='failed',error=str(e));failed=True
        dump(out/'manifest.json',manifest);csv_write(out/'events.csv',rows,FIELDS)
    for chain,token,_ in CONTRACTS:
        if args.chain and chain!=args.chain: continue
        key=f'{chain}_{token}'; asset={'USDT':1,'USDC':2}[token]
        try:
            url=f'https://stablecoins.llama.fi/stablecoincharts/{"Ethereum" if chain=="ethereum" else "Tron"}?stablecoin={asset}'
            data=http(url)
            if not isinstance(data,list) or not data: raise ValueError('unexpected supply response')
            dump(out/'supply'/f'{key}.json',{'source':url,'retrieved_at':iso(time.time()),'data':data})
            manifest['runs'][key]['supply_status']='raw_downloaded_schema_not_validated'
        except Exception as e: manifest['runs'][key]['supply_status']=f'failed: {type(e).__name__}';failed=True
    dump(out/'manifest.json',manifest);print(json.dumps(manifest,indent=2));return int(failed)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--start',default='2026-10-01');p.add_argument('--end',default='2026-11-01');p.add_argument('--out',default='output');p.add_argument('--chain',choices=DEFAULT);p.add_argument('--balance-limit',type=int,default=10,help='max prior-block balance calls per contract');raise SystemExit(collect(p.parse_args()))
