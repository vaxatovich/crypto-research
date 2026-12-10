"""Verify exact historical candidates separately from the canonical ledger.
Preserve provider disagreement and scope conflict. No source-only role promotion.
"""
import argparse,json,re
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from collectors.hack_engine import connect,encode,dump

ROOT=Path("research/02-hack-flows/batch-input")
EVM={"ethereum":(1,["https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://gateway.tenderly.co/public/mainnet"]),"cronos":(25,["https://evm.cronos.org","https://cronos-evm-rpc.publicnode.com"])}
def get(url,body=None):
    req=Request(url,data=json.dumps(body).encode() if body else None,headers={"User-Agent":"historical-research/1.0","Content-Type":"application/json"})
    with urlopen(req,timeout=12) as r:return json.load(r)
def rpc(url,method,params):
    r=get(url,{"jsonrpc":"2.0","id":1,"method":method,"params":params})
    if r.get("error"):raise ValueError(str(r["error"])[:200])
    return r.get("result")
def evm(chain,h):
    chainid,urls=EVM[chain];checks=[]
    for url in urls:
        z={"provider":url}
        try:
            assert int(rpc(url,"eth_chainId",[]),16)==chainid
            t=rpc(url,"eth_getTransactionByHash",[h])
            r=rpc(url,"eth_getTransactionReceipt",[h])
            z.update(transaction=t,receipt=r)
            if not t or not r: z["status"]="not_found"
            else:
                b=rpc(url,"eth_getBlockByNumber",[r["blockNumber"],False])
                z["block"]=b
                assert t["hash"].lower()==r["transactionHash"].lower()==h.lower()
                assert t["blockHash"].lower()==r["blockHash"].lower()==b["hash"].lower()
                assert h.lower() in {x.lower() for x in b["transactions"]}
                z["date_utc"]=datetime.fromtimestamp(int(b["timestamp"],16),timezone.utc).date().isoformat()
                z["status"]="canonical_success" if int(r["status"],16)==1 else "canonical_failed"
        except Exception as e:z.update(status="unavailable_or_mismatch",error=str(e)[:250])
        checks.append(z)
    return checks
def multiversx(h):
    checks=[]
    for u in ["https://api.multiversx.com/transactions/"+h,"https://gateway.multiversx.com/transaction/"+h+"?withResults=true"]:
        z={"provider":u}
        try:
            raw=get(u);z["raw"]=raw
            t=raw.get("data",{}).get("transaction",raw)
            assert (t.get("txHash") or t.get("hash") or "").lower()==h
            assert t.get("status") in ("success","successful")
            z["status"]="indexed_success"
            if t.get("timestamp"):z["date_utc"]=datetime.fromtimestamp(int(t["timestamp"]),timezone.utc).date().isoformat()
        except Exception as e:z.update(status="unavailable_or_mismatch",error=str(e)[:250])
        checks.append(z)
    return checks
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    old=json.loads((ROOT/"missing-identifier-screen-dec10.json").read_text());new=json.loads((ROOT/"residual-scope-review-dec10.json").read_text())
    entries=old["entries"]+new["new_rows"];assert len({x["row"] for x in entries})==15
    entries.append(new["scope_conflict"])
    jobs={(x["row"],i["chain"],i["value"].lower()) for x in entries for i in x.get("identifiers",[]) if i["type"]=="tx"}
    assert all(re.fullmatch(r"(0x)?[0-9a-f]{64}",h) for _,_,h in jobs)
    def one(k):
        row,ch,h=k
        return {"row":row,"chain":ch,"hash":h,"checks":evm(ch,h) if ch in EVM else multiversx(h)}
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(one,sorted(jobs)))
    dump(a.out/"residual-candidate-rpc.json",results)
    c=connect(a.db)
    row="305";v=json.loads(c.execute("SELECT payload FROM incident WHERE row=?",(row,)).fetchone()[0])
    assert v["annual_inclusion"]=="include_final"
    prior=c.execute("SELECT payload FROM scope_decision WHERE row=?",(row,)).fetchone()
    assert prior
    hold={**new["scope_conflict"],"prior_payload":v.copy(),"prior_scope_decision":json.loads(prior[0]),"decision":"pending","review_status":"reopened_source_conflict"}
    c.execute("CREATE TABLE IF NOT EXISTS scope_revision_audit(row TEXT PRIMARY KEY,payload TEXT NOT NULL)")
    c.execute("INSERT INTO scope_revision_audit VALUES(?,?)",(row,encode(hold)))
    v["annual_inclusion"]="pending"
    c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row))
    c.execute("DELETE FROM scope_decision WHERE row=?",(row,))
    c.execute("INSERT OR REPLACE INTO scope_hold VALUES(?,?)",(row,encode(hold)))
    c.commit()
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not list(c.execute("PRAGMA foreign_key_check"))
    dump(a.out/"upcx-scope-revision.json",hold)
    print("RESIDUAL "+encode({"screened":15,"exact_tx_candidates":len(jobs),"results":[{"row":x["row"],"chain":x["chain"],"hash":x["hash"],"checks":[{k:z.get(k) for k in ("provider","status","date_utc","error")} for z in x["checks"]]} for x in results],"scope_reopened":1,"ledger_promotions":0}))
    c.close()
if __name__=="__main__":main()
