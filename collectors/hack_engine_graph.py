"""Deterministic event graph and strict ABI-compatible swap observations.

No inferred attribution, no pairwise UTXO or Solana flow assumptions,
no incident-level amounts from gross transfer sums.
"""
import argparse,csv,json,time
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm,EVM

V2="0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3="0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
ZERO="0x"+"0"*40
ABI={V2:("v2_compatible","https://github.com/Uniswap/v2-core/blob/master/contracts/UniswapV2Pair.sol"),V3:("v3_compatible","https://github.com/Uniswap/v3-core/blob/main/contracts/interfaces/pool/IUniswapV3PoolEvents.sol")}
SCHEMA="""
CREATE TABLE IF NOT EXISTS graph_event(id TEXT PRIMARY KEY,row TEXT NOT NULL,chain TEXT NOT NULL,hash TEXT NOT NULL,
  log_index INTEGER NOT NULL,asset TEXT NOT NULL,src TEXT NOT NULL,dst TEXT NOT NULL,raw TEXT NOT NULL,kind TEXT NOT NULL,
  timestamp INTEGER NOT NULL,evidence TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS graph_src ON graph_event(row,chain,asset,src,timestamp);
CREATE INDEX IF NOT EXISTS graph_dst ON graph_event(row,chain,asset,dst,timestamp);
CREATE TABLE IF NOT EXISTS operation_signal(id TEXT PRIMARY KEY,row TEXT NOT NULL,chain TEXT NOT NULL,hash TEXT NOT NULL,
  log_index INTEGER NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS graph_tx(row TEXT NOT NULL,chain TEXT NOT NULL,hash TEXT NOT NULL,status TEXT NOT NULL,
  payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash));
"""
def signed(x):return x-(1<<256) if x>=1<<255 else x
def swaps(r,events):
    """Match an isolated standard-shaped event to both exact pool net deltas.
    A factory/deployment proof is still required for a named protocol."""
    pools=defaultdict(list);net=defaultdict(Counter)
    for e in events:
        q=int(e["raw"]);net[e["from"]][e["asset"]]-=q;net[e["to"]][e["asset"]]+=q
    for l in r["logs"]:
        topics=l.get("topics",[])
        if topics and topics[0].lower() in ABI and not l.get("removed"):
            pools[l["address"].lower()].append(l)
    out=[]
    for pool,logs in pools.items():
        for l in logs:
            sig=l["topics"][0].lower();kind,source=ABI[sig]
            a={"pool":pool,"event_index":int(l["logIndex"],16),"kind":kind,"abi_reference":source,"status":"signal_only","reason":""}
            out.append(a)
            if len(logs)!=1:a["reason"]="multiple_swaps_same_pool_receipt";continue
            if len(l["topics"])!=3:a["reason"]="topic_count";continue
            s=l["data"][2:];n=4 if sig==V2 else 5
            if len(s)!=n*64:a["reason"]="data_length";continue
            try:v=[int(s[i:i+64],16) for i in range(0,len(s),64)]
            except ValueError:a["reason"]="invalid_data";continue
            if sig==V2:
                if sum(x>0 for x in v)!=2 or not ((v[0]>0 and v[3]>0) or (v[1]>0 and v[2]>0)):
                    a["reason"]="not_simple_two_asset_swap";continue
                d0,d1=v[0]-v[2],v[1]-v[3]
            else:d0,d1=signed(v[0]),signed(v[1])
            if d0*d1>=0:a["reason"]="not_opposing_asset_deltas";continue
            deltas={k:q for k,q in net[pool].items() if q}
            aa=[k for k,q in deltas.items() if q==d0];bb=[k for k,q in deltas.items() if q==d1]
            if len(deltas)!=2 or len(aa)!=1 or len(bb)!=1 or aa[0]==bb[0]:
                a["reason"]="pool_net_deltas_not_exact_unique";continue
            a.update(status="event_and_pool_deltas_matched",reason="",token0=aa[0],token1=bb[0],delta0_raw=str(d0),delta1_raw=str(d1),
                     input_asset=aa[0] if d0>0 else bb[0],input_raw=str(max(d0,d1)),output_asset=bb[0] if d0>0 else aa[0],output_raw=str(-min(d0,d1)),
                     qualification="ABI-compatible pool swap; factory identity and incident asset provenance open")
    return out
