"""Bounded offline review: resolve provable nonmovement and reconcile legacy seeds.
No recipient investigation, new chain queries, or positive tool attribution.
"""
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,cached,EVM
from collectors.hack_engine_closeout import units
from collectors.hack_seed_inventory import build as inventory

APPROVAL="0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"
STANDARD={("ethereum","0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),("ethereum","0xdac17f958d2ee523a2206206994597c13d831ec7"),("ethereum","0x6b175474e89094c44da98b954eedeac495271d0f"),("ethereum","0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2")}
def nonmovement(c,t):
    ch,h=t["chain"],t["hash"]
    if ch not in EVM:return None
    data,status,refs=evm_receipt(c,ch,h)
    if status!="verified":return None
    r,ts=data
    if int(r["status"],16)==0:
        assert not r["logs"]
        return {"role":"reverted_execution","timestamp":ts,"receipt_refs":refs,"qualification":"Failed EVM execution reverts state changes; gas fees excluded from proceeds movement. No actor or intent inferred."}
    target=(r.get("to") or "").lower()
    if (ch,target) not in STANDARD or len(r["logs"])!=1:return None
    l=r["logs"][0];topics=l["topics"]
    if l["address"].lower()!=target or len(topics)!=3 or topics[0].lower()!=APPROVAL or l.get("removed"):return None
    txs=cached(c,ch,"eth_getTransactionByHash",h)
    if not txs:return None
    owner=r["from"].lower();owner_topic="0x"+owner[2:].rjust(64,"0")
    if topics[1].lower()!=owner_topic or len(topics[2])!=66 or len(l["data"])!=66:return None
    expected="0x095ea7b3"+topics[2][2:].lower()+l["data"][2:].lower()
    for sha,v in txs:
        if (v["hash"].lower()!=h or v["blockHash"].lower()!=r["blockHash"].lower() or
            v["from"].lower()!=owner or (v.get("to") or "").lower()!=target or
            int(v["value"],16)!=0 or v["input"].lower()!=expected):return None
    return {"role":"approval_only","timestamp":ts,"receipt_refs":refs,"transaction_refs":[sha for sha,_ in txs],"qualification":"Exact zero-value ERC20 approve calldata and sole matching Approval log on known token; no observed proceeds movement. Approval is not evidence of later tool use."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    baseline={(t["row"],t["chain"],t["hash"]):t["status"] for t in c.execute("SELECT * FROM tx")}
    todo=list(c.execute("""SELECT t.* FROM tx t JOIN research_time_scope s ON s.row=t.row AND s.chain=t.chain AND s.hash=t.hash
        WHERE t.status IN ('role_unresolved','source_role_only') AND s.status!='definitely_after_72h'"""))
    reviews=[];errors=[]
    for t in todo:
        row,ch,h=t["row"],t["chain"],t["hash"]
        try:z=nonmovement(c,t)
        except Exception as e:errors.append({"row":row,"chain":ch,"hash":h,"reason":type(e).__name__+": "+str(e)[:180]});continue
        if not z:continue
        prior=json.loads(t["payload"]);v=prior.copy();v["status"]="reviewed_nonmovement";v["reviewed_roles"]=sorted(set((v.get("reviewed_roles") or [])+[z["role"]]))
        review={"row":row,"chain":ch,"hash":h,"status":v["status"],**z}
        v["additional_review"]=(v.get("additional_review") or [])+[review]
        c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(v["status"],encode(v),row,ch,h))
        c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([row,ch,h,"bounded_nonmovement_v1"])),row,ch,h,encode({**review,"prior_payload":prior})))
        reviews.append(review)
    assert len(baseline)==c.execute("SELECT count(*) FROM tx").fetchone()[0]
    changed={(x["row"],x["chain"],x["hash"]) for x in reviews}
    assert all(t["status"]==baseline[(t["row"],t["chain"],t["hash"])] for t in c.execute("SELECT * FROM tx") if (t["row"],t["chain"],t["hash"]) not in changed)
    c.commit()
    # Rebuild from earlier source files, rather than treating the old clear
    # identifier flag as evidence. Do not import unverified historical leads.
    gaps=[u for k,u in units(c).items() if k[0]=="identifiers" and u["status"]=="open"]
    inv=inventory();idx={str(x["row"]):x for x in inv["incidents"]};assert len(idx)==145
    results=[]
    for u in gaps:
        row=u["unit"];x=idx[row]
        old=[json.loads(r[0]) for r in c.execute("SELECT payload FROM candidate WHERE row=?",(row,))]
        current=[dict(r) for r in c.execute("SELECT chain,hash,status FROM tx WHERE row=?",(row,))]
        n=len(x["transactions"])+len(x["non_evm"])+len(x["explicit_seed_addresses"])+len(x["unresolved_leads"])
        results.append({"row":row,"name":u["name"],"year":u["year"],"legacy_records":n,"inventory":x,"existing_candidates":old,"current_records":current,"qualification":"Legacy inventory and candidate evidence only; no automatic identifier closure or economic promotion."})
    dump(a.out/"bounded-role-review.json",reviews);dump(a.out/"bounded-role-review-errors.json",errors);dump(a.out/"identifier-legacy-crosswalk.json",results)
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    print("BOUNDED_REVIEW "+encode({"examined":len(todo),"new_nonmovement":len(reviews),"roles":dict(Counter(z["role"] for z in reviews)),"errors":len(errors),"remaining_in_scope":len(todo)-len(reviews),"rpc_requests":0}))
    print("LEGACY_CROSSWALK "+encode({"gaps":len(results),"with_legacy_records":sum(r["legacy_records"]>0 for r in results),"with_existing_candidates":sum(bool(r["existing_candidates"]) for r in results),"rows":[{k:r[k] for k in ("row","name","year","legacy_records")} for r in results]}))
    c.close()
if __name__=="__main__":main()
