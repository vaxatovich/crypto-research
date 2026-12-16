"""Versioned historical hack evidence store and deterministic batch processor.

Raw source archives are immutable; operation observations do not change
incident economic attribution. Run build, worker and merge, in that order.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

from collectors.hack_seed_inventory import COHORT, read_csv
from collectors.hack_priority_queue import key, MOVEMENT, EVM, make_queue

VERSION = "1"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SWAPPED = "0xd6d4f5681c246c9f42c203e287975af1601f8df8035a9251f79aab5c8f09e2f8"
KYBER_ROUTER = "0x6131b5fae19ea4f9d964eac0408e4408b66337b5"
NATIVE = "0x" + "ee"*20
ZERO = "0x" + "0"*40
# Explicit provenance for archive caches with no chain directory.
# The provider hostname alone is insufficient (e.g. Tenderly).
RAW_DEFAULT = {"48293552605":"ethereum", "48314230242":"ethereum",
               "48316967283":"arbitrum"}
REGISTRY = {("arbitrum", KYBER_ROUTER): {
    "name":"KyberSwap", "decoder":"kyber_swapped_v1",
    "source":"https://docs.kyberswap.com/developer-guide/aggregator-api/contracts"}}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE source_document(id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE incident(row TEXT PRIMARY KEY,year INTEGER NOT NULL,name TEXT NOT NULL,
    candidate_present INTEGER NOT NULL,identifier_missing INTEGER NOT NULL,payload TEXT NOT NULL);
CREATE TABLE tx(row TEXT NOT NULL REFERENCES incident(row),chain TEXT NOT NULL,
    hash TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash));
CREATE INDEX tx_lookup ON tx(chain,hash);
CREATE TABLE candidate(id TEXT PRIMARY KEY,row TEXT NOT NULL REFERENCES incident(row),
    kind TEXT NOT NULL,payload TEXT NOT NULL);
CREATE TABLE raw_blob(sha TEXT PRIMARY KEY,payload TEXT NOT NULL);
CREATE TABLE raw_call(chain TEXT NOT NULL,method TEXT NOT NULL,identity TEXT NOT NULL,
    sha TEXT NOT NULL REFERENCES raw_blob(sha),source TEXT NOT NULL,
    PRIMARY KEY(chain,method,identity,sha,source));
CREATE INDEX raw_lookup ON raw_call(chain,method,identity);
CREATE TABLE task(id TEXT PRIMARY KEY,row TEXT NOT NULL REFERENCES incident(row),
    chain TEXT NOT NULL,hash TEXT NOT NULL,stage TEXT NOT NULL,priority INTEGER NOT NULL,
    shard INTEGER NOT NULL,state TEXT NOT NULL);
CREATE TABLE observation(task_id TEXT PRIMARY KEY REFERENCES task(id),
    status TEXT NOT NULL,payload TEXT NOT NULL);
CREATE INDEX task_shard ON task(shard,state);
"""
def encode(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def digest(x):
    return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def dump(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2))
def read(p):
    return json.loads(p.read_text())
def connect(p,readonly=False):
    c=sqlite3.connect("file:"+str(p.resolve())+"?mode=ro",uri=True) if readonly else sqlite3.connect(p)
    c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON");return c
def add_task(c,row,chain,h,stage,priority,shards):
    i=digest(encode([row,chain,h,stage]))
    # An incident remains on a stable shard across stages.
    shard=int(digest(row)[:8],16)%shards
    c.execute("INSERT OR IGNORE INTO task VALUES(?,?,?,?,?,?,?,?)",
              (i,row,chain,h,stage,priority,shard,"pending"))
def raw_chain(run,path):
    parts=path.parts
    if len(parts)>1 and parts[0]=="raw" and parts[1] in EVM|{"solana","bitcoin","tron"}:return parts[1]
    return RAW_DEFAULT.get(run)
def identity(method,result,params):
    if method=="eth_getTransactionReceipt":return result["transactionHash"].lower()
    if method=="eth_getTransactionByHash":return result["hash"].lower()
    if method=="eth_getBlockByNumber":return result["hash"].lower()
    return digest(encode(params))
