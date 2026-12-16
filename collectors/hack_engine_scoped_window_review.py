"""Finalize validated scoped windows only where all known initial debits are covered.
Never infer an incident-wide denominator or tool absence from scoped metrics.
"""
import argparse,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import ROLE_OK
from collectors.hack_engine_windows import plan

def table(c,name):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+name))
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();c=connect(a.db,True);out=a.out
    u={(v["stage"],str(v["unit"])):v for v in json.loads((out/"closeout-ledger.json").read_text())}
    tx=defaultdict(list);outside=set();candidates=Counter();windows=defaultdict(list);expected=defaultdict(set)
    for r in table(c,"tx"):tx[r["row"]].append(r)
    for r in table(c,"research_time_scope"):
        if r["status"]=="definitely_after_72h":outside.add((r["row"],r["chain"],r["hash"]))
    for r in table(c,"candidate"):candidates[r["row"]]+=1
    for r in table(c,"token_window"):windows[r["row"]].append(r)
    for w in plan(c):expected[str(w["row"])].add(w["id"])
    reasons=Counter();review=[];decisions=[]
    for r in table(c,"incident"):
        k=r["row"];unit=u["windows",k]
        if unit["status"]!="open":continue
        relevant=[t for t in tx[k] if (k,t["chain"],t["hash"]) not in outside]
        prior=[(t,set(json.loads(t["payload"]).get("reviewed_roles") or [])) for t in relevant]
        anchors={(t["chain"],t["hash"]) for t,roles in prior if "initial_debit" in roles}
        other_initial=[t for t,roles in prior if any("initial" in x and x!="initial_debit" for x in roles)]
        good={w["id"]:json.loads(w["payload"]) for w in windows[k] if w["status"]=="reconciled"}
        selected=expected[k];covered={(w["chain"],a["hash"]) for w in good.values() for a in w.get("anchors",[])}
        if u["roles",k]["status"]!="closed_supported":reason="economic_role_review_open_or_limited"
        elif candidates[k]:reason="candidate_identifiers_remain"
        elif not anchors:reason="no_reviewed_initial_debit_anchor"
        elif other_initial:reason="other_initial_positions_require_review"
        elif not selected:reason="no_current_selected_root_plan"
        elif selected-set(good):reason="selected_root_windows_incomplete_or_unattempted"
        elif anchors-covered:reason="known_initial_debit_not_covered"
        elif any(w["status"]!="reconciled" for w in windows[k]):reason="other_known_window_incomplete"
        elif not all(w.get("balance_reconciled") and int(w.get("balance_residual_raw",1))==0 for w in good.values()):reason="balance_evidence_not_explicit"
        else:reason="all_current_selected_root_windows_reconciled"
        reasons[reason]+=1
        review.append({"row":k,"year":r["year"],"known_initial_debit_count":len(anchors),"selected_root_count":len(selected),"selected_reconciled_count":len(selected&set(good)),"reason":reason})
        if reason!="all_current_selected_root_windows_reconciled":continue
        refs=["token_window:"+i for i in sorted(good)]
        decisions.append({"stage":"windows","unit":k,"status":"closed_supported","reason":"All currently selected root windows reconciled; every known reviewed initial-debit transaction represented, no unresolved ledger roles or outstanding known candidates.","impact":"Scoped window results only, not a claim of full incident asset or network coverage.","evidence":refs+["scoped-window-review.json"],"attempts":[]})
        if u["metrics",k]["status"]!="open":continue
        eligible=[w for w in good.values() if w.get("metric_eligible") and not any(e.get("kind")=="unwrap_weth" for e in w.get("frontier",[]))]
        allowed={"same_block","block_timestamp_exact","interval","right_censored","crossing_not_proven"}
        if len(eligible)!=len(good) or not all(all(w.get("metric",{}).get("crossings",{}).get(label,{}).get("status") in allowed for label in ("first","t80")) for w in eligible):continue
        # This closes the scoped calculation, not the missing incident aggregate.
        decisions.append({"stage":"metrics","unit":k,"status":"closed_supported","reason":"All validated scoped windows have explicit first-exit and T80 classifications with known branch denominators, including censoring when applicable.","impact":"Publish branch metrics separately. Incident-wide T_first and T80 remain unknown absent independently established full coverage; do not pool branch values into an incident-wide estimate.","evidence":refs+["case-branch-metric-status.json"],"attempts":[]})
    assert len({(d["stage"],d["unit"]) for d in decisions})==len(decisions)
    dump(out/"scoped-window-review.json",review);dump(out/"scoped-window-decisions.json",{"decisions":decisions})
    print("SCOPED_REVIEW "+encode({"cases_reviewed":len(review),"reason_counts":dict(reasons),"supported_decisions":dict(Counter(d["stage"] for d in decisions)),"cases_closed":len({d["unit"] for d in decisions}),"rpc_requests":0}));c.close()
if __name__=="__main__":main()
