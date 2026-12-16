"""Cross-check unresolved economic roles against existing reconciled branch events.
Only exact canonical simple transfers may receive branch-level movement evidence.
No new queries, endpoint ownership, or tracing beyond known events.
"""
import argparse,json,csv
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm
from collectors.hack_engine_closeout import ROLE_OK

def table(c,name):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+name))
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=connect(a.db);baseline={(t["row"],t["chain"],t["hash"]):t["status"] for t in table(c,"tx")}
    windows={r["id"]:json.loads(r["payload"]) for r in table(c,"token_window") if r["status"]=="reconciled"}
    time={(r["row"],r["chain"],r["hash"]):r["status"] for r in table(c,"research_time_scope")}
    incident={r["row"]:r for r in table(c,"incident")}
    frontier=defaultdict(list)
    for r in table(c,"window_frontier"):
        if r["status"]!="fully_bounded_first_exit":continue
        v=json.loads(r["payload"]);w=windows.get(v["window_id"])
        if not w or w.get("wrapped_accounting") or w.get("atomic_net_credit"):continue
        if not w.get("balance_reconciled") or int(v["first_exit_lower_raw"])!=int(v["raw"]) or int(v["raw"])<=0:continue
        if v.get("kind")!="token_transfer" or v.get("receipt_status")!="verified" or v.get("operation")!="direct_erc20_transfer":continue
        if v["dst"] in {a["src"] for a in w["anchors"]}|{w["wallet"],"0x"+"0"*40}:continue
        if not w["start"]<=v["timestamp"]<=w["end"]:continue
        frontier[(str(v["row"]),v["chain"],v["hash"])].append((r["id"],v,w))
    results=[];holds=[];n=0
    for t in table(c,"tx"):
        key=(t["row"],t["chain"],t["hash"]);row,ch,h=key
        if t["status"] not in ("role_unresolved","source_role_only") or time.get(key)=="definitely_after_72h":continue
        n+=1
        vv=frontier.get(key,[])
        if len(vv)!=1:continue
        fid,v,w=vv[0]
        prior=json.loads(t["payload"]);roletext=encode([prior.get("reviewed_roles"),prior.get("evidence"),prior.get("additional_review")]).lower()
        if any(x in roletext for x in ("return","refund","recovery","copycat","preparation","mitigation","conflict","arbitrage","protective","remediation","whitehat","white_hat","burn","freeze","repayment","unresolved_ownership")):
            holds.append({"row":row,"chain":ch,"hash":h,"reason":"competing role evidence"});continue
        if json.loads(incident[row]["payload"]).get("annual_inclusion")!="include_final":continue
        data,status,refs=evm_receipt(c,ch,h)
        if status!="verified":continue
        rec,ts=data
        d=decode_evm(ch,rec);trans=d["transfers"]
        if int(rec["status"],16)!=1 or ts!=v["timestamp"] or d["operation"]!="direct_erc20_transfer" or len(trans)!=1:continue
        e=trans[0]
        if (e["asset"],e["from"],e["to"],e["index"],e["raw"])!=(w["asset"],v["src"],v["dst"],v["index"],v["raw"]):continue
        # Full receipt only contains this standard token transfer, or else
        # additional economic effects may exist and require manual review.
        if len(rec["logs"])!=1:continue
        z={"row":row,"chain":ch,"hash":h,"role":"branch_movement_bound_verified","status":"branch_movement_bound_verified","evidence":{"window_id":w["id"],"frontier_id":fid,"receipt_refs":refs},"qualification":"Reconciled branch first exit, exact token movement; no recipient ownership or incident-wide time inclusion inferred.","prior_payload":prior}
        updated={**prior,"status":z["status"],"reviewed_roles":sorted(set((prior.get("reviewed_roles") or [])+[z["role"]])),"additional_review":(prior.get("additional_review") or [])+[{k:x for k,x in z.items() if k!="prior_payload"}]}
        c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(z["status"],encode(updated),*key))
        c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([*key,"bounded_frontier_crosscheck_v1"])),*key,encode(z)))
        results.append(z)
    changed={(x["row"],x["chain"],x["hash"]) for x in results};assert len(baseline)==len(table(c,"tx"))
    assert all(t["status"]==baseline[(t["row"],t["chain"],t["hash"])] for t in table(c,"tx") if (t["row"],t["chain"],t["hash"]) not in changed)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"))
    dump(a.out/"bounded-role-crosscheck.json",results);dump(a.out/"bounded-role-crosscheck-holds.json",holds)
    print("ROLE_CROSSCHECK "+encode({"examined":n,"verified_branch_promotions":len(results),"affected_cases":len({x["row"] for x in results}),"held_conflicts":len(holds),"candidate_exact_frontier_tx":len(frontier),"rpc_requests":0}));c.close()
if __name__=="__main__":main()