def ingest_raw(c,run,root):
    count=0;skipped=[]
    for p in sorted(root.glob("raw/**/*.json")):
        rel=p.relative_to(root);obj=read(p);chain=raw_chain(run,rel)
        method=obj.get("method")
        if not method and chain=="solana":method="getTransaction"
        if not chain or not method or "result" not in obj:
            skipped.append(str(rel));continue
        ident=identity(method,obj["result"],obj.get("params",[])) if method!="getTransaction" else p.stem
        payload=encode(obj);sha=digest(payload)
        c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload))
        c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(chain,method,ident,sha,run+"/"+str(rel)))
        count+=1
    return count,skipped
def build(args):
    start=time.perf_counter()
    d=read(args.snapshot);cohort={str(r["snapshot_row"]):r for r in read_csv(COHORT)}
    rows={key(t):t for t in d["transactions"]}
    assert len(rows)==len(d["transactions"]) and set(k[0] for k in rows)<=set(cohort)
    assert len(cohort)==d["summary"]["cohort"]
    assert Counter(t["status"] for t in rows.values())==Counter(d["summary"]["statuses"])
    assert sum(t["status"] in MOVEMENT for t in rows.values())==d["summary"]["movement_records"]
    assert not args.db.exists(),"refuse to overwrite an evidence store"
    args.db.parent.mkdir(parents=True,exist_ok=True)
    c=connect(args.db);c.executescript(SCHEMA)
    c.executemany("INSERT INTO meta VALUES(?,?)",[("schema_version",VERSION),("snapshot_sha256",digest(args.snapshot.read_bytes())),("shards",str(args.shards))])
    # Full source payloads retained, including prior evidence and metric details.
    c.execute("INSERT INTO source_document VALUES(?,?,?)",("canonical",digest(args.snapshot.read_bytes()),args.snapshot.read_text()))
    missing=set(map(str,d["remaining_rows"]));nocand=set(map(str,d["remaining_without_any_candidate"]))
    for row,r in cohort.items():
        c.execute("INSERT INTO incident VALUES(?,?,?,?,?,?)",(row,int(r["year"]),r["name"],int(row not in nocand),int(row in missing),encode(r)))
        add_task(c,row,"","","scope_review",2,args.shards)
        if row in nocand:add_task(c,row,"","","source_discovery",1,args.shards)
    for k,t in sorted(rows.items()):
        c.execute("INSERT INTO tx VALUES(?,?,?,?,?)",(*k,t["status"],encode(t)))
        add_task(c,*k,"decode_receipt",1 if t["status"] in {"role_unresolved","source_role_only"} else 2,args.shards)
    for kind in ("source_candidates","address_candidates","additional_unverified_leads"):
        for v in d.get(kind,[]):
            row=str(v.get("row"))
            if row not in cohort:continue
            c.execute("INSERT OR IGNORE INTO candidate VALUES(?,?,?,?)",(digest(encode([kind,v])),row,kind,encode(v)))
    ingested={};skipped=[]
    for runroot in sorted(args.archives.iterdir()):
        if not runroot.is_dir():continue
        run=runroot.name
        f=runroot/"result.json"
        if f.exists():
            c.execute("INSERT INTO source_document VALUES(?,?,?)",(run,digest(f.read_bytes()),f.read_text()))
        n,s=ingest_raw(c,run,runroot);ingested[run]=n;skipped.extend(run+"/"+v for v in s)
    # Cross-incident tx collisions are retained as holds, never silently merged.
    collisions=[dict(r) for r in c.execute("SELECT chain,hash,count(*) n FROM tx GROUP BY chain,hash HAVING count(*)>1")]
    c.commit()
    counts={t:c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("incident","tx","candidate","source_document","raw_blob","raw_call","task")}
    info={"counts":counts,"archives":ingested,"skipped_raw":skipped,"cross_incident_collisions":collisions,"snapshot_sha256":digest(args.snapshot.read_bytes()),"seconds":round(time.perf_counter()-start,3)}
    dump(args.out/"migration.json",info);print("MIGRATION "+encode(info));c.close()
def cached(c,chain,method,ident):
    return [(r["sha"],json.loads(r["payload"])["result"]) for r in c.execute(
        "SELECT DISTINCT b.sha,b.payload FROM raw_call r JOIN raw_blob b ON b.sha=r.sha WHERE chain=? AND method=? AND identity=? ORDER BY b.sha",(chain,method,ident))]
