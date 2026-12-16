"""Publication evidence review: existing measurement and tool labels only.

No additional tracing, chain calls, role assignment, or tool positives.
Validate preserved evidence links and decide bounded questions independently
of whether a case has complete incident coverage. Earlier source manifests
without retrieved context are not independent verification.
"""
import argparse,json,csv
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,digest,dump
from collectors.hack_engine_closeout import CLOSED
from collectors.hack_seed_inventory import R
from collectors.hack_engine_tool_observation_audit import ROLE_MAP

def read(out,n):return json.loads((out/n).read_text())
def key(v):return (str(v["row"]),v["chain"],v["hash"])
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 u={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 mx={v["row"]:v for v in read(out,"dependent-stage-case-matrix.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 old={v["row"]:v for v in read(out,"acceptance-case-matrix.json")}
 assert len(inv)==145 and set(inv)==set(mx)==set(tools)==set(old)
 openw={k for k in inv if u["windows",k]["status"]=="open"}
 openr={k for k in inv if u["routes",k]["status"]=="open"}
 assert len(openw)==25 and len(openr)==35
 status={k:v["status"] for k,v in u.items()}
 obs={key(r):json.loads(r["payload"]) for r in c.execute("SELECT q.row,q.chain,q.hash,o.payload FROM task q JOIN observation o ON o.task_id=q.id WHERE q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'")}
 tx=defaultdict(list)
 for t in c.execute("SELECT * FROM tx"):tx[t["row"]].append((t,json.loads(t["payload"])))
 times={key(r):r["status"] for r in c.execute("SELECT * FROM research_time_scope")}
 assert len(obs)==537
 source={key(v):v for v in read(out,"remaining-role-operator-source-audit.json")}
 manual=read(out,"manual-exact-source-role-review.json")
 matched=defaultdict(list);source_issues=[]
 for m in manual:
  z=source[key(m)]
  rs=z["prior_source_results"]+z["new_source_results"]+z.get("operator_domain_review",[])
  q=[v for v in rs if v.get("exact_identifier_match") and v.get("url")==m["source"] and v.get("body_sha256")==m["source_body_sha256"] and digest(encode(v.get("context",[])))==m["source_context_sha256"]]
  if len(q)!=1:source_issues.append({"row":m["row"],"reason":"retained_source_context_not_matched"});continue
  assert key(m) in obs and obs[key(m)]["evidence_sha256"]
  matched[m["row"]].append({"key":key(m),"role":m["role"],"source":m["source"],"body_digest":m["source_body_sha256"],"context_digest":m["source_context_sha256"]})
 assert len(manual)==15 and sum(map(len,matched.values()))==15 and not source_issues
 # Exact contexts are retained, but no original downloaded report body is
 # available here to independently recompute the source-body digest.
 # The following five reviews explicitly concern the previously defined
 # execution-only evidence scope, not total USD loss or recipient lineage.
 execution_scope={
 "257":"Retained report identifies a reference execution of the vulnerability, not a reconciled net stolen-asset component.",
 "856":"Retained report describes a complex execution with multiple economic actions, not an independently reconciled initial lot.",
 "962":"Retained operator context reports an approximate USD amount for one execution, not a token-denominated net starting position. Later recovery records are separate.",
 "1363":"Retained operator contexts describe mechanism and execution quantities. Those quantities are not a separately reconciled net stolen-asset position; protective actions are separate.",
 "693":"Retained security report identifies the principal execution, not a verified net original asset component."
 }
 decisions=[];measurement=[];route=[];held=[]
 def decide(stage,k,reason,impact,methods):
  assert status[stage,k]=="open" and u[stage,k]["attempts_logged"]==0 and len(methods)==3
  decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":reason,"impact":impact,"evidence":["publication-evidence-review.json","manual-exact-source-role-review.json","remaining-role-operator-source-audit.json","dependent-stage-case-matrix.json","tool-observation-draft.json"],"attempts":[{"method":m,"source":s,"result":r} for m,s,r in methods]})
  status[stage,k]="closed_limited"
 allowed={"initial_exploit_execution","return_outside_72h","third_party_refund_separate","project_mitigation_execution"}
 for k,comment in execution_scope.items():
  assert k in openw and status["metrics",k]=="open" and status["routes",k]=="open"
  assert u["roles",k]["status"]=="closed_supported" and not inv[k]["candidate_records"]
  rr=tx[k];roles={x for _,v in rr for x in v.get("reviewed_roles",[])}
  assert roles<=allowed and "initial_exploit_execution" in roles
  initial=[(t,v) for t,v in rr if "initial_exploit_execution" in v.get("reviewed_roles",[])]
  evidence=[v for v in matched[k] if v["role"]=="initial_exploit_execution"]
  assert {key(t) for t,_ in initial}=={tuple(v["key"]) for v in evidence}
  assert all(t["status"]=="reviewed_separate_role" and key(t) in obs and obs[key(t)]["operation"]=="token_transfer_events" for t,_ in initial)
  assert not any(mx[k][f] for f in ("known_anchor_transaction_count","unreconciled_planned_positions","incomplete_selected_windows","selected_balance_records","eligible_metric_records"))
  assert not tools[k]["corroborated_day_positive_categories"] and not tools[k]["other_reviewed_role_labels_pending_reverification"]
  base=[
   ("retained_exact_source_context_review","remaining-role-operator-source-audit.json; manual-exact-source-role-review.json",comment+" The exact retained identifier and context digest were rechecked."),
   ("canonical_execution_component_review","manual-exact-source-role-review.json; verified decode receipts", "All "+str(len(initial))+" execution-only records have verified token-event observations; these are gross execution events, with no separately reviewed initial net debit in the ledger."),
   ("retained_measurement_plan_and_denominator_review","dependent-stage-case-matrix.json; window-plan.json; acceptance-metric-qa.json","No measured or unattempted selected position, verified original-debit anchor, or recorded candidate was identified in the retained scope. No evidence-backed denominator or timing record is available.")]
  for s,impact in (
   ("windows","Original position and balance quantities are unknown; do not substitute gross transfer totals."),
   ("metrics","All corresponding incident and branch speed metrics remain unknown; no inferred zero or right censoring."),
   ("routes","No verified subsequent tool occurrence or absence asserted. Execution evidence alone is not a subsequent movement observation.")):
   decide(s,k,"Bounded retained-evidence review: "+comment+" The current selected evidence does not establish a measurable original asset position. This is not proof that further data cannot exist.",impact,base)
  measurement.append({"row":k,"year":inv[k]["year"],"verified_initial_execution_records":len(initial),"retained_context_records":len(evidence),"selected_initial_position":False,"measurement_disposition":"unknown_after_three_retained_evidence_checks","qualification":comment})
 # The route-only remainder already has terminal windows and metrics.
 # Check prior categories against canonical observations and the time-scope
 # registry. A missing proof of incident-wide 72h inclusion is explicit.
 # Keep branch and original economic labels, but do not report those labels
 # as positive or negative results in the strict annual statistic.
 route_only={k for k in openr if k not in openw};assert len(route_only)==10
 counts=Counter();categories=Counter()
 for k in sorted(route_only,key=int):
  assert all(status[s,k] in CLOSED for s in ("roles","windows","metrics"))
  assert not inv[k]["candidate_records"] and not tools[k]["corroborated_day_positive_categories"]
  expected=set(tools[k]["other_reviewed_role_labels_pending_reverification"]);assert expected
  cc=Counter();cats=set();refs=0
  for t,v in tx[k]:
   m={ROLE_MAP[x] for x in v.get("reviewed_roles",[]) if x in ROLE_MAP}
   if not m or t["status"] not in {"reviewed_movement","branch_movement_bound_verified"} or times[key(t)]=="definitely_after_72h":continue
   assert key(t) in obs and obs[key(t)]["evidence_sha256"]
   assert v.get("evidence") or v.get("additional_review")
   ts=times[key(t)];assert ts in {"time_unresolved","within_anchor_upper_bound_not_proven","before_observed_anchor_unresolved"}
   cats.update(m);cc[ts]+=1;refs+=len(obs[key(t)]["evidence_sha256"])
  assert cats==expected and sum(cc.values())>0
  counts.update(cc);categories.update(cats)
  state=tools[k]["route_coverage_lower_bound"]
  assert state in {"partial_route","initial_debit_only","unknown"}
  base=[
   ("retained_economic_category_and_execution_review","tool-observation-draft.json; verified decode observations","All "+str(sum(cc.values()))+" relevant prior category-labelled records have verified execution evidence and retained role references. Existing labels remain unchanged."),
   ("incident_time_scope_reconciliation","research-time-scope.json; 72h-scope-summary.json","No proven incident-window inclusion for these retained category-labelled records: "+encode(dict(cc))+". An anchor upper bound alone is not an inclusion proof."),
   ("final_selected_coverage_and_aggregation_review","dependent-stage-case-matrix.json; unified-case-inventory.json; tool-observation-evidence.json","Upstream selected windows and metrics are terminal. The prior conservative tool audit has no approved positive category for this case. Retain "+state+" coverage; unresolved incident attribution or timing is not verified absence.")]
  decide("routes",k,"Final bounded classification of retained evidence: "+state+". Prior category labels are kept as historical or branch-level observations, but the first-72h incident-level statistic remains unknown. No final destination investigation required.","Exclude these unverified labels from strict annual positives. Unknown categories remain unknown. No complete route or verified absence is asserted.",base)
  route.append({"row":k,"year":inv[k]["year"],"coverage_state":state,"prior_category_labels":sorted(cats),"labelled_records":sum(cc.values()),"time_scope_counts":dict(cc),"observation_evidence_refs":refs,"strict_incident_tool_state":"unknown","branch_observations_preserved":True})
 assert sum(counts.values())==15 and len(route)==10
 # Audit the full cohort selection separately. Do not alter denominators.
 cat=json.loads((R/"final-audit/catalog-completeness-reconciliation-dec10.json").read_text())
 assert cat["catalog_rows"]==1307 and cat["working_cohort"]==145 and len(cat["unresolved_scope_queue"])==79
 annual=[]
 for y in range(2020,2027):
  rr=[k for k,v in inv.items() if v["year"]==y];primary=[k for k in rr if inv[k]["scope"]=="include_final"]
  extra=sum(v["year"]==y for v in cat["unresolved_scope_queue"])
  assert primary
  annual.append({"year":y,"working_cohort_rows":len(rr),"primary_rows":len(primary),"working_scope_uncertain_rows":len(rr)-len(primary),"outside_working_cohort_scope_queue_rows":extra,
    "all_pending_catalog_rows_included_scenario":len(rr)+extra,
    "cases_with_scoped_metric_records":sum(inv[k]["metric_observed"] for k in primary),
    "cases_with_numeric_branch_metrics":sum(old[k]["numeric_branch_metrics_available"] for k in primary),
    "cases_with_draft_positive_tool_category":sum(bool(tools[k]["corroborated_day_positive_categories"]) for k in primary),
    "strict_comparative_trend":"not_established",
    "qualification":"Row-count sensitivity scenario only, not a verified incident count or upper bound. Draft positive labels not independently approved."})
 assert sum(x["primary_rows"] for x in annual)==143 and sum(x["outside_working_cohort_scope_queue_rows"] for x in annual)==79
 for k in sorted(openw-set(execution_scope),key=int):
  held.append({"row":k,"year":inv[k]["year"],"recorded_candidates":inv[k]["candidate_records"],"known_initial_anchor_records":mx[k]["known_anchor_transaction_count"],"selected_balance_records":mx[k]["selected_balance_records"],"incomplete_selected_windows":mx[k]["incomplete_selected_windows"],"reason":"No additional defensible measurement closeout in this pass; retain existing open status."})
 assert len(held)==20
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 stats={"working_cases":145,"retained_manual_source_contexts_matched":len(manual),"downloaded_full_report_bodies_reverified":0,"execution_only_cases_accepted_limited":len(measurement),"route_only_cases_accepted_limited":len(route),"historical_label_records_held_out_of_strict_tool_statistic":sum(counts.values()),"label_time_scope_counts":dict(counts),"label_case_category_counts":dict(categories),"new_stage_decisions":dict(Counter(x["stage"] for x in decisions)),"remaining_open":dict(Counter(s for (s,k),v in status.items() if v=="open")),"annual_sensitivity_years":len(annual),"new_tool_positives":0,"new_measurements":0,"final_qa_approved":False}
 dump(out/"publication-evidence-review.json",{"summary":stats,"execution_only_reviews":measurement,"route_only_reviews":route,"open_measurement_cases":held,"qualification":"Retained evidence audit, not independent verification of complete external reports; no change of scope or transaction ledger."})
 dump(out/"publication-evidence-decisions.json",{"decisions":decisions})
 dump(out/"publication-annual-scope-sensitivity.json",annual)
 with (out/"publication-annual-scope-sensitivity.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print("PUBLICATION_EVIDENCE "+encode(stats))
 print("PUBLICATION_SCOPE_SENSITIVITY "+encode(annual))
if __name__=="__main__":main()
