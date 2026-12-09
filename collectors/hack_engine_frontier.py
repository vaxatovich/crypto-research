"""Conservative frontier from verified token windows.

First-exit provenance is bounded at event level. A downstream lot may be
queued only for a fully attributed event and simple direct transfer, within
the original observation horizon. Contract/ownership classification is open.
"""
import argparse,json,time
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm

def annotate(seq,anchors,wallet,opening):
    b=opening;c=lo=hi=0;rows=[]
    assert len({(e["hash"],e["index"]) for e in seq})==len(seq)
    assert seq==sorted(seq,key=lambda e:(e["block"],e["index"]))
    for e in seq:
        q=int(e["raw"]);k=(e["hash"],e["index"])
        if e["src"]==e["dst"] or q==0:continue
        if e["dst"]==wallet:
            b+=q
            if k in anchors:c+=q
        elif e["src"]==wallet:
            assert q<=b
            # All unexited proceeds are still held; opening, other credits
            # and previously exited/re-entered units cannot be fresh exits.
            min_unexited=max(0,c-hi);max_unexited=c-lo
            lower=max(0,q-(b-min_unexited))
            upper=min(q,max_unexited)
            assert 0<=lower<=upper<=q
            before=b;b-=q
            lo=max(lo,c-b);hi=min(c,hi+q)
            assert 0<=lo<=hi<=c
            rows.append({**e,"balance_before_raw":str(before),"first_exit_lower_raw":str(lower),"first_exit_upper_raw":str(upper),"cumulative_lower_raw":str(lo),"cumulative_upper_raw":str(hi)})
        else:raise ValueError("unscoped event")
    assert set(anchors)<={(e["hash"],e["index"]) for e in seq if e["dst"]==wallet}
    return rows,(b,c,lo,hi)

def selftest():
    def ev(n,f,t,q):return {"hash":str(n),"index":0,"block":n,"src":f,"dst":t,"raw":str(q)}
    s=[ev(1,"source","w",10),ev(2,"w","a",3),ev(3,"w","b",12)]
    r,x=annotate(s,{("1",0)},"w",5);assert [v["first_exit_lower_raw"] for v in r]==["0","7"] and x==(0,10,10,10)
    s=[ev(1,"source","w",10),ev(2,"w","a",10),ev(3,"a","w",10),ev(4,"w","b",10)]
    r,x=annotate(s,{("1",0)},"w",0);assert [v["first_exit_upper_raw"] for v in r]==["10","0"] and x==(0,10,10,10)
    s=[ev(1,"source","w",4),ev(2,"w","a",4),ev(3,"source","w",6),ev(4,"w","b",6)]
    r,x=annotate(s,{("1",0),("3",0)},"w",0);assert [v["first_exit_lower_raw"] for v in r]==["4","6"]
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    selftest();start=time.perf_counter();c=connect(a.db)
    c.executescript("""CREATE TABLE IF NOT EXISTS window_frontier(id TEXT PRIMARY KEY,window_id TEXT NOT NULL REFERENCES token_window(id),status TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS downstream_task(id TEXT PRIMARY KEY,window_id TEXT NOT NULL REFERENCES token_window(id),state TEXT NOT NULL,payload TEXT NOT NULL);""")
    results=[];tasks=[];blocked=[]
    for w in c.execute("SELECT * FROM token_window WHERE status='reconciled'").fetchall():
        v=json.loads(w["payload"]);wid=w["id"];ch=v["chain"];wallet=v["wallet"];asset=v["asset"]
        seq=[json.loads(e[0]) for e in c.execute("SELECT payload FROM token_window_event WHERE window_id=?",(wid,))]
        seq.sort(key=lambda e:(e["block"],e["index"]))
        anchors={(e["hash"],e["index"]) for e in v["anchors"]}
        es,(closing,credited,lo,hi)=annotate(seq,anchors,wallet,int(v["opening_raw"]))
        assert str(closing)==v["closing_raw"] and str(credited)==v["anchor_raw"]
        assert str(lo)==v["metric"]["distinct_exit_lower_raw"] and str(hi)==v["metric"]["distinct_exit_upper_raw"]
        for e in es:
            q=int(e["raw"]);low=int(e["first_exit_lower_raw"]);high=int(e["first_exit_upper_raw"])
            info={"window_id":wid,"row":v["row"],"chain":ch,"asset":asset,"source_wallet":wallet,"end":v["end"],**e}
            data,status,refs=evm_receipt(c,ch,e["hash"])
            op=None
            if status=="verified":
                r,ts=data;op=decode_evm(ch,r)
                info.update(receipt_status=status,operation=op["operation"],tool=op.get("tool"),receipt_refs=refs)
            else:info.update(receipt_status=status)
            info["status"]="no_possible_fresh_exit" if high==0 else "provenance_interval" if low!=q else "fully_bounded_first_exit"
            i=digest(encode([wid,e["hash"],e["index"]]));info["id"]=i
            c.execute("INSERT OR REPLACE INTO window_frontier VALUES(?,?,?,?)",(i,wid,info["status"],encode(info)))
            results.append(info)
            reason=None
            if low!=q:reason="not_exact_full_first_exit"
            elif not op or op["operation"]!="direct_erc20_transfer":reason="not_simple_direct_erc20_transfer"
            elif e["dst"] in {a["src"] for a in v["anchors"]}|{wallet,"0x"+"0"*40}:reason="return_or_burn_or_loop"
            elif e["timestamp"]>=v["end"]:reason="horizon_exhausted"
            if reason:blocked.append({"id":i,"reason":reason});continue
            # A new balance-window task, not a verified destination owner.
            t={"parent_window":wid,"row":v["row"],"chain":ch,"wallet":e["dst"],"asset":asset,"anchor_hash":e["hash"],"anchor_index":e["index"],"anchor_raw":e["raw"],"anchor_block":e["block"],"start":e["timestamp"],"end":v["end"],"state":"pending_destination_review","scope":"same-asset direct first exit; recipient contract/ownership open; no horizon reset"}
            k=digest(encode([wid,e["hash"],e["index"],e["dst"]]));t["id"]=k
            c.execute("INSERT OR IGNORE INTO downstream_task VALUES(?,?,?,?)",(k,wid,t["state"],encode(t)));tasks.append(t)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    stats={"windows":c.execute("SELECT count(*) FROM token_window WHERE status='reconciled'").fetchone()[0],"exit_events":len(results),"first_exit_statuses":dict(Counter(x["status"] for x in results)),"direct_downstream_tasks":len(tasks),"hold_reasons":dict(Counter(x["reason"] for x in blocked)),"economic_promotions":0,"rpc_requests":0,"synthetic_tests":"3/3","seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"frontier-summary.json",stats);dump(a.out/"frontier.json",results);dump(a.out/"downstream-tasks.json",tasks);dump(a.out/"frontier-holds.json",blocked)
    print("FRONTIER "+encode(stats));c.close()
if __name__=="__main__":main()