def evm_receipt(c,chain,h):
    records=cached(c,chain,"eth_getTransactionReceipt",h)
    if not records:return None,"raw_receipt_missing",[]
    # Provider extensions are not compared. Canonical fields and full log
    # identities must agree. Any conflicting semantics are held for review.
    def semantic(r):
        return {**{k:r.get(k) for k in ("transactionHash","blockHash","blockNumber","status","from","to")},
                "logs":[{k:l.get(k) for k in ("address","topics","data","logIndex","transactionHash","blockHash","removed")} for l in r["logs"]]}
    if len({encode(semantic(r)) for _,r in records})!=1:return None,"receipt_conflict",[s for s,_ in records]
    r=records[0][1]
    blocks=cached(c,chain,"eth_getBlockByNumber",r["blockHash"].lower())
    if not blocks:return None,"canonical_block_missing",[s for s,_ in records]
    if len({(b["number"],b["hash"],b["timestamp"]) for _,b in blocks})!=1:return None,"block_conflict",[s for s,_ in blocks]
    b=blocks[0][1]
    if r["transactionHash"].lower()!=h or r["blockHash"].lower()!=b["hash"].lower() or int(r["blockNumber"],16)!=int(b["number"],16):
        return None,"canonical_identity_mismatch",[]
    return (r,int(b["timestamp"],16)),"verified",[s for s,_ in records+blocks]
def decode_evm(chain,r):
    if int(r["status"],16)!=1:return {"operation":"failed_transaction","transfers":[]}
    events=[];net=defaultdict(Counter)
    for l in r["logs"]:
        ts=l.get("topics",[])
        if len(ts)!=3 or ts[0].lower()!=TRANSFER or l.get("removed"):continue
        if not re.fullmatch("0x[0-9a-fA-F]{64}",l["data"]):continue
        f,t=["0x"+x[-40:].lower() for x in ts[1:]];q=int(l["data"],16);asset=l["address"].lower()
        if not q:continue
        if l["transactionHash"].lower()!=r["transactionHash"].lower() or l["blockHash"].lower()!=r["blockHash"].lower():raise ValueError("log identity mismatch")
        events.append({"asset":asset,"from":f,"to":t,"raw":str(q),"index":int(l["logIndex"],16)})
        net[f][asset]-=q;net[t][asset]+=q
    assert len({e["index"] for e in events})==len(events)
    assert all(sum(v[a] for v in net.values())==0 for a in {e["asset"] for e in events})
    sender=r["from"].lower();target=(r.get("to") or "").lower()
    out={"operation":"token_transfer_events" if events else "other_or_native_trace_needed","transfers":events}
    if len(events)==1 and events[0]["from"]==sender and events[0]["asset"]==target:
        out["operation"]="direct_erc20_transfer"
    rule=REGISTRY.get((chain,target))
    if rule:
        logs=[l for l in r["logs"] if l["address"].lower()==target and l["topics"]==[SWAPPED] and not l.get("removed")]
        if len(logs)==1:
            s=logs[0]["data"][2:];vals=[s[i:i+64] for i in range(0,len(s),64)]
            if len(s)==384 and all(v[:24]=="0"*24 for v in vals[:4]):
                actor,src,dst,receiver=["0x"+v[-40:].lower() for v in vals[:4]]
                spent,returned=[int(v,16) for v in vals[4:]]
                if actor==sender==receiver and spent>0 and returned>0 and net[actor][src]==-spent:
                    out.update(operation="dex_aggregator_swap",tool=rule["name"],source=rule["source"],input_asset=src,input_raw=str(spent),output_asset=dst,output_reported_raw=str(returned),output_verification="contract_event_only_native_trace_required" if dst==NATIVE else "token_net_delta_matched" if net[receiver][dst]==returned else "contract_event_only",event_index=int(logs[0]["logIndex"],16))
    return out
def process(c,t):
    a={"id":t["id"],"row":t["row"],"chain":t["chain"],"hash":t["hash"],"stage":t["stage"]}
    if t["stage"]!="decode_receipt":
        a.update(status="manual_review_required");return a
    if t["chain"] not in EVM:
        a.update(status="adapter_pending");return a
    try:
        data,status,refs=evm_receipt(c,t["chain"],t["hash"])
        a.update(status=status,evidence_sha256=refs)
        if data:
            r,ts=data;a.update(timestamp=ts,**decode_evm(t["chain"],r))
    except Exception as e:a.update(status="decode_error",error=type(e).__name__+": "+str(e)[:200])
    return a
