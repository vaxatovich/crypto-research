"""Union raw-evidence checkpoints without replacing the economic ledger.

Only databases descended from the same canonical snapshot can be combined.
Recompute pending observations from the union, with no network requests.
"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,process

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--input",type=Path,action="append",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();c=connect(a.db)
    meta=dict(c.execute("SELECT key,value FROM meta"))
    baseline=list(c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash"))
    before=c.execute("SELECT count(*) FROM raw_blob").fetchone()[0]
    sources=[]
    c.execute("CREATE TABLE IF NOT EXISTS observation_history(id TEXT PRIMARY KEY,task_id TEXT NOT NULL,payload TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS checkpoint_import(sha TEXT PRIMARY KEY,payload TEXT NOT NULL)")
    for path in a.input:
        incoming=connect(path,True)
        other=dict(incoming.execute("SELECT key,value FROM meta"))
        assert all(meta[k]==other[k] for k in ("schema_version","snapshot_sha256","shards"))
        assert [tuple(x) for x in baseline]==[tuple(x) for x in incoming.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
        for table in ("raw_blob","raw_call"):
            data=[tuple(x) for x in incoming.execute("SELECT * FROM "+table)]
            columns=2 if table=="raw_blob" else 5
            c.executemany("INSERT OR IGNORE INTO "+table+" VALUES("+",".join("?"*columns)+")",data)
        if incoming.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observation_history'").fetchone():
            c.executemany("INSERT OR IGNORE INTO observation_history VALUES(?,?,?)",[tuple(x) for x in incoming.execute("SELECT * FROM observation_history")])
        # Preserve sibling observations as provenance, not authoritative status.
        for row in incoming.execute("SELECT task_id,payload FROM observation"):
            c.execute("INSERT OR IGNORE INTO observation_history VALUES(?,?,?)",(digest(row["task_id"]+row["payload"]),row["task_id"],row["payload"]))
        sha=digest(path.read_bytes());info={"file":str(path),"sha256":sha,"raw_blobs":incoming.execute("SELECT count(*) FROM raw_blob").fetchone()[0]}
        c.execute("INSERT OR IGNORE INTO checkpoint_import VALUES(?,?)",(sha,encode(info)));sources.append(info);incoming.close()
    # Re-evaluate all receipt observations, including those previously verified:
    # new raw evidence can introduce a conflict; no silent override allowed.
    results=[]
    for t in c.execute("SELECT * FROM task WHERE stage='decode_receipt' ORDER BY id").fetchall():
        result=process(c,t);results.append(result)
        old=c.execute("SELECT payload FROM observation WHERE task_id=?",(t["id"],)).fetchone()
        if old:
            s=old["payload"];c.execute("INSERT OR IGNORE INTO observation_history VALUES(?,?,?)",(digest(t["id"]+s),t["id"],s))
        c.execute("INSERT OR REPLACE INTO observation VALUES(?,?,?)",(t["id"],result["status"],encode(result)))
        c.execute("UPDATE task SET state=? WHERE id=?",(result["status"],t["id"]))
        c.execute("UPDATE task SET state=? WHERE row=? AND chain=? AND hash=? AND stage='acquire_or_review_evidence'",("verified" if result["status"]=="verified" else "pending",t["row"],t["chain"],t["hash"]))
    assert [tuple(x) for x in baseline]==[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    after=c.execute("SELECT count(*) FROM raw_blob").fetchone()[0]
    info={"transactions":len(baseline),"imports":sources,"raw_blobs_before":before,"raw_blobs_after":after,"added_unique_raw_blobs":after-before,"decode_statuses":dict(Counter(x["status"] for x in results)),"operations":dict(Counter(x["operation"] for x in results if x.get("operation"))),"economic_promotions":0,"rpc_requests":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"checkpoint-merge-summary.json",info);dump(a.out/"current-observations.json",results)
    print("CHECKPOINT_MERGE "+encode(info));c.close()
if __name__=="__main__":main()
