"""Accept terminally reviewed scoped evidence without additional route discovery.

Missing initial positions are never turned into zeroes. Known unmeasured
positions, incomplete selected windows, candidates and unresolved tool labels
remain open. This is a dependent-stage acceptance, not new chain evidence.
"""
import argparse,json,csv
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import CLOSED

ANCHORS={"initial_debit","initial_extraction_swap","initial_pegout_release","exploit_proceeds_credit","copycat_withdrawal","escrow_debit_recipient_role_open","unauthorized_bridge_issuance_not_realized_loss"}
NO_DEBIT_ROLES={"return","return_outside_72h","third_party_refund_separate","preparation_funding","preparation","pre_event_control_change","incident_communication","initial_withdrawal_request","burn","project_remediation_sequence","project_admin_burn","unauthorized_token_issuance_not_realized_loss","project_additional_burn","project_mitigation_execution"}
GOOD={"block_timestamp_exact","same_block","interval","right_censored","crossing_not_proven","fee_excluded_threshold_not_reached"}
LABELS=("first","t70","t80","t90","t100")
def read(out,n):return json.loads((out/n).read_text())
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 close={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 inc={r["row"]:r for r in c.execute("SELECT * FROM incident")};assert len(inc)==145
 assert all(close["roles",k]["status"] in CLOSED for k in inc)
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 old={v["row"]:v for v in read(out,"acceptance-case-matrix.json")}
 qa=read(out,"acceptance-metric-qa.json");assert not qa["issues"] and qa["checks"]["eligible_metric_records"]==84
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 legacy={v["branch"]:v for v in canon["branch_metric_audit"]["windows"]}
 anchor=defaultdict(set);roles=defaultdict(set);covered=defaultdict(set);plans=defaultdict(set);done=defaultdict(set);incomplete=defaultdict(set);balance=defaultdict(list);metrics=defaultdict(list)
 for t in c.execute("SELECT * FROM tx"):
  v=json.loads(t["payload"]);rr=set(v.get("reviewed_roles",[]));roles[t["row"]].update(rr)
  if rr&ANCHORS:anchor[t["row"]].add((t["chain"],t["hash"]))
 for v in read(out,"window-plan.json")["all"]:plans[v["row"]].add(v["id"])
 # Check exact retained record states, against the already accepted
 # arithmetic audit. Recheck every numeric crossing, not just the summary.
 for table,good in (("token_window","reconciled"),("share_window","reconciled"),("utxo_metric","verified"),("metric_regression","matched")):
  for r in c.execute("SELECT * FROM "+table):
   k=r["row"];v=json.loads(r["payload"]);ident=r["branch"] if table=="metric_regression" else r["id"]
   if r["status"]!=good:
    if table=="token_window":incomplete[k].add(ident)
    continue
   eligible=table=="metric_regression" or bool(v.get("metric_eligible"))
   if table=="token_window":
    assert v["balance_reconciled"] and int(v["opening_raw"])+int(v["incoming_raw"])-int(v["outgoing_raw"])==int(v["closing_raw"])
    assert int(v.get("balance_residual_raw",0))==0
    done[k].add(ident);covered[k].update((v["chain"],a["hash"]) for a in v["anchors"])
    if any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[])):eligible=False
   elif table=="share_window":
    assert int(v["opening_shares_raw"])+int(v["incoming_shares_raw"])-int(v["outgoing_shares_raw"])==int(v["closing_shares_raw"])
   elif table=="utxo_metric":
    assert int(v["anchor_raw"])==sum(int(v[x]) for x in ("external_exit_raw","fee_raw","retained_selected_lot_raw"))
   elif ident in legacy:
    w=legacy[ident];assert w["balance_status"]=="saved_window_reconciled"
    assert int(w["opening_raw"])+int(w["incoming_raw"])-int(w["outgoing_raw"])==int(w["closing_raw"])
    covered[k].update(("ethereum",h.lower()) for h in w["anchor_hashes"].split("|"))
   elif ident=="ostium_sequential":
    w=canon["ostium_72h_window"];assert w["balance_reconciled"]
   else:raise AssertionError("unknown verified metric source")
   balance[k].append({"table":table,"id":ident,"metric_eligible":eligible})
   if not eligible:continue
   m=v if table=="utxo_metric" else v["metric"]
   counts=Counter()
   for label in LABELS:
    q=m["crossings"][label];st=q["status"];lo=q.get("earliest_seconds");hi=q.get("latest_seconds")
    assert st in GOOD and all(type(x)==int and 0<=x<=259200 for x in (lo,hi) if x is not None)
    assert lo is None or hi is None or lo<=hi
    if st in ("same_block","block_timestamp_exact"):
     if lo is None or hi is None:
      assert table=="metric_regression" and ident in legacy and lo is None and hi is None
      counts["legacy_status_only"]+=1
     else:assert lo==hi;counts["numeric_exact"]+=1
    elif st=="interval":
     assert lo is not None and hi is not None;counts["numeric_interval"]+=1
    elif st=="right_censored":
     assert lo is None and hi is None;counts["right_censored"]+=1
    else:counts["unproven_or_excluded"]+=1
   metrics[k].append({"table":table,"id":ident,"status_counts":dict(counts),"scope":"selected_branch_only"})
 assert sum(map(len,metrics.values()))==84 and sum(map(len,balance.values()))==86
 assert all(len(metrics[k])==old[k]["verified_scoped_metric_records"] for k in inc)
 status={k:v["status"] for k,v in close.items()};decisions=[];basis={};reasons=Counter()
 def decide(stage,k,state,reason,impact,method,blocker=None):
  assert status[stage,k]=="open" and close[stage,k]["attempts_logged"]==0
  v={"stage":stage,"unit":k,"status":state,"reason":reason,"impact":impact,"evidence":["dependent-stage-case-matrix.json","acceptance-metric-qa.json","closeout-ledger.json","window-plan.json","final-role-review-records.json"],"attempts":[]}
  if state=="closed_limited":
   assert blocker
   v.update(structural_blocker=blocker,attempts=[{"method":method,"source":"dependent-stage-case-matrix.json; acceptance-metric-qa.json; final-role-review-records.json","result":reason}])
  decisions.append(v);status[stage,k]=state
 for k in inc:
  v=inv[k];ru=close["roles",k];pending_plan=bool(plans[k]-done[k] or incomplete[k]);uncovered=anchor[k]-covered[k]
  if status["windows",k]=="open":
   if v["candidate_records"]:reason="unresolved_recorded_candidate"
   elif pending_plan:reason="selected_position_not_reconciled"
   elif not anchor[k] and not balance[k]:
    if ru["status"]=="closed_limited" and ru["attempts_logged"]==3:
     reason="no_verified_start_after_terminal_role_review"
    elif ru["status"]=="closed_supported" and roles[k] and roles[k]<=NO_DEBIT_ROLES:
     reason="only_non_debit_roles_in_verified_ledger"
    else:reason="initial_execution_or_other_role_requires_quantity_review"
    if reason in {"no_verified_start_after_terminal_role_review","only_non_debit_roles_in_verified_ledger"} and close["windows",k]["attempts_logged"]==0:
     detail="No reviewed initial asset position or measurable retained balance evidence, no unattempted selected window and no outstanding recorded candidate. "+("The role-review budget is exhausted." if ru["status"]=="closed_limited" else "All known classified records concern preparation, return, communication, issuance or other non-debit roles.")
     decide("windows",k,"closed_limited",detail,"No observed opening or closing quantity for the incident. Unknown, not zero.","initial_position_prerequisite","The approved current evidence contains no independently attributed starting position for balance measurement.")
     basis[k]=reason
   elif anchor[k] and not uncovered and balance[k] and v["window_observed"]:
    reason="retained_selected_anchor_records_covered"
    if close["windows",k]["attempts_logged"]==0:
     detail="All recorded qualifying anchor transaction identifiers are represented in retained reconciled selected-position evidence, with no unattempted selected plan, incomplete selected window or recorded candidate. This checks identifier coverage, not completeness of every asset event."
     decide("windows",k,"closed_limited",detail,"Retain measured branch balances; completeness of initial assets and networks remains unproven.","selected_window_coverage_review","The selected measured components are reconciled; no additional selected position remains in the current plan. Incident-wide completeness cannot be inferred from identifier coverage.")
     basis[k]=reason
   else:reason="known_position_requires_additional_scope_review"
   reasons[reason]+=1
  if status["metrics",k]=="open" and status["windows",k] in CLOSED and close["metrics",k]["attempts_logged"]==0:
   if k in basis and basis[k] in {"no_verified_start_after_terminal_role_review","only_non_debit_roles_in_verified_ledger"}:
    reason="The starting-position prerequisite is absent, and no eligible scoped timing record exists."
    decide("metrics",k,"closed_limited",reason,"All incident timing and denominator-dependent metrics unknown; no censoring inferred.","metric_prerequisite_review","No known attributable opening quantity or starting point for this case after terminal upstream review.")
   elif metrics[k] and not pending_plan and not v["candidate_records"] and (status["windows",k]=="closed_supported" or k in basis):
    states=Counter()
    for m in metrics[k]:states.update(m["status_counts"])
    num_missing=states["legacy_status_only"]
    excluded=sum(not b["metric_eligible"] for b in balance[k])
    if status["windows",k]=="closed_supported" and not num_missing and not excluded:
     decide("metrics",k,"closed_supported","Every retained selected balance record has an eligible metric with all five valid crossing states, including explicit right censoring where applicable.","Branch-relative quantities and time states only, not incident-wide timing.","")
    else:
     reason="Retained selected branch metric states have passed arithmetic and schema checks, but full scope or numerical precision remains limited; legacy status-only crossings: "+str(num_missing)+"; excluded conversion-only records: "+str(excluded)+"."
     decide("metrics",k,"closed_limited",reason,"Keep verified numeric, interval, censored and unknown states separate. No pooled incident time or invented numeric bound.","scoped_metric_acceptance","The available observation is limited to selected positions and/or lacks the numerical fields needed for additional exact claims.")
 for k in inc:
  if status["routes",k]!="open" or close["routes",k]["attempts_logged"]!=0:continue
  if not all(status[s,k] in CLOSED for s in ("roles","windows","metrics")):continue
  if inv[k]["candidate_records"] or tools[k]["other_reviewed_role_labels_pending_reverification"]:continue
  if k not in basis and not balance[k] and not tools[k]["corroborated_day_positive_categories"]:continue
  state="partial_route" if balance[k] else tools[k]["route_coverage_lower_bound"]
  reason="Terminal upstream evidence supports only "+state+" coverage. Prior draft tool categories, if any, retain their qualification; no other positive or negative observation is established."
  decide("routes",k,"closed_limited",reason,"Unknown remaining movements and tool states remain unknown. No final destination or full route is required.","observed_coverage_acceptance","All selected upstream questions are terminal and no unverified tool-role label or candidate remains in the current queue for this case.")
 matrix=[]
 for k,r in sorted(inc.items(),key=lambda x:(x[1]["year"],int(x[0]))):
  matrix.append({"row":k,"year":r["year"],"stage_statuses":{s:status[s,k] for s in ("scope","identifiers","roles","windows","metrics","routes")},"known_anchor_transaction_count":len(anchor[k]),"known_anchor_transactions_without_selected_balance_reference":len(anchor[k]-covered[k]),"recorded_candidates":inv[k]["candidate_records"],"unreconciled_planned_positions":len(plans[k]-done[k]),"incomplete_selected_windows":len(incomplete[k]),"selected_balance_records":len(balance[k]),"eligible_metric_records":len(metrics[k]),"metric_state_counts":dict(sum((Counter(v["status_counts"]) for v in metrics[k]),Counter())),"decision_basis":basis.get(k),"scope":"selected_branch_only_or_unknown","unverified_tool_labels":tools[k]["other_reviewed_role_labels_pending_reverification"],"complete_incident_route":False})
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"dependent-stage-case-matrix.json",matrix);dump(out/"dependent-stage-decisions.json",{"decisions":decisions})
 stats={"cases_reviewed":145,"balance_records_rechecked":sum(map(len,balance.values())),"metric_records_rechecked":sum(map(len,metrics.values())),"new_stage_decisions":dict(Counter(d["stage"]+":"+d["status"] for d in decisions)),"window_review_reasons":dict(reasons),"remaining_open":dict(Counter(s for (s,k),v in status.items() if v=="open")),"new_economic_roles":0,"new_tool_observations":0,"rpc_requests":0}
 dump(out/"dependent-stage-summary.json",stats);print("DEPENDENT_ACCEPTANCE "+encode(stats))
if __name__=="__main__":main()
