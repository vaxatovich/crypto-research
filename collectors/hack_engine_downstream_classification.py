"""Batch classification of bounded downstream exits, without attributing pool outputs
or inventing recipient ownership. Persist exact evidence and explicit holds."""
import argparse,json,time
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm
from collectors.hack_engine_graph import swaps
from collectors.hack_engine_windows import parse_log,WETH,WITHDRAWAL,ZERO

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();c=connect(a.db)
    baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.executescript("""CREATE TABLE IF NOT EXISTS downstream_classification(id TEXT PRIMARY KEY,window_id TEXT NOT NULL REFERENCES downstream_window(id),category TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS third_level_candidate(id TEXT PRIMARY KEY,window_id TEXT NOT NULL REFERENCES downstream_window(id),state TEXT NOT NULL,payload TEXT NOT NULL);""")
    parents={r["id"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM token_window WHERE status='reconciled'")}
    children={r["id"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM downstream_window WHERE status='reconciled'")}
    seen=set();cache={};results=[];candidates=[]
    for wid,w in children.items():
        root=parents[w["parent_window"]];assert w["end"]==root["end"]
        chain=w["chain"];wallet=w["wallet"];asset=w["asset"]
        for e in w["event_provenance"]:
            physical=(chain,e["hash"],e["index"]);assert physical not in seen;seen.add(physical)
            q=int(e["raw"]);assert q>0 and int(e["first_exit_lower_raw"])==int(e["first_exit_upper_raw"])==q
            assert e["src"]==wallet
            k=(chain,e["hash"])
            if k not in cache:
                data,status,refs=evm_receipt(c,*k);assert status=="verified"
                r,ts=data;assert int(r["status"],16)==1
                d=decode_evm(chain,r);signals=swaps(r,d["transfers"])
                cache[k]=(r,ts,refs,d,signals)
            r,ts,refs,d,signals=cache[k]
            assert ts==e["timestamp"] and int(r["blockNumber"],16)==e["block"]
            logs=[l for l in r["logs"] if int(l["logIndex"],16)==e["index"]]
            assert len(logs)==1
            ev=parse_log(logs[0],asset,chain=="ethereum" and asset==WETH)
            assert all(ev[z]==e[z] for z in ("hash","index","block","src","dst","raw"))
            kind=ev["kind"];category="unclassified_complex_transfer";matched=[]
            if kind=="unwrap_weth":
                category="weth_to_eth_conversion"
            elif ev["dst"]==ZERO:
                category="token_burn"
            elif d["operation"]=="direct_erc20_transfer":
                category="direct_token_transfer"
            else:
                matched=[s for s in signals if s["status"]=="event_and_pool_deltas_matched" and s["pool"]==e["dst"] and s["input_asset"]==asset and int(s["input_raw"])==q]
                # The transfer must equal the pool input, not just co-occur
                # with an unrelated swap elsewhere in the receipt.
                if len(matched)==1:category="pool_swap_input_matched"
                elif d["operation"]=="dex_aggregator_swap" and r["from"].lower()==wallet and d["input_asset"]==asset and int(d["input_raw"])==q:
                    category="registered_aggregator_input_matched"
                elif any(s["status"]=="event_and_pool_deltas_matched" for s in signals):
                    category="complex_transfer_with_swap_signal"
            i=digest(encode([wid,e["hash"],e["index"]]))
            v={"id":i,"window_id":wid,"root_window":w["parent_window"],"row":w["row"],"chain":chain,"asset":asset,"event":e,"category":category,"receipt_refs":refs,"matched_pool_signals":matched,"other_swap_signals":len(signals),"scope":"bounded input movement only; pool output recipient and protocol identity not inferred"}
            results.append(v);c.execute("INSERT OR REPLACE INTO downstream_classification VALUES(?,?,?,?)",(i,wid,category,encode(v)))
            if category!="direct_token_transfer":continue
            dst=e["dst"];reason=None
            if dst in {wallet,root["wallet"],ZERO}|{x["src"] for x in root["anchors"]}:reason="ancestor_or_burn"
            elif ts>=root["end"]:reason="horizon_exhausted"
            elif any(x["chain"]==chain and x["asset"]==asset and x["wallet"]==dst and x["start"]<=root["end"] and ts<=x["end"] for x in list(parents.values())+list(children.values())):reason="overlapping_existing_window"
            t={"id":i,"window_id":wid,"root_window":w["parent_window"],"row":w["row"],"chain":chain,"wallet":dst,"asset":asset,"anchor":{**ev,"timestamp":ts},"end":root["end"],"state":"hold:"+reason if reason else "pending_grouped_window","scope":"third-level candidate, not verified recipient ownership"}
            candidates.append(t)
    # Group multiple same-parent same-asset credits; hold cross-parent
    # overlap rather than double claim an undifferentiated balance.
    groups=defaultdict(set)
    for t in candidates:
        if t["state"]=="pending_grouped_window":groups[(t["chain"],t["wallet"],t["asset"])].add(t["window_id"])
    for t in candidates:
        if t["state"]=="pending_grouped_window" and len(groups[(t["chain"],t["wallet"],t["asset"])])>1:t["state"]="hold:cross_parent_overlap"
        c.execute("INSERT OR REPLACE INTO third_level_candidate VALUES(?,?,?,?)",(t["id"],t["window_id"],t["state"],encode(t)))
    assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    assert len(seen)==len(results)==297
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    info={"events":len(results),"unique_receipts":len(cache),"categories":dict(Counter(x["category"] for x in results)),"by_incident":{r:dict(Counter(x["category"] for x in results if x["row"]==r)) for r in sorted({x["row"] for x in results})},"third_level_states":dict(Counter(t["state"] for t in candidates)),"third_level_groups":len({(t["window_id"],t["chain"],t["wallet"],t["asset"]) for t in candidates if t["state"]=="pending_grouped_window"}),"rpc_requests":0,"economic_promotions":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"downstream-classification.json",results);dump(a.out/"third-level-candidates.json",candidates);dump(a.out/"downstream-classification-summary.json",info)
    print("CLASSIFICATION "+encode(info));c.close()
if __name__=="__main__":main()
