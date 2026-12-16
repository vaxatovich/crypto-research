"""Exact integer bounds for first exit of reviewed token proceeds.

A credit is new proceeds only when expressly identified. Other credits,
including returned funds, cannot increase the first-exit denominator.
This computes bounds at an address, not cross-chain ownership or full paths.
"""
import argparse,json,time
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,dump,encode
from collectors.hack_branch_metric_audit import events
from collectors.hack_balance_attribution import exact
from collectors.hack_seed_inventory import R,read_csv
from onchain.rpc import CachedRPC

def first_exit_bounds(entries,opening,total):
    """entries: sorted (block, index, delta, is_new_proceeds).
    A tx-net credit is allowed only after explicit atomic net accounting.
    """
    assert opening>=0 and total>0
    assert entries==sorted(entries,key=lambda e:e[:2])
    assert len({e[:2] for e in entries})==len(entries)
    b=opening;c=lo=hi=0;cross={};start=None;end=None
    targets={"first":1,**{"t"+str(p):(total*p+99)//100 for p in (70,80,90,100)}}
    for block,index,delta,new in entries:
        b+=delta;assert b>=0,"negative balance"
        if new:
            assert delta>0
            if start is None:start=block
            c+=delta;assert c<=total
        elif delta<0:
            # At least C-B units have already exited. At most the previous
            # possible exits plus the current debit have ever exited.
            lo=max(lo,c-b)
            hi=min(c,hi-delta)
            assert 0<=lo<=hi<=c
            for label,q in targets.items():
                if hi>=q:cross.setdefault(label,{}).setdefault("possible_block",block)
                if lo>=q:cross.setdefault(label,{}).setdefault("guaranteed_block",block)
        end=block
    assert start is not None and c==total
    assert 0<=lo<=hi<=total
    return {"anchor_block":start,"last_event_block":end,"closing_raw":str(b),
            "distinct_exit_lower_raw":str(lo),"distinct_exit_upper_raw":str(hi),"crossings":cross}
def timed(m,bt,expected_start,observed_seconds):
    t0=bt(m["anchor_block"]);assert t0==expected_start
    assert 0<=observed_seconds<=259200
    for label in ("first","t70","t80","t90","t100"):
        a=m["crossings"].setdefault(label,{})
        p,g=a.get("possible_block"),a.get("guaranteed_block")
        if p is not None:a["earliest_seconds"]=bt(p)-t0
        if g is not None:a["latest_seconds"]=bt(g)-t0
        assert all(0<=a[k]<=observed_seconds for k in ("earliest_seconds","latest_seconds") if k in a)
        if g is not None:assert p is not None and p<=g and a["earliest_seconds"]<=a["latest_seconds"]
        a["status"]="right_censored" if p is None else "crossing_not_proven" if g is None else "same_block" if p==g==m["anchor_block"] else "block_timestamp_exact" if p==g else "interval"
    return m
def selftest():
    # Unrelated opening, followed by an exit that could consume either pool.
    z=first_exit_bounds([(1,0,10,True),(2,0,-3,False)],5,10);assert (z["distinct_exit_lower_raw"],z["distinct_exit_upper_raw"])==("0","3")
    # Returned funds cannot inflate the denominator or force a second first exit.
    z=first_exit_bounds([(1,0,10,True),(2,0,-10,False),(3,0,10,False),(4,0,-10,False)],0,10);assert (z["distinct_exit_lower_raw"],z["distinct_exit_upper_raw"])==("10","10") and z["crossings"]["t100"]["guaranteed_block"]==2
    # Interleaved new credits and exits, as in Ostium.
    z=first_exit_bounds([(1,0,4,True),(2,0,-4,False),(3,0,6,True),(4,0,-6,False)],0,10);assert z["crossings"]["first"]["possible_block"]==2 and z["crossings"]["t80"]["guaranteed_block"]==4
    # No exit: right censored rather than zero.
    z=first_exit_bounds([(1,0,10,True)],0,10);assert not z["crossings"]
    # Previously exited amount must never decrease after a new unrelated credit.
    z=first_exit_bounds([(1,0,10,True),(2,0,-8,False),(3,0,100,False),(4,0,-1,False)],0,10);assert z["distinct_exit_lower_raw"]=="8" and z["distinct_exit_upper_raw"]=="9"
    # A missing anchor is a hard failure.
    try:first_exit_bounds([(1,0,5,True)],0,10)
    except AssertionError:pass
    else:raise AssertionError("accepted missing proceeds")
def block_index(c):
    idx=defaultdict(set)
    for v in c.execute("SELECT DISTINCT chain,payload FROM raw_call JOIN raw_blob USING(sha) WHERE method='eth_getBlockByNumber'"):
        b=json.loads(v["payload"])["result"];idx[(v["chain"],exact(b["number"]))].add((b["hash"].lower(),exact(b["timestamp"])))
    return idx
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--ostium-events",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    selftest();start=time.perf_counter();c=connect(a.db)
    d=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
    baseline=[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    idx=block_index(c);rpc=CachedRPC(["https://gateway.tenderly.co/public/mainnet","https://ethereum-rpc.publicnode.com","https://eth.drpc.org"],1,a.out/"raw",timeout=6)
    calls=set();used_cache=set();fetched={}
    def bt(chain,n,stamps):
        values=idx.get((chain,n),set());assert len(values)<=1,"conflicting cached canonical blocks"
        if values:t=next(iter(values))[1];used_cache.add((chain,n))
        elif n in stamps:t=stamps[n];used_cache.add((chain,n))
        elif (chain,n) in fetched:t=fetched[(chain,n)]
        else:
            assert chain=="ethereum";t=exact(rpc.block(n)["timestamp"]);calls.add((chain,n));fetched[(chain,n)]=t
        if n in stamps:assert t==stamps[n]
        return t
    recs={r["branch"]:r for r in read_csv(R/"final-audit/reconciled-72h-balances.csv")}
    results=[];files={}
    for old in d["branch_metric_audit"]["windows"]:
        if old["metric_status"]!="branch_only":continue
        name=old["branch"];rec=recs[name];src=old["source"];a0={"branch":name,"row":old["row"],"scope":old["scope"]}
        try:
            if src not in files:files[src]=json.loads((R/src).read_text())
            v=files[src];ws=v if isinstance(v,list) else v.get("windows",[v.get("window")])
            w=next(w for w in ws if w and w["name"]==name)
            if "token" not in w:w={**w,"token":rec["asset"].lower()}
            seq,stamps=events(w);wallet=w["address"].lower();opening=exact(w["balances"][str(exact(w["first_block"])-1)])
            closing=exact(w["balances"][str(exact(w["last_block"]))])
            anchors=set(old["anchor_hashes"].split("|"));entries=[];seen=set()
            for h,i,b,f,t,q in seq:
                if f==t or q==0:continue
                delta=q if t==wallet else -q
                new=h in anchors and delta>0
                if new:seen.add(h)
                entries.append((b,i,delta,new))
            assert seen==anchors
            m=first_exit_bounds(entries,opening,exact(old["anchor_raw"]))
            assert exact(m["closing_raw"])==closing
            m=timed(m,lambda n:bt("ethereum",n,stamps),old["anchor_timestamp"],old["observed_seconds"])
            diffs={}
            for label,z in m["crossings"].items():
                for k in ("status","earliest_seconds","latest_seconds"):
                    prev=old.get(label+"_"+k);now=z.get(k)
                    if prev!=now:diffs[label+"_"+k]={"prior":prev,"new":now}
            for k in ("distinct_exit_lower_raw","distinct_exit_upper_raw"):
                if m[k]!=str(old[k]):diffs[k]={"prior":old[k],"new":m[k]}
            a0.update(status="matched" if not diffs else "review_difference",differences=diffs,metric=m)
        except Exception as e:a0.update(status="blocked",error=type(e).__name__+": "+str(e)[:300])
        results.append(a0)
    import csv
    old=d["ostium_sequential_metrics"];w=d["ostium_72h_window"];wallet="0x321df194646029e7a6193ea05573d4b9c398bfd9"
    anchor={x["hash"]:int(x["beneficiary_usdc_net_raw"]) for x in d["ostium_poly_furu_team_checks"] if x["row"]=="1077"}
    seq=list(csv.DictReader(a.ostium_events.open(encoding="utf-8-sig")));assert len(seq)==w["events"]
    groups={};stamps={}
    for e in seq:
        groups.setdefault(e["hash"],[]).append(e);b=int(e["block"]);t=int(e["timestamp"])
        assert b not in stamps or stamps[b]==t;stamps[b]=t
    entries=[];seen=set()
    for h,es in groups.items():
        delta=sum(int(e["raw"])*((e["to"]==wallet)-(e["from"]==wallet)) for e in es)
        if h in anchor:assert delta==anchor[h];seen.add(h)
        if delta:entries.append((int(es[0]["block"]),int(es[0]["index"]),delta,h in anchor))
    assert seen==set(anchor)
    m=first_exit_bounds(entries,int(w["opening_raw"]),sum(anchor.values()))
    assert m["closing_raw"]==w["closing_raw"]
    timed(m,lambda n:bt("arbitrum",n,stamps),w["start"],w["end"]-w["start"])
    assert m["distinct_exit_lower_raw"]==m["distinct_exit_upper_raw"]==old["distinct_exit_raw"]
    for label,z in m["crossings"].items():
        assert all(z[k]==old["metrics"][label][k] for k in ("status","earliest_seconds","latest_seconds"))
    results.append({"branch":"ostium_sequential","row":"1077","scope":old["scope"],"status":"matched","metric":m,"differences":{}})
    assert len(results)==16
    assert baseline==[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.execute("CREATE TABLE IF NOT EXISTS metric_regression(branch TEXT PRIMARY KEY,row TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL)")
    for r in results:c.execute("INSERT OR REPLACE INTO metric_regression VALUES(?,?,?,?)",(r["branch"],r["row"],r["status"],encode(r)))
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    info={"branches":len(results),"status":dict(Counter(r["status"] for r in results)),"synthetic_tests":"6/6","unique_cached_block_times":len(used_cache),"additional_block_requests":len(calls),"new_metric_eligibility":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"metric-regression.json",results);dump(a.out/"metric-engine-summary.json",info);print("METRICS "+encode(info));print("DIFFERENCES "+encode([{"branch":r["branch"],"status":r["status"],"error":r.get("error"),"differences":r.get("differences")} for r in results if r["status"]!="matched"]));c.close()
if __name__=="__main__":main()
