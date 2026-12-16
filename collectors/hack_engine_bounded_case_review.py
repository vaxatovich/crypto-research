"""Bounded case review from the verified database.

Close only genuinely blocked downstream questions after the bounded
identifier stage has been closed, and preserve all partial observations.
No new chain requests, no endpoint tracing, no guessed absence of use.
"""
import argparse,json,csv
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import ROLE_OK
from collectors.hack_seed_inventory import R,read_csv
MOVEMENT={"reviewed_movement","branch_movement_bound_verified"}
def table(c,name):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+name))
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    c=connect(a.db,True);out=a.out;out.mkdir(parents=True,exist_ok=True)
    close=json.loads((out/"closeout-ledger.json").read_text());u={(v["stage"],str(v["unit"])):v for v in close}
    inc={str(r["row"]):r for r in table(c,"incident")};assert len(inc)==145
    assert all(u["identifiers",k]["status"]!="open" for k in inc)
    tx=defaultdict(list);ca=Counter();arch=Counter();observed=defaultdict(set);outside=defaultdict(set)
    for r in table(c,"tx"):tx[r["row"]].append(r)
    for r in table(c,"candidate"):ca[r["row"]]+=1
    for name in ("archived_identifier_evidence","source_linked_identifier_evidence"):
        for r in table(c,name):arch[r["row"]]+=1
    for r in table(c,"task"):
        if r["stage"]=="decode_receipt" and r["state"]=="verified":observed[r["row"]].add((r["chain"],r["hash"]))
    for r in table(c,"research_time_scope"):
        if r["status"]=="definitely_after_72h":outside[r["row"]].add((r["chain"],r["hash"]))
    historical={r["row"]:r for r in read_csv(R/"final-audit/first-movement-ledger.csv")}
    evidence=defaultdict(Counter);metrics=defaultdict(Counter);records=defaultdict(list);invalid=[];roles=Counter()
    for name,ok in (("metric_regression","matched"),("token_window","reconciled"),("share_window","reconciled"),("utxo_metric","verified"),("downstream_window","reconciled"),("swap_settlement","pool_input_output_matched")):
        for r in table(c,name):
            v=json.loads(r["payload"]);k=str(v.get("row") or r["row"]);assert k in inc
            evidence[k][name+":"+r["status"]]+=1
            if name=="swap_settlement" or name=="downstream_window":continue
            if r["status"]!=ok:continue
            if name in ("token_window","share_window") and v.get("balance_residual_raw") is not None:
                if int(v["balance_residual_raw"])!=0:invalid.append({"row":k,"table":name,"reason":"nonzero balance residual"});continue
            if name!="metric_regression" and (not v.get("metric_eligible") or any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[]))):continue
            m=v.get("metric",{});cross=m.get("crossings",{}) if isinstance(m,dict) else {}
            rec={"row":k,"source_table":name,"record_id":str(r["id"] if "id" in r.keys() else r["branch"] if "branch" in r.keys() else "unknown"),"scope":"branch_only","metric_status":{}}
            for label in ("first","t80"):
                z=cross.get(label,{})
                st=z.get("status","unknown") if isinstance(z,dict) else "unknown"
                lo=z.get("earliest_seconds") if isinstance(z,dict) else None;hi=z.get("latest_seconds") if isinstance(z,dict) else None
                if (lo is not None and not 0<=lo<=259200) or (hi is not None and not 0<=hi<=259200) or (lo is not None and hi is not None and lo>hi):
                    invalid.append({"row":k,"table":name,"reason":"invalid time bound","label":label});st="invalid"
                if st in ("same_block","block_timestamp_exact","interval") and (lo is None or hi is None):invalid.append({"row":k,"table":name,"reason":"missing bound","label":label});st="invalid"
                if st in ("same_block","block_timestamp_exact") and lo!=hi:invalid.append({"row":k,"table":name,"reason":"unequal exact bounds","label":label});st="invalid"
                rec["metric_status"][label]=st;metrics[k][label+":"+st]+=1
            records[k].append(rec)
    rows=[];decisions=[]
    for k,r in sorted(inc.items(),key=lambda z:(z[1]["year"],int(z[0]))):
        relevant=[t for t in tx[k] if (t["chain"],t["hash"]) not in outside[k]]
        known=[t for t in relevant if (t["chain"],t["hash"]) in observed[k]]
        pending=[t for t in relevant if t["status"] not in ROLE_OK]
        movement=[t for t in known if t["status"] in MOVEMENT]
        for t in relevant:
            v=json.loads(t["payload"])
            for role in set(v.get("reviewed_roles") or []):roles[role]+=1
        h=historical.get(k,{})
        historical_observation=h.get("timing_status") not in (None,"","unknown") or int(h.get("verified_token_windows") or 0)>0 or int(h.get("within_withdrawal_tx") or 0)>0
        ev=dict(evidence[k]);has_branch=bool(ev.get("metric_regression:matched") or ev.get("token_window:reconciled") or ev.get("share_window:reconciled") or ev.get("utxo_metric:verified") or ev.get("downstream_window:reconciled"))
        # A receipt without verified proceeds lineage is not an observed route.
        # Do not infer route categories from generic role names or local swaps.
        state="branch_observed" if has_branch else "movement_role_observed" if movement else "source_observation_only" if historical_observation else "unknown"
        # Structural prerequisite: no usable transaction, archive, or measured
        # branch and identifier retrieval already exhausted. Source-only reports
        # are retained, not promoted. No new downstream attempts are possible
        # under the agreed finite research design.
        blocked=(u["identifiers",k]["status"]=="closed_limited" and not tx[k] and not observed[k] and not arch[k] and not ev and not historical_observation)
        limitations=[]
        if blocked:
            reason="Identifier retrieval is terminal with limitations; verified database has no linked transaction, archived verified identifier, scoped observation or historical measured record for this case."
            a1={"method":"downstream_prerequisite_audit","source":"final-identifier-queue.json; closeout-ledger.json; case-evidence-review.json","result":reason}
            for stage in ("roles","windows","metrics","routes"):
                if u[stage,k]["status"]!="open":continue
                # Existing attempts may exist; avoid overwriting immutable records
                # or exhausting budget with a fourth method.
                old=u[stage,k].get("attempt_log",[])
                if len(old)>=3:continue
                impact={"roles":"No transaction-specific role can be established; unknown, not no movement.","windows":"No attributable starting position or reconciled balance history; missing, not zero.","metrics":"No measured onset or denominator; all incident timing and volume metrics unknown, not censored.","routes":"Coverage unknown; all tool-use states unknown, no claim of absence."}[stage]
                decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":reason,"structural_blocker":"Missing prerequisite after bounded identifier retrieval; further retrieval would exceed the approved identifier budget.","impact":impact,"evidence":["incident:"+k,"closeout-ledger.json","case-evidence-review.json"],"attempts":old+[a1]})
                limitations.append(stage)
        rows.append({"row":k,"year":r["year"],"name":r["name"],"scope":json.loads(r["payload"]).get("annual_inclusion"),"identifier_status":u["identifiers",k]["status"],"known_ledger_records":len(tx[k]),"verified_records":len(observed[k]),"relevant_unresolved_roles":len(pending),"verified_movement_roles":len(movement),"candidate_count":ca[k],"archived_identifier_count":arch[k],"historical_observation_present":historical_observation,"observation_coverage":state,"evidence_counts":ev,"branch_metric_status":dict(metrics[k]),"incident_metrics":"unknown_unless_separately_established","absence_of_tool_use":"unknown","structural_limited_stages":limitations})
    assert not invalid,invalid
    assert len(rows)==145 and len({(v["stage"],v["unit"]) for v in decisions})==len(decisions)
    annual=[]
    for y in range(2020,2027):
        rr=[v for v in rows if v["year"]==y and v["scope"]=="include_final"];n=len(rr)
        st=Counter(v["observation_coverage"] for v in rr);m=Counter()
        for r in rr:m.update(r["branch_metric_status"])
        annual.append({"year":y,"N":n,"branch_observed":st["branch_observed"],"movement_role_observed_without_measured_branch":st["movement_role_observed"],"source_only_observation":st["source_observation_only"],"unknown":st["unknown"],"cases_with_branch_metric_records":sum(bool(records[r["row"]]) for r in rr),"branch_metric_status_counts":dict(m),"comparative_trend":"not_established"})
        assert sum(st.values())==n
    dump(out/"case-evidence-review.json",rows);dump(out/"case-branch-metric-status.json",[v for vs in records.values() for v in vs]);dump(out/"annual-observation-coverage.json",annual)
    dump(out/"bounded-case-decisions.json",{"qualification":"Only downstream structural limitations established by exhausted upstream identifier retrieval and absence of any usable observation. No unverified positives or negatives.","decisions":decisions})
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"))
    info={"reviewed_cases":len(rows),"reviewed_branch_metric_records":sum(map(len,records.values())),"structurally_blocked_cases":sum(bool(v["structural_limited_stages"]) for v in rows),"proposed_limited_decisions":dict(Counter(v["stage"] for v in decisions)),"observation_states":dict(Counter(v["observation_coverage"] for v in rows)),"role_labels":dict(roles),"rpc_requests":0,"new_economic_promotions":0,"invalid_metric_records":len(invalid)}
    dump(out/"bounded-case-summary.json",info);print("CASE_REVIEW "+encode(info));print("ANNUAL_OBSERVATION_COVERAGE "+encode(annual));c.close()
if __name__=="__main__":main()
