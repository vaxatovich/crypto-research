"""Verify equal-forward candidates with block-level token accounting.
No ownership inference. Only a zero pre-credit balance plus adjacent
receipt events and reconciled full-block token balance can prove a
unique forwarding of an incoming lot under fungible balance accounting.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm,identity,TRANSFER
from collectors.hack_engine_graph import swaps
from collectors.hack_engine_windows import parse_log,CONFIG
from onchain.rpc import CachedRPC
USDC="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"

def check(task,db,out):
    review,s=task;c=connect(db,True);z={"id":review["id"],"settlement_id":s["id"],"row":s["row"],"hash":s["hash"],"status":"incomplete"}
    try:
        ch=s["chain"];assert ch=="ethereum" and review["output_asset"]==USDC
        cid,_,_,urls,archives=CONFIG[ch];rpc=CachedRPC(urls,cid,out/"raw"/ch,timeout=8);arc=CachedRPC(archives,cid,out/"raw"/ch,timeout=8)
        data,status,refs=evm_receipt(c,ch,s["hash"]);assert status=="verified"
        r,ts=data;n=int(r["blockNumber"],16);bh=r["blockHash"].lower()
        d=decode_evm(ch,r);o=s["output"];f=review["candidate_forward_events"][0];w=o["to"];q=int(o["raw"])
        assert o in d["transfers"] and f in d["transfers"] and f["from"]==w and f["asset"]==USDC and f["raw"]==o["raw"]
        tp="0x"+w[2:].rjust(64,"0");ev={}
        for direction,topics in [("in",[TRANSFER,None,tp]),("out",[TRANSFER,tp])]:
            logs=rpc.call("eth_getLogs",[{"fromBlock":hex(n),"toBlock":hex(n),"address":USDC,"topics":topics}])
            assert isinstance(logs,list) and len(logs)<10000
            for l in logs:
                e=parse_log(l,USDC);assert e["block"]==n and e["block_hash"]==bh and e["src" if direction=="out" else "dst"]==w
                k=(e["hash"],e["index"]);assert k not in ev or ev[k]==e;ev[k]=e
        seq=sorted(ev.values(),key=lambda e:e["index"]);assert len({e["index"] for e in seq})==len(seq)
        # Check scoped events against complete canonical receipts, not
        # merely the provider's getLogs response.
        for h in {e["hash"] for e in seq}:
            data,st,_=evm_receipt(c,ch,h)
            rr=data[0] if st=="verified" else rpc.receipt(h)
            assert rr["transactionHash"].lower()==h and rr["blockHash"].lower()==bh and int(rr["status"],16)==1
            actual={}
            for l in rr["logs"]:
                if l["address"].lower()!=USDC or len(l["topics"])!=3 or l["topics"][0].lower()!=TRANSFER:continue
                e=parse_log(l,USDC)
                if w in (e["src"],e["dst"]):actual[(h,e["index"])]=e
            assert actual=={k:e for k,e in ev.items() if k[0]==h}
        def bal(n):return int(arc.call("eth_call",[{"to":USDC,"data":"0x70a08231"+w[2:].rjust(64,"0")},hex(n)]),16)
        op,cl=bal(n-1),bal(n);b=op;before=None;credit=None;debit=None;between=0;opened=False
        for e in seq:
            if e["hash"]==s["hash"] and e["index"]==o["index"]:
                assert e["src"]==o["from"] and e["dst"]==w and int(e["raw"])==q;before=b;credit=e;opened=True
            elif e["hash"]==s["hash"] and e["index"]==f["index"]:
                assert e["src"]==w and e["dst"]==f["to"] and int(e["raw"])==q;debit=e;opened=False
            elif opened:between+=1
            b+=int(e["raw"])*((e["dst"]==w)-(e["src"]==w));assert b>=0
        assert credit and debit and before is not None and b==cl
        z.update(block=n,opening_raw=str(op),closing_raw=str(cl),pre_credit_raw=str(before),intervening_events=between,events=len(seq),balance_reconciled=True,receipt_refs=refs)
        if between:z["status"]="hold:intervening_events"
        elif before:z.update(status="bounded_forward_only",forward_lower_raw=str(max(0,q-before)),forward_upper_raw=str(q))
        else:
            z.update(status="exact_forward",forward_lower_raw=str(q),forward_upper_raw=str(q),forward=debit)
            # Pair the next pool if the exact forward is its unique input.
            matches=[x for x in swaps(r,d["transfers"]) if x["status"]=="event_and_pool_deltas_matched" and x["pool"]==f["to"] and x["input_asset"]==USDC and x["input_raw"]==f["raw"]]
            if len(matches)==1:
                x=matches[0];ins=[t for t in d["transfers"] if t["asset"]==USDC and t["to"]==f["to"]];outs=[t for t in d["transfers"] if t["asset"]==x["output_asset"] and t["from"]==f["to"]]
                if ins==[f] and len(outs)==1 and outs[0]["raw"]==x["output_raw"]:z.update(next_pool_settlement=outs[0],next_pool_signal=x)
    except Exception as e:z.update(error=type(e).__name__+": "+str(e)[:350])
    finally:c.close()
    return z

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    tasks=[tuple(map(json.loads,r)) for r in c.execute("SELECT v.payload,s.payload FROM swap_continuation_review v JOIN swap_settlement s ON s.id=v.settlement_id WHERE v.state='single_equal_forward_candidate'")]
    assert len(tasks)==12;c.close()
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(lambda t:check(t,a.db,a.out),tasks))
    c=connect(a.db);c.execute("CREATE TABLE IF NOT EXISTS swap_forward_verification(id TEXT PRIMARY KEY,settlement_id TEXT NOT NULL REFERENCES swap_settlement(id),status TEXT NOT NULL,payload TEXT NOT NULL)")
    for z in results:c.execute("INSERT OR REPLACE INTO swap_forward_verification VALUES(?,?,?,?)",(z["id"],z["settlement_id"],z["status"],encode(z)))
    for f in sorted((a.out/"raw").glob("*/*/*.json")):
        obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
        c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"swap-forward/"+sha))
    assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    info={"attempted":len(results),"statuses":dict(Counter(z["status"] for z in results)),"next_pool_settlements":sum("next_pool_settlement" in z for z in results),"economic_promotions":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"forward-verification.json",results);dump(a.out/"forward-verification-summary.json",info);print("FORWARD "+encode(info));print("FORWARD_CASES "+encode([{k:z.get(k) for k in ("row","hash","status","pre_credit_raw","intervening_events","error","next_pool_settlement")} for z in results]));c.close()
if __name__=="__main__":main()
