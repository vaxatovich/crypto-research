"""Second-level window execution from verified fully bounded first exits.
Group credits of one source lot at one recipient; no reset of horizon.
Maintain parent linkage and separate downstream metrics from root metrics.
"""
import argparse,json,time
from collections import Counter,defaultdict
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,identity
from collectors.hack_engine_windows import run,CONFIG
from collectors.hack_engine_frontier import annotate

def plan(c):
    tasks=[json.loads(r[0]) for r in c.execute("SELECT payload FROM downstream_task WHERE state IN ('pending_destination_review','incomplete') ORDER BY id")]
    groups=defaultdict(list);held=[];seen=set()
    parents={r["id"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM token_window WHERE status='reconciled'")}
    for t in tasks:
        p=parents[t["parent_window"]]
        assert (t["row"],t["chain"],t["asset"],t["end"])==(p["row"],p["chain"],p["asset"],p["end"])
        k=(t["chain"],t["anchor_hash"],t["anchor_index"])
        assert k not in seen,"same physical first-exit event occurs in multiple pending tasks"
        seen.add(k)
        if t["wallet"]==p["wallet"] or t["wallet"] in {a["src"] for a in p["anchors"]}:
            held.append({"task_id":t["id"],"reason":"ancestor_or_original_source"});continue
        if t["chain"] not in CONFIG or t["start"]>=t["end"]:
            held.append({"task_id":t["id"],"reason":"adapter_or_horizon"});continue
        groups[(t["parent_window"],t["chain"],t["wallet"],t["asset"])].append(t)
    jobs=[]
    # Hold potentially overlapping descendant lots rather than separately
    # attributing the same destination balance to two parents.
    counts=Counter((ch,w,a) for _,ch,w,a in groups)
    for (parent,ch,w,asset),ts in sorted(groups.items()):
        p=parents[parent]
        if counts[(ch,w,asset)]>1 or any(x["chain"]==ch and x["wallet"]==w and x["asset"]==asset and x["start"]<=p["end"] and min(t["start"] for t in ts)<=x["end"] for x in parents.values()):
            held.extend({"task_id":t["id"],"reason":"overlapping_destination_window"} for t in ts);continue
        anchors=[]
        for t in ts:
            e=c.execute("SELECT payload FROM token_window_event WHERE window_id=? AND hash=? AND log_index=?",(parent,t["anchor_hash"],t["anchor_index"])).fetchone()
            assert e is not None;e=json.loads(e[0])
            assert (e["src"],e["dst"],e["raw"],e["block"],e["timestamp"])==(p["wallet"],w,t["anchor_raw"],t["anchor_block"],t["start"])
            f=c.execute("SELECT payload FROM window_frontier WHERE window_id=? AND id=?",(parent,digest(encode([parent,e["hash"],e["index"]])))).fetchone()
            assert f is not None;f=json.loads(f[0])
            assert f["status"]=="fully_bounded_first_exit" and f["first_exit_lower_raw"]==e["raw"] and f["operation"]=="direct_erc20_transfer"
            anchors.append({**e,"asset":asset,"parent_frontier_id":f["id"],"receipt_refs":f["receipt_refs"]})
        anchors.sort(key=lambda e:(e["block"],e["index"]))
        job={"row":p["row"],"chain":ch,"wallet":w,"asset":asset,"anchors":anchors,
             "parent_window":parent,"root_window":parent,"depth":2,"event_budget":256,"task_ids":sorted(t["id"] for t in ts),
             "start":anchors[0]["timestamp"],"end":p["end"],
             "scope":"downstream same-asset lot; relative time from recipient credit, NOT additional root/incident metric"}
        assert 0<job["end"]-job["start"]<=259200
        job["id"]=digest(encode(["downstream",parent,ch,w,asset,[(e["hash"],e["index"]) for e in anchors]]))
        jobs.append(job)
    assert sum(len(j["task_ids"]) for j in jobs)+len(held)==len(tasks)
    return jobs,held

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--workers",type=int,default=3);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();c=connect(a.db)
    baseline=[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    jobs,held=plan(c);c.close()
    dump(a.out/"downstream-plan.json",{"jobs":jobs,"held":held});print("DOWNSTREAM_PLAN "+encode({"jobs":len(jobs),"tasks":sum(len(j["task_ids"]) for j in jobs),"held":len(held)}),flush=True)
    with ThreadPoolExecutor(max_workers=a.workers) as pool:results=list(pool.map(lambda s:run(s,a.db,a.out),jobs))
    c=connect(a.db)
    c.executescript("""CREATE TABLE IF NOT EXISTS downstream_window(id TEXT PRIMARY KEY,parent_window TEXT NOT NULL REFERENCES token_window(id),row TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS downstream_event(window_id TEXT NOT NULL REFERENCES downstream_window(id),hash TEXT NOT NULL,log_index INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(window_id,hash,log_index));""")
    for x in results:
        wid=x["id"];data=json.loads((a.out/"windows"/(wid+".json")).read_text())
        if x["status"]=="reconciled":
            es=data["events"];entries,(b,q,lo,hi)=annotate(es,{(e["hash"],e["index"]) for e in x["anchors"]},x["wallet"],int(x["opening_raw"]))
            assert (str(b),str(q),str(lo),str(hi))==(x["closing_raw"],x["anchor_raw"],x["metric"]["distinct_exit_lower_raw"],x["metric"]["distinct_exit_upper_raw"])
            x["event_provenance"]=entries
        c.execute("DELETE FROM downstream_event WHERE window_id=?",(wid,))
        c.execute("INSERT OR REPLACE INTO downstream_window VALUES(?,?,?,?,?)",(wid,x["parent_window"],x["row"],x["status"],encode(x)))
        for e in data["events"]:c.execute("INSERT INTO downstream_event VALUES(?,?,?,?)",(wid,e["hash"],e["index"],encode(e)))
        for tid in x["task_ids"]:c.execute("UPDATE downstream_task SET state=? WHERE id=?",(x["status"],tid))
    for x in held:c.execute("UPDATE downstream_task SET state=? WHERE id=?",("hold:"+x["reason"],x["task_id"]))
    for f in sorted((a.out/"raw").glob("*/*/*.json")):
        obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"]
        payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
        c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload))
        c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"downstream-engine/"+sha))
    assert baseline==[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    good=[x for x in results if x["status"]=="reconciled"]
    summary={"attempted_windows":len(results),"task_states":dict(Counter(r[0] for r in c.execute("SELECT state FROM downstream_task"))),"reconciled_windows":len(good),"incidents":len({x["row"] for x in good}),"reconciled_events":sum(x["events"] for x in good),"exit_events":sum(len(x["event_provenance"]) for x in good),"fully_bounded_exits":sum(int(e["raw"])==int(e["first_exit_lower_raw"]) for x in good for e in x["event_provenance"]),"root_metric_promotions":0,"economic_promotions":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"downstream-results.json",results);dump(a.out/"downstream-summary.json",summary)
    print("DOWNSTREAM_SUMMARY "+encode(summary));print("DOWNSTREAM_CASES "+encode([{k:x.get(k) for k in ("row","asset","status","events","error","anchor_raw","metric")} for x in results]));c.close()
if __name__=="__main__":main()
