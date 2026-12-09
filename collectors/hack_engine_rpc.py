"""Incremental public RPC receipt hydration for the historical evidence store.

Batched JSON-RPC requests, per-chain worker, provider capability detection,
bounded fallback; no economic role changes. Existing raw evidence is reused.
"""
import argparse
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit
from collectors.hack_engine import connect,encode,digest,dump,cached,process,identity

CHAINS={
 "ethereum":(1,["https://gateway.tenderly.co/public/mainnet","https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://public.1rpc.io/eth","https://ethereum.public.blockpi.network/v1/rpc/public"]),
 "arbitrum":(42161,["https://arbitrum-one-rpc.publicnode.com","https://gateway.tenderly.co/public/arbitrum","https://arb1.arbitrum.io/rpc"]),
 "bsc":(56,["https://bsc-rpc.publicnode.com","https://bsc-dataseed.binance.org","https://bsc.drpc.org"]),
 "optimism":(10,["https://optimism-rpc.publicnode.com","https://mainnet.optimism.io","https://optimism.drpc.org"]),
 "polygon":(137,["https://polygon-bor-rpc.publicnode.com","https://polygon.drpc.org"]),
 "base":(8453,["https://base-rpc.publicnode.com","https://mainnet.base.org"]),
 "avalanche":(43114,["https://api.avax.network/ext/bc/C/rpc","https://avalanche-c-chain-rpc.publicnode.com"]),
}
class BatchRPC:
    def __init__(self,chain,batch_size=12):
        self.chain=chain;self.chain_id,self.urls=CHAINS[chain]
        self.batch_size=batch_size;self.validated=set();self.no_batch=set()
        self.disabled=set();self.cooldown={};self.stats=Counter();self.failures=Counter()
        self.next_request={};self.request_limit=800
    def send(self,url,body):
        if self.stats["http_requests"]>=self.request_limit:raise RuntimeError("request budget exhausted")
        delay=max(0,self.next_request.get(url,0)-time.monotonic())
        if delay:time.sleep(delay)
        self.next_request[url]=time.monotonic()+0.15
        self.stats["http_requests"]+=1
        req=Request(url,data=encode(body).encode(),headers={"Content-Type":"application/json","User-Agent":"historical-hack-engine/1"})
        try:
            with urlopen(req,timeout=9) as response:return json.load(response)
        except HTTPError as e:
            if e.code in (401,403) and not isinstance(body,list):self.disabled.add(url)
            if e.code==429:
                try:retry=int(e.headers.get("Retry-After") or 20)
                except ValueError:retry=20
                self.cooldown[url]=time.monotonic()+max(10,min(300,retry))
            raise
    def ensure(self,url):
        if url in self.validated:return
        r=self.send(url,{"jsonrpc":"2.0","id":0,"method":"eth_chainId","params":[]})
        if int(r["result"],16)!=self.chain_id:self.disabled.add(url);raise ValueError("chain id mismatch")
        self.validated.add(url)
    def acquire(self,method,params):
        remaining=list(enumerate(params));out={}
        for url in self.urls:
            if not remaining:break
            if url in self.disabled or self.cooldown.get(url,0)>time.monotonic():continue
            try:self.ensure(url)
            except Exception as e:
                self.failures[urlsplit(url).hostname+":chain_validation:"+type(e).__name__]+=1;continue
            pending=[];cursor=0;fail_streak=0
            width=1 if url in self.no_batch else self.batch_size
            while cursor<len(remaining):
                if url in self.disabled or self.cooldown.get(url,0)>time.monotonic():
                    pending+=remaining[cursor:];break
                chunk=remaining[cursor:cursor+width]
                body=[{"jsonrpc":"2.0","id":j+1,"method":method,"params":p} for j,p in chunk]
                try:
                    response=self.send(url,body if len(body)>1 else body[0])
                    if len(body)>1 and not isinstance(response,list):raise ValueError("batch not supported")
                    rr=response if isinstance(response,list) else [response]
                    byid={}
                    for r in rr:
                        rid=r.get("id")
                        if rid in byid:raise ValueError("duplicate rpc id")
                        byid[rid]=r
                    accepted=[]
                    for j,p in chunk:
                        r=byid.get(j+1,{})
                        if not r.get("error") and r.get("result") is not None:
                            accepted.append((j,p,r["result"]))
                    if not accepted:
                        if len(chunk)>1:
                            width=max(1,width//2)
                            if width==1:self.no_batch.add(url)
                            self.stats["batch_reductions"]+=1
                            continue
                        fail_streak+=1
                    else:fail_streak=0
                    success={j for j,_,_ in accepted}
                    for j,p,result in accepted:
                        out[j]={"provider":urlsplit(url).hostname,"method":method,"params":p,"result":result}
                        self.stats["results"]+=1
                    pending.extend((j,p) for j,p in chunk if j not in success)
                    cursor+=len(chunk)
                except Exception as e:
                    code=e.code if isinstance(e,HTTPError) else None
                    self.failures[urlsplit(url).hostname+":"+method+":"+type(e).__name__+(":"+str(code) if code else "")]+=1
                    if len(chunk)>1 and (isinstance(e,ValueError) or code in {400,403,405,413,415,422,500}):
                        width=max(1,width//2)
                        if width==1:self.no_batch.add(url)
                        self.stats["batch_reductions"]+=1
                        continue
                    fail_streak+=1;pending+=chunk;cursor+=len(chunk)
                if fail_streak>=3:
                    self.cooldown[url]=time.monotonic()+30
                    pending+=remaining[cursor:];break
            remaining=pending
        return out
def fetch_chain(chain,hashes,db,batch_size):
    c=connect(db,True);rpc=BatchRPC(chain,batch_size);start=time.perf_counter()
    raw=[];receipts={};missing=[];errors=[]
    for h in hashes:
        existing=cached(c,chain,"eth_getTransactionReceipt",h)
        if existing:receipts[h]=existing[0][1]
        else:missing.append(h)
    vals=rpc.acquire("eth_getTransactionReceipt",[[h] for h in missing])
    for j,obj in vals.items():
        h=missing[j];r=obj["result"]
        try:
            if r["transactionHash"].lower()!=h or not r.get("blockHash") or r.get("status") is None:raise ValueError("receipt identity")
            receipts[h]=r;raw.append(obj)
        except Exception as e:errors.append({"hash":h,"error":str(e)})
    need={}
    for h,r in receipts.items():
        bh=r["blockHash"].lower()
        if not cached(c,chain,"eth_getBlockByNumber",bh):need[bh]=r["blockNumber"]
    items=sorted(need.items())
    vals=rpc.acquire("eth_getBlockByNumber",[[n,False] for _,n in items])
    for j,obj in vals.items():
        bh,n=items[j];r=obj["result"]
        if r["hash"].lower()!=bh or int(r["number"],16)!=int(n,16):
            errors.append({"block":n,"error":"canonical block mismatch"});continue
        raw.append(obj)
    c.close()
    return {"chain":chain,"requested":len(hashes),"cached_receipts":len(hashes)-len(missing),"received_receipts":len(receipts),"raw":raw,"errors":errors,"stats":dict(rpc.stats),"failures":dict(rpc.failures),"seconds":round(time.perf_counter()-start,3)}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--db",type=Path,required=True);ap.add_argument("--out",type=Path,required=True);ap.add_argument("--budget",type=int,default=0);ap.add_argument("--batch-size",type=int,default=12);args=ap.parse_args()
    assert 1<=args.batch_size<=20
    args.out.mkdir(parents=True,exist_ok=True);start=time.perf_counter()
    c=connect(args.db)
    # Do not recreate the whole ledger. Select only missing raw evidence.
    jobs=[dict(t) for t in c.execute("""SELECT q.* FROM task q JOIN tx t ON
      q.row=t.row AND q.chain=t.chain AND q.hash=t.hash
      WHERE q.stage='decode_receipt' AND q.state IN ('raw_receipt_missing','canonical_block_missing')
      ORDER BY q.priority, q.chain,q.row,q.hash""") if t["chain"] in CHAINS]
    if args.budget:jobs=jobs[:args.budget]
    groups=defaultdict(set)
    for t in jobs:groups[t["chain"]].add(t["hash"])
    c.close()
    with ThreadPoolExecutor(max_workers=4) as pool:
        fut=[pool.submit(fetch_chain,chain,sorted(hs),args.db,args.batch_size) for chain,hs in sorted(groups.items())]
        results=[f.result() for f in fut]
    c=connect(args.db)
    c.execute("CREATE TABLE IF NOT EXISTS observation_history(id TEXT PRIMARY KEY,task_id TEXT NOT NULL,payload TEXT NOT NULL)")
    stats=[];nraw=0
    for r in results:
        chain=r["chain"]
        for obj in r["raw"]:
            payload=encode(obj);sha=digest(payload);method=obj["method"];ident=identity(method,obj["result"],obj["params"])
            c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload))
            c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(chain,method,ident,sha,"engine-rpc/"+sha))
            nraw+=1
        stats.append({k:v for k,v in r.items() if k!="raw"})
    outcomes=[]
    for t in jobs:
        a=process(c,t);outcomes.append(a)
        old=c.execute("SELECT payload FROM observation WHERE task_id=?",(a["id"],)).fetchone()
        if old:
            prev=old["payload"];c.execute("INSERT OR IGNORE INTO observation_history VALUES(?,?,?)",(digest(a["id"]+prev),a["id"],prev))
        c.execute("INSERT OR REPLACE INTO observation VALUES(?,?,?)",(a["id"],a["status"],encode(a)))
        c.execute("UPDATE task SET state=? WHERE id=?",(a["status"],a["id"]))
        if a["status"]=="verified":
            c.execute("UPDATE task SET state='verified' WHERE row=? AND chain=? AND hash=? AND stage='acquire_or_review_evidence'",(a["row"],a["chain"],a["hash"]))
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not list(c.execute("PRAGMA foreign_key_check"))
    allstatus=dict(Counter(r["state"] for r in c.execute("SELECT state FROM task WHERE stage='decode_receipt'")))
    counts=dict(Counter(a["status"] for a in outcomes))
    info={"attempted":len(jobs),"new_raw_records":nraw,"outcomes":counts,"all_decode_statuses":allstatus,"rpc_http_requests":sum(r["stats"].get("http_requests",0) for r in stats),"chains":stats,"seconds":round(time.perf_counter()-start,3),"economic_promotions":0,"transactions":c.execute("SELECT count(*) FROM tx").fetchone()[0]}
    dump(args.out/"rpc-summary.json",info);dump(args.out/"rpc-observations.json",outcomes)
    # Single durable checkpoint including all pre-existing evidence and results.
    print("HYDRATION "+encode({k:v for k,v in info.items() if k!="chains"}))
    print("CHAINS "+encode(stats));c.close()
if __name__=="__main__":main()
