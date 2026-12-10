"""Match manually reviewed operator reports to already retained transactions.

Separate the initial execution, control change and defensive actions from
post-theft observations. Neither extracted value nor later tool use is inferred.
Only exact source references and successful canonical cached receipts qualify.
No new transaction discovery, RPC calls or route expansion.
"""
import argparse,json
from collections import Counter
from pathlib import Path
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm
from collectors.hack_seed_inventory import R

SOURCE=R/"batch-input/official-role-source-review-dec10.json"
UNRESOLVED={"role_unresolved","source_role_only"}
DATES={"436":{"2021-08-30","2021-08-31"},"1301":{"2024-10-16"}}
INITIAL={"initial_exploit_execution","copycat_exploit_execution"}
CONTROL={"initial_control_change_execution","project_mitigation_execution"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    src=json.loads(SOURCE.read_text())
    targets=json.loads((a.out/"source-role-reconciliation.json").read_text())
    target={(v["row"],v["chain"],v["hash"]) for v in targets}
    before={(t["row"],t["chain"],t["hash"]):t["status"] for t in c.execute("SELECT row,chain,hash,status FROM tx")}
    results=[];holds=[];matches=0;already=0;not_in_target=0
    for report in src["reports"]:
        row=report["row"]
        for claim in report["claims"]:
            role=claim["role"];ch=claim["chain"]
            assert role in INITIAL|CONTROL
            for h in claim["hashes"]:
                key=(row,ch,h)
                if key not in before:continue
                if key not in target:
                    not_in_target+=1;continue
                matches+=1
                if before[key] not in UNRESOLVED:
                    already+=1;continue
                t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",key).fetchone()
                prior=json.loads(t["payload"])
                # No overriding competing attribution or already reviewed role.
                old=set(prior.get("reviewed_roles") or [])
                conflicting=any(any(q in s.lower() for q in ("return","refund","recovery","whitehat","white_hat","arbitrage","protective","remediation","conflict","downstream","post_theft","post_event")) for s in old)
                if conflicting:
                    holds.append({"row":row,"reason":"potential competing existing role"});continue
                try:
                    data,state,refs=evm_receipt(c,ch,h)
                    assert state=="verified" and refs
                    r,ts=data
                    assert int(r["status"],16)==1 and datetime.fromtimestamp(ts,timezone.utc).date().isoformat() in DATES[row]
                    d=decode_evm(ch,r)
                    # Source-reported governance and defensive execution only
                    # if no decoded asset-transfer event contradicts this.
                    if role in CONTROL:assert not d["transfers"],"asset transfer requires separate review"
                    # Initial exploit executions remain separate from
                    # post-theft tool use. Receipt must contain token evidence;
                    # it does not establish a net extraction or amount.
                    if role in INITIAL:assert d["transfers"],"initial execution asset evidence missing"
                except Exception as e:
                    holds.append({"row":row,"reason":type(e).__name__+": "+str(e)[:140]});continue
                z={"row":row,"chain":ch,"hash":h,"role":role,"status":"reviewed_separate_role",
                   "source":report["source"],"source_review_sha256":digest(SOURCE.read_bytes()),
                   "source_note":report["source_note"],"receipt_refs":refs,
                   "qualification":"Exact operator-reported execution purpose and successful canonical receipt. Separate from post-theft tool observations; not proof of zero movement, complete loss, precise incident onset, or all internal economic effects."}
                v=dict(prior);v["status"]=z["status"];v["reviewed_roles"]=sorted(old|{role})
                v["additional_review"]=(prior.get("additional_review") or [])+[z]
                c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(v["status"],encode(v),*key))
                c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([*key,"official_execution_role_v1"])),*key,encode({**z,"prior_payload":prior})))
                results.append(z)
    changed={(z["row"],z["chain"],z["hash"]) for z in results}
    assert len(before)==c.execute("SELECT count(*) FROM tx").fetchone()[0]
    assert all(t["status"]==before[(t["row"],t["chain"],t["hash"])] for t in c.execute("SELECT row,chain,hash,status FROM tx") if (t["row"],t["chain"],t["hash"]) not in changed)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"))
    c.close()
    dump(a.out/"official-execution-role-evidence.json",results);dump(a.out/"official-execution-role-holds.json",holds)
    summary={"records_in_source_batch":len(target),"official_exact_target_matches":matches,"already_resolved":already,"other_existing_records_not_in_target":not_in_target,"role_confirmations":len(results),"role_counts":dict(Counter(z["role"] for z in results)),"case_counts":dict(Counter(z["row"] for z in results)),"held":len(holds),"held_reasons":dict(Counter(z["reason"] for z in holds)),"new_tool_observations":0,"new_volume_metrics":0,"rpc_requests":0}
    dump(a.out/"official-execution-role-summary.json",summary);print("OFFICIAL_ROLE_REVIEW "+encode(summary))
if __name__=="__main__":main()
