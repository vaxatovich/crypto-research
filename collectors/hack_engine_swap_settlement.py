"""Exact pool input/output pairing for bounded downstream lots.
An output event is a pool settlement observation, not ownership or final destination.
Never assume that a router forwards the same stolen units from equal amounts alone.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm
from collectors.hack_engine_graph import swaps

def pair(v,transfers,signals):
    e=v["event"];asset=v["asset"];q=int(e["raw"])
    assert int(e["first_exit_lower_raw"])==int(e["first_exit_upper_raw"])==q
    m=[s for s in signals if s["status"]=="event_and_pool_deltas_matched" and s["pool"]==e["dst"] and s["input_asset"]==asset and int(s["input_raw"])==q]
    if len(m)!=1:return {"status":"hold:pool_match_not_unique"}
    s=m[0];pool=s["pool"]
    ins=[x for x in transfers if x["asset"]==asset and x["to"]==pool]
    outs=[x for x in transfers if x["asset"]==s["output_asset"] and x["from"]==pool]
    if len(ins)!=1 or len(outs)!=1:return {"status":"hold:nonunique_pool_transfers"}
    i,o=ins[0],outs[0]
    if (i["from"],i["to"],i["index"],i["raw"])!=(e["src"],e["dst"],e["index"],e["raw"]) or o["raw"]!=s["output_raw"]:return {"status":"hold:pool_transfer_mismatch"}
    if o["to"] in {pool,"0x"+"0"*40} or o["asset"]==asset:return {"status":"hold:invalid_output"}
    # The pool can pay output before its input in callback-based swaps;
    # the canonical receipt establishes the atomic settlement, not ordering
    # between assets outside that transaction.
    return {"status":"pool_input_output_matched","input":i,"output":o,"pool_signal":s,"scope":"exact pool settlement from bounded input; output recipient ownership and onward provenance not established"}

def selftest():
    a,b,p,w,z="a","b","p","w","z"
    i={"asset":a,"from":w,"to":p,"index":1,"raw":"10"};o={"asset":b,"from":p,"to":z,"index":0,"raw":"8"}
    s={"status":"event_and_pool_deltas_matched","pool":p,"input_asset":a,"input_raw":"10","output_asset":b,"output_raw":"8"}
    v={"asset":a,"event":{"src":w,"dst":p,"index":1,"raw":"10","first_exit_lower_raw":"10","first_exit_upper_raw":"10"}}
    assert pair(v,[i,o],[s])["status"]=="pool_input_output_matched"
    assert pair(v,[i,o,dict(o,index=2)],[s])["status"].startswith("hold")
    assert pair(v,[i,dict(o,raw="9")],[s])["status"].startswith("hold")
    assert pair(v,[i,o],[s,s])["status"].startswith("hold")

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);selftest()
    start=time.perf_counter();c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.executescript("""CREATE TABLE IF NOT EXISTS swap_settlement(id TEXT PRIMARY KEY,classification_id TEXT NOT NULL REFERENCES downstream_classification(id),status TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS swap_continuation_review(id TEXT PRIMARY KEY,settlement_id TEXT NOT NULL REFERENCES swap_settlement(id),state TEXT NOT NULL,payload TEXT NOT NULL);""")
    results=[];seen=set();cache={};reviews=[]
    for x in c.execute("SELECT * FROM downstream_classification WHERE category='pool_swap_input_matched' ORDER BY id"):
        v=json.loads(x["payload"]);e=v["event"];k=(v["chain"],e["hash"])
        if k not in cache:
            data,status,refs=evm_receipt(c,*k);assert status=="verified"
            r,ts=data;assert int(r["status"],16)==1
            d=decode_evm(k[0],r);cache[k]=(r,ts,refs,d,swaps(r,d["transfers"]))
        r,ts,refs,d,s=cache[k];assert ts==e["timestamp"]
        z=pair(v,d["transfers"],s);i=digest(encode([x["id"],"pool_settlement_v1"]))
        record={"id":i,"classification_id":x["id"],"row":v["row"],"chain":k[0],"hash":k[1],"timestamp":ts,"root_window":v["root_window"],"receipt_refs":refs,**z}
        if z["status"]=="pool_input_output_matched":
            o=z["output"];physical=(*k,o["index"])
            assert physical not in seen,"duplicate claimed pool output"
            seen.add(physical)
            # Identify output forwarding candidates, not automatically verified
            # provenance: existing balances and aggregated router flows remain open.
            outgoing=[t for t in d["transfers"] if t["asset"]==o["asset"] and t["from"]==o["to"] and t["index"]>o["index"]]
            incoming=[t for t in d["transfers"] if t["asset"]==o["asset"] and t["to"]==o["to"]]
            net=sum(int(t["raw"]) for t in incoming)-sum(int(t["raw"]) for t in d["transfers"] if t["asset"]==o["asset"] and t["from"]==o["to"])
            matching=[t for t in outgoing if t["raw"]==o["raw"]]
            state="single_equal_forward_candidate" if len(incoming)==1 and len(outgoing)==len(matching)==1 and net==0 else "aggregated_or_retained_output_review"
            review={"id":digest(encode([i,"continuation"])),"settlement_id":i,"state":state,"recipient":o["to"],"output_asset":o["asset"],"output_raw":o["raw"],"output_event_index":o["index"],"candidate_forward_events":matching,"recipient_net_raw":str(net),"scope":"transaction-local candidates only; not promoted to next-hop provenance"}
            reviews.append(review)
        c.execute("INSERT OR REPLACE INTO swap_settlement VALUES(?,?,?,?)",(i,x["id"],z["status"],encode(record)));results.append(record)
    for z in reviews:c.execute("INSERT OR REPLACE INTO swap_continuation_review VALUES(?,?,?,?)",(z["id"],z["settlement_id"],z["state"],encode(z)))
    assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    info={"attempted":len(results),"statuses":dict(Counter(x["status"] for x in results)),"unique_output_events":len(seen),"unique_receipts":len(cache),"continuation_review":dict(Counter(x["state"] for x in reviews)),"incidents":len({x["row"] for x in results if x["status"]=="pool_input_output_matched"}),"synthetic_tests":"4/4","economic_promotions":0,"rpc_requests":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"swap-settlement.json",results);dump(a.out/"swap-continuation-review.json",reviews);dump(a.out/"swap-settlement-summary.json",info);print("SETTLEMENT "+encode(info));c.close()
if __name__=="__main__":main()