def worker(args):
    start=time.perf_counter();c=connect(args.db,True)
    tasks=list(c.execute("SELECT * FROM task WHERE shard=? ORDER BY priority,id",(args.shard,)))
    results=[process(c,t) for t in tasks]
    info={"shard":args.shard,"snapshot":c.execute("SELECT value FROM meta WHERE key='snapshot_sha256'").fetchone()[0],"results":results,"seconds":round(time.perf_counter()-start,4)}
    dump(args.out/f"shard-{args.shard}.json",info)
    print("SHARD "+encode({"shard":args.shard,"tasks":len(tasks),"seconds":info["seconds"],"statuses":dict(Counter(r["status"] for r in results))}));c.close()
def merge(args):
    start=time.perf_counter();c=connect(args.db)
    snap=c.execute("SELECT value FROM meta WHERE key='snapshot_sha256'").fetchone()[0]
    shards=int(c.execute("SELECT value FROM meta WHERE key='shards'").fetchone()[0])
    results=[];seen=set();runtime=0
    for shard in range(shards):
        paths=list(args.results.rglob(f"shard-{shard}.json"));assert len(paths)==1
        v=read(paths[0]);assert v["shard"]==shard and v["snapshot"]==snap
        expected={r["id"] for r in c.execute("SELECT id FROM task WHERE shard=?",(shard,))}
        assert {r["id"] for r in v["results"]}==expected and len(v["results"])==len(expected)
        assert not seen&expected;seen|=expected;runtime+=v["seconds"];results+=v["results"]
    assert len(results)==c.execute("SELECT count(*) FROM task").fetchone()[0]
    for a in results:
        c.execute("INSERT INTO observation VALUES(?,?,?)",(a["id"],a["status"],encode(a)))
        c.execute("UPDATE task SET state=? WHERE id=?",(a["status"],a["id"]))
    d=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
    # Regression test against independent reviewed Ostium first exits; no
    # incident-specific classification rules in the batch worker.
    expected={a["hash"]:a for a in d["ostium_first_exit_tool_audit"]["checks"]}
    actual={a["hash"]:a for a in results if a["row"]=="1077" and a["hash"] in expected}
    assert len(actual)==len(expected)==7
    for h,a in expected.items():
        b=actual[h];assert b["status"]=="verified"
        if a["role"].startswith("dex_"):
            assert b["operation"]=="dex_aggregator_swap" and b["input_raw"]==a["spent_usdc_raw"] and b["output_reported_raw"]==a["return_eth_raw"]
        else:assert b["operation"]=="direct_erc20_transfer"
    counts=Counter(a["status"] for a in results if a["stage"]=="decode_receipt")
    operations=Counter(a["operation"] for a in results if a["status"]=="verified" and "operation" in a)
    # Generate pending evidence tasks from actual failures, not assumed closure.
    for a in results:
        if a["stage"]=="decode_receipt" and a["status"]!="verified":
            add_task(c,a["row"],a["chain"],a["hash"],"acquire_or_review_evidence",1,shards)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not list(c.execute("PRAGMA foreign_key_check"))
    rows={key(t):t for t in d["transactions"]};cohort={r["row"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM incident")}
    assert c.execute("SELECT count(*) FROM tx").fetchone()[0]==len(rows)
    assert Counter(r["status"] for r in c.execute("SELECT status FROM tx"))==Counter(t["status"] for t in rows.values())
    info={"incidents":len(cohort),"transactions":len(rows),"movement_records":sum(t["status"] in MOVEMENT for t in rows.values()),"decoded_receipt_status":dict(counts),"operation_observations":dict(operations),"regression_ostium":"7/7","task_results":len(results),"pending_evidence_tasks":c.execute("SELECT count(*) FROM task WHERE state='pending'").fetchone()[0],"worker_compute_seconds_total":round(runtime,4),"merge_seconds":round(time.perf_counter()-start,4),"economic_promotions":0,"rpc_requests":0}
    dump(args.out/"engine-summary.json",info);dump(args.out/"observations.json",results)
    with (args.out/"task-queue.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["id","row","chain","hash","stage","priority","shard","state"])
        w.writerows(tuple(r) for r in c.execute("SELECT * FROM task ORDER BY priority,row,id"))
    print("ENGINE_SUMMARY "+encode(info));c.close()
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["build","worker","merge"]);p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--snapshot",type=Path);p.add_argument("--archives",type=Path);p.add_argument("--results",type=Path);p.add_argument("--shards",type=int,default=4);p.add_argument("--shard",type=int)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    {"build":build,"worker":worker,"merge":merge}[a.mode](a)
if __name__=="__main__":main()