def selftest():
    a="0x"+"11"*20;b="0x"+"22"*20;pool="0x"+"33"*20;sender="0x"+"44"*20
    def word(x):return format(x%(1<<256),"064x")
    e=[{"asset":a,"from":sender,"to":pool,"raw":"100"},{"asset":b,"from":pool,"to":sender,"raw":"80"}]
    r={"logs":[{"address":pool,"topics":[V2,"0x"+"00"*32,"0x"+"00"*32],"data":"0x"+"".join(map(word,[100,0,0,80])),"logIndex":"0x3"}]}
    assert swaps(r,e)[0]["status"]=="event_and_pool_deltas_matched"
    assert swaps(r,e[:1])[0]["status"]=="signal_only"
    r["logs"].append(dict(r["logs"][0],logIndex="0x4"));assert all(x["status"]=="signal_only" for x in swaps(r,e))
    r["logs"]=[dict(r["logs"][0],topics=[V3,"0x"+"00"*32,"0x"+"00"*32],data="0x"+"".join(map(word,[100,-80,1,2,3])))]
    assert swaps(r,e)[0]["output_raw"]=="80"
    assert swaps(r,e+[{"asset":"0x"+"55"*20,"from":sender,"to":pool,"raw":"1"}])[0]["status"]=="signal_only"
    assert signed((1<<256)-1)==-1
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--rebuild",action="store_true");a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    selftest();start=time.perf_counter();c=connect(a.db);c.executescript(SCHEMA)
    if a.rebuild:
        for table in ("graph_event","operation_signal","graph_tx"):c.execute("DELETE FROM "+table)
    else:assert c.execute("SELECT count(*) FROM graph_event").fetchone()[0]==0,"graph already exists; pass --rebuild"
    baseline=[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    txs=list(c.execute("""SELECT t.row,t.chain,t.hash,t.status,t.payload,o.payload AS observation FROM tx t
      JOIN task q ON t.row=q.row AND t.chain=q.chain AND t.hash=q.hash
      JOIN observation o ON q.id=o.task_id WHERE q.stage='decode_receipt' AND o.status='verified'"""))
    stats=Counter();rows=set();swap_rows=set();swap_txs=set();signals=Counter();observations=[]
    for t in txs:
        ch,h,row=t["chain"],t["hash"],t["row"];o=json.loads(t["observation"])
        if ch not in EVM:
            # UTXO and balance deltas are hyperedges or account observations.
            # Never create arbitrary source-to-destination pairwise edges.
            c.execute("INSERT INTO graph_tx VALUES(?,?,?,?,?)",(row,ch,h,"non_evm_observation",encode(o)))
            stats["non_evm_observations"]+=1;continue
        data,status,refs=evm_receipt(c,ch,h);assert status=="verified"
        r,ts=data;d=decode_evm(ch,r);events=d["transfers"]
        assert events==o["transfers"]
        c.execute("INSERT INTO graph_tx VALUES(?,?,?,?,?)",(row,ch,h,"event_observation",encode({"execution_success":int(r["status"],16)==1,"operation":d["operation"],"evidence_sha256":refs})))
        stats["evm_receipts"]+=1
        for e in events:
            i=e["index"];f=e["from"];to=e["to"];kind="self_transfer" if f==to else "issuance" if f==ZERO else "burn" if to==ZERO else "token_transfer"
            vals=[row,ch,h,i,e["asset"],f,to,e["raw"],kind,ts,encode(refs)]
            c.execute("INSERT INTO graph_event VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(digest(encode([row,ch,h,i])),*vals))
            stats["events"]+=1;stats[kind]+=1;rows.add(row)
        if int(r["status"],16)!=1:continue
        for sig in swaps(r,events):
            vals=[row,ch,h,sig["event_index"],sig["kind"],sig["status"],encode(sig)]
            c.execute("INSERT INTO operation_signal VALUES(?,?,?,?,?,?,?,?)",(digest(encode([row,ch,h,sig["event_index"]])),*vals))
            signals[sig["kind"]+":"+sig["status"]]+=1
            if sig["status"]=="event_and_pool_deltas_matched":swap_rows.add(row);swap_txs.add((row,ch,h))
            observations.append({"row":row,"chain":ch,"hash":h,**sig})
        if d["operation"]=="dex_aggregator_swap":
            sig={k:v for k,v in d.items() if k!="transfers"};sig.update(kind="kyber_aggregator",status="registered_router_event_matched")
            i=sig["event_index"];vals=[row,ch,h,i,sig["kind"],sig["status"],encode(sig)]
            c.execute("INSERT INTO operation_signal VALUES(?,?,?,?,?,?,?,?)",(digest(encode([row,ch,h,i])),*vals))
            signals["kyber_aggregator:registered_router_event_matched"]+=1;swap_rows.add(row);swap_txs.add((row,ch,h))
            observations.append({"row":row,"chain":ch,"hash":h,**sig})
    # Confirm earlier audited Ostium observations remain exact. Other event
    # observations do not upgrade the manually reviewed economic ledger.
    old=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
    expected={x["hash"]:x for x in old["ostium_first_exit_tool_audit"]["checks"] if x["role"].startswith("dex_")}
    matched={x["hash"]:x for x in observations if x["row"]=="1077" and x["kind"]=="kyber_aggregator"}
    assert set(matched)==set(expected) and len(matched)==6
    assert all(matched[h]["input_raw"]==v["spent_usdc_raw"] and matched[h]["output_reported_raw"]==v["return_eth_raw"] for h,v in expected.items())
    assert baseline==[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    info={"graph":dict(stats),"incidents_with_event_graph":len(rows),"operation_signals":dict(signals),"matched_swap_transactions":len(swap_txs),"incidents_with_matched_swap_observations":len(swap_rows),"economic_promotions":0,"rpc_requests":0,"regression_ostium":"6/6","synthetic_tests":"6/6","seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"graph-summary.json",info);dump(a.out/"operation-signals.json",observations)
    with (a.out/"event-graph.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["id","row","chain","hash","log_index","asset","src","dst","raw","kind","timestamp","evidence"]);w.writerows(tuple(r) for r in c.execute("SELECT * FROM graph_event ORDER BY row,chain,timestamp,hash,log_index"))
    print("GRAPH "+encode(info));c.close()
if __name__=="__main__":main()
