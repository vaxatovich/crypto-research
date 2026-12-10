"""Aggregate acceptance of existing evidence, with no new trace expansion.

A closed-limited decision concerns the agreed finite review budget, not
irrecoverability or absence of movement. Preserve the original tx ledger.
All metrics and observed tool categories remain scoped; no new positives
or negatives are inferred by this acceptance pass.
"""
import argparse,csv,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import ROLE_OK,CLOSED

LABELS=("first","t70","t80","t90","t100")
ANCHOR_ROLES={"initial_debit","initial_extraction_swap","initial_pegout_release","exploit_proceeds_credit"}
def read(out,n):return json.loads((out/n).read_text())
def key(v):return (str(v["row"]),v["chain"],v["hash"])
def result_sources(z):
 return z.get("prior_source_results",[])+z.get("new_source_results",[])+z.get("operator_domain_review",[])
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 close={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 inc={r["row"]:r for r in c.execute("SELECT * FROM incident")};assert len(inc)==145
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 assert set(inv)==set(tools)==set(inc)
 diagnostics={key(v) for v in read(out,"remaining-role-diagnostic.json")};assert len(diagnostics)==188
 assert not read(out,"bounded-role-review.json") and not read(out,"bounded-role-review-errors.json")
 assert not read(out,"bounded-role-crosscheck.json") and not read(out,"bounded-role-crosscheck-holds.json")
 source={key(v):v for v in read(out,"remaining-role-operator-source-audit.json")};assert len(source)==163
 outside={key(v) for v in c.execute("SELECT row,chain,hash FROM research_time_scope WHERE status='definitely_after_72h'")}
 verified={key(v) for v in c.execute("SELECT row,chain,hash FROM task WHERE stage='decode_receipt' AND state='verified'")}
 tx=defaultdict(list);pending=defaultdict(list)
 for t in c.execute("SELECT * FROM tx"):
  k=key(t);v=json.loads(t["payload"]);tx[k[0]].append((t,v))
  if t["status"] not in ROLE_OK and k not in outside:pending[k[0]].append(k)
 decisions=[];status={k:v["status"] for k,v in close.items()}
 def decide(stage,k,state,reason,impact,evidence,attempts=(),blocker=None):
  assert status[stage,k]=="open" and close[stage,k]["attempts_logged"]==0
  v={"stage":stage,"unit":k,"status":state,"reason":reason,"impact":impact,"evidence":list(evidence),"attempts":list(attempts)}
  if blocker:v["structural_blocker"]=blocker
  decisions.append(v);status[stage,k]=state
 accepted_roles=set();role_records=0;role_reasons=Counter()
 for k in inc:
  if status["roles",k]!="open":continue
  ks=pending[k];assert ks
  def eligible(x):
   z=source.get(x,{})
   rs=result_sources(z)
   return x in diagnostics and x in verified and bool(rs) and not z.get("not_fetched") and all(q["status"] in ("retrieved","unavailable") and not q.get("exact_identifier_match") for q in rs)
  if not all(eligible(x) for x in ks):continue
  counts=Counter(source[x]["source_status_after_operator_domain_review"] for x in ks)
  role_reasons.update(counts);role_records+=len(ks);accepted_roles.add(k)
  attempts=[
   {"method":"cached_receipt_nonmovement_screen","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48460640667; bounded-role-review.json; remaining-role-diagnostic.json","result":"The retained 188-record relevant queue was tested for provable nonmovement; no promotion and no errors. All still-pending records of this case are in that queue."},
   {"method":"reconciled_branch_evidence_crosscheck","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48531621727; bounded-role-crosscheck.json","result":"The same 188-record queue was cross-checked against exact reconciled movement evidence. No new role could be established."},
   {"method":"recorded_public_source_retrieval","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48539359028; https://github.com/vaxatovich/crypto-research/actions/runs/48539664064; remaining-role-operator-source-audit.json","result":"All "+str(len(ks))+" remaining relevant records had an actual retained report retrieval result, without an exact identifier match: "+encode(dict(counts))+". This is a bounded review of recorded eligible links, not an exhaustive search of the internet."}]
  decide("roles",k,"closed_limited","The three documented evidence methods did not resolve the remaining known roles.", "Retain every original transaction status and all source retrieval results. Unknown is not nonmovement or verified absence of tools.",["remaining-role-diagnostic.json","bounded-role-review.json","bounded-role-crosscheck.json","remaining-role-operator-source-audit.json"],attempts)
 # Independently audit balance equations and the metric schema. Legacy
 # status-only rows are not falsely counted as verified numeric bounds.
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 historical={v["branch"]:v for v in canon["branch_metric_audit"]["windows"]}
 records=defaultdict(list);covered=defaultdict(set);reconciled=defaultdict(set);incomplete=defaultdict(set);checks=Counter();issues=[]
 plans=defaultdict(set)
 for v in read(out,"window-plan.json")["all"]:plans[v["row"]].add(v["id"])
 for table,good in (("token_window","reconciled"),("share_window","reconciled"),("utxo_metric","verified"),("metric_regression","matched")):
  for r in c.execute("SELECT * FROM "+table):
   v=json.loads(r["payload"]);k=r["row"];ident=r["branch"] if table=="metric_regression" else r["id"]
   if r["status"]!=good:
    if table=="token_window":incomplete[k].add(ident)
    continue
   legacy=False;eligible=table=="metric_regression" or bool(v.get("metric_eligible"))
   try:
    if table=="token_window":
     assert v["balance_reconciled"] and int(v["opening_raw"])+int(v["incoming_raw"])-int(v["outgoing_raw"])==int(v["closing_raw"])
     assert int(v.get("balance_residual_raw",0))==0
     reconciled[k].add(ident)
     covered[k].update((v["chain"],x["hash"]) for x in v["anchors"])
     total=int(v["anchor_raw"]);m=v["metric"];assert int(m["closing_raw"])==int(v["closing_raw"])
     if any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[])):eligible=False
    elif table=="share_window":
     assert int(v["opening_shares_raw"])+int(v["incoming_shares_raw"])-int(v["outgoing_shares_raw"])==int(v["closing_shares_raw"])
     assert int(v["residual_shares_raw"])==0;total=int(v["anchor_shares_raw"]);m=v["metric"]
     assert int(m["closing_raw"])==int(v["closing_shares_raw"])
    elif table=="utxo_metric":
     total=int(v["anchor_raw"]);assert sum(int(v[x]) for x in ("external_exit_raw","fee_raw","retained_selected_lot_raw"))==total
     m=v
    elif ident=="ostium_sequential":
     old=canon["ostium_72h_window"];total=int(old["anchor_net_raw"]);m=v["metric"]
     assert old["balance_reconciled"] and int(old["opening_raw"])+int(old["incoming_raw"])-int(old["outgoing_raw"])==int(old["closing_raw"])==int(m["closing_raw"])
    else:
     old=historical[ident];m=v["metric"];legacy=True;total=int(old["anchor_raw"])
     assert old["metric_status"]=="branch_only" and old["balance_status"]=="saved_window_reconciled"
     assert int(old["opening_raw"])+int(old["incoming_raw"])-int(old["outgoing_raw"])==int(old["closing_raw"])==int(m["closing_raw"])
     assert all(old[x+"_status"]==m["crossings"][x]["status"] for x in LABELS)
     assert all(str(old[x])==m[x] for x in ("distinct_exit_lower_raw","distinct_exit_upper_raw"))
     covered[k].update(("ethereum",h.lower()) for h in old["anchor_hashes"].split("|"))
    assert total>0
    if table!="utxo_metric":assert 0<=int(m["distinct_exit_lower_raw"])<=int(m["distinct_exit_upper_raw"])<=total
    checks["balance_equations_verified"]+=1
    if not eligible:
     checks["conversion_only_metric_excluded"]+=1;continue
    cs=Counter()
    for label in LABELS:
     x=m["crossings"][label];st=x["status"];lo=x.get("earliest_seconds");hi=x.get("latest_seconds")
     assert st in {"block_timestamp_exact","same_block","interval","right_censored","crossing_not_proven","fee_excluded_threshold_not_reached"}
     assert all(type(n)==int and 0<=n<=259200 for n in (lo,hi) if n is not None)
     assert lo is None or hi is None or lo<=hi
     if legacy and lo is None and hi is None:
      cs["legacy_status_only"]+=1
     elif st in ("block_timestamp_exact","same_block"):
      assert lo is not None and lo==hi
      cs["numeric_exact"]+=1
     elif st=="interval":
      assert lo is not None and hi is not None and lo<=hi
      cs["numeric_interval"]+=1
     elif st=="right_censored":
      assert lo is None and hi is None
      cs["right_censored"]+=1
     else:cs["threshold_not_proven_or_excluded"]+=1
    checks.update(cs);checks["eligible_metric_records"]+=1
    records[k].append({"table":table,"id":ident,"scope":"selected_branch_only","metric_schema_counts":dict(cs),"numeric_available":cs["numeric_exact"]+cs["numeric_interval"]>0,"legacy_status_only":legacy and cs["legacy_status_only"]==5})
   except (AssertionError,KeyError,TypeError,ValueError) as e:
    issues.append({"row":k,"table":table,"id":ident,"issue":str(e) or type(e).__name__})
 assert not issues,issues
 # A limited upstream role result, no known qualifying original-debit
 # component, no scoped window or metric and no outstanding candidate:
 # the exact missing prerequisite prevents calculation on retained data.
 # Do not close a case with a usable unattempted or incomplete position.
 dependency_limited=set();derived_supported=set()
 for k in inc:
  v=inv[k];known=[(t,p) for t,p in tx[k] if t["status"] in {"reviewed_movement","branch_movement_bound_verified"} and key(t) in verified and set(p.get("reviewed_roles",[]))&ANCHOR_ROLES]
  known_debits={(t["chain"],t["hash"]) for t,p in known if "initial_debit" in p.get("reviewed_roles",[])}
  other_initial=[(t,p) for t,p in known if set(p.get("reviewed_roles",[]))&(ANCHOR_ROLES-{"initial_debit"})]
  no_pending_plan=not(plans[k]-reconciled[k]) and not incomplete[k]
  no_candidates=not v["candidate_records"]
  if status["roles",k]=="closed_limited" and no_candidates and no_pending_plan and not known and not records[k] and not v["window_observed"]:
   # Closed role unit must itself have three retained attempts (new or prior).
   if k not in accepted_roles and close["roles",k]["attempts_logged"]!=3:continue
   dependency_limited.add(k)
   for stage in ("windows","metrics"):
    if status[stage,k]!="open" or close[stage,k]["attempts_logged"]!=0:continue
    reason="After terminal bounded role review, no verified original-debit component, scoped measurable balance position or outstanding recorded candidate remains in the current evidence store."
    impact="Unknown starting quantity or observation boundary. No zero movement, precise time, right censoring or incident-wide denominator is inferred."
    decide(stage,k,"closed_limited",reason,impact,["closeout-ledger.json","acceptance-case-matrix.json","window-plan.json","remaining-role-operator-source-audit.json"],[{"method":"measurable_prerequisite_audit","source":"acceptance-metric-qa.json; acceptance-case-matrix.json","result":reason}],blocker="Missing verified starting-position prerequisite after exhausted upstream role review; additional discovery would exceed the bounded role-review stage.")
  if status["roles",k]=="closed_supported" and no_candidates and no_pending_plan and known_debits and not other_initial and known_debits<=covered[k] and (reconciled[k] or records[k]):
   # Older saved windows sometimes omit a residual field, but the exact
   # arithmetic above establishes it directly. No new balance acquisition.
   if status["windows",k]=="open" and close["windows",k]["attempts_logged"]==0:
    decide("windows",k,"closed_supported","All currently selected known initial-debit positions are covered by reconciled balance evidence and no known planned position remains unmeasured.","Scoped positions only; no claim of full incident or all asset/network coverage.",["acceptance-metric-qa.json","acceptance-case-matrix.json","window-plan.json"])
    derived_supported.add(k)
   if status["windows",k]=="closed_supported" and status["metrics",k]=="open" and close["metrics",k]["attempts_logged"]==0 and records[k] and all(not x["legacy_status_only"] for x in records[k]) and len(records[k])==len(reconciled[k]) and all(x["table"]=="token_window" for x in records[k]):
    decide("metrics",k,"closed_supported","Each currently selected reconciled eligible position has all five valid metric states and no unresolved selected root.","Numeric, interval and censored states remain distinct; branch-only, not whole incident speed.",["acceptance-metric-qa.json","acceptance-case-matrix.json"])
 # Finalize bounded observation classification for cases with terminal
 # prerequisites, only if no prior positive role label awaits revalidation.
 # No verified_no or complete_72h assertion is manufactured.
 for k in inc:
  if status["routes",k]!="open" or close["routes",k]["attempts_logged"]!=0:continue
  if not all(status[s,k] in CLOSED for s in ("roles","windows","metrics")):continue
  v=tools[k]
  if v["other_reviewed_role_labels_pending_reverification"] or inv[k]["candidate_records"]:continue
  if k not in dependency_limited and not inv[k]["window_observed"] and not records[k]:continue
  reason="All upstream stages are terminal for the selected evidence. The retained tool audit supplies a partial or unknown observation classification, with no proven full incident coverage."
  decide("routes",k,"closed_limited",reason,"Retain prior draft positive categories with their qualification. All other tool states remain unknown, not absent. No further destination tracing is necessary for the approved research design.",["tool-observation-draft.json","tool-observation-evidence.json","acceptance-case-matrix.json"],[{"method":"aggregate_tool_coverage_and_prerequisite_review","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48552767034; acceptance-case-matrix.json","result":reason}],blocker="Complete incident attribution and coverage are not established by terminal scoped upstream evidence. Remaining unknowns cannot be resolved by tracing a known branch beyond the approved question.")
 matrix=[];annual=[]
 for k,r in sorted(inc.items(),key=lambda x:(x[1]["year"],int(x[0]))):
  v=inv[k];t=tools[k];state=t["route_coverage_lower_bound"]
  if records[k] and state!="partial_route":state="partial_route"
  schema=Counter()
  for x in records[k]:schema.update(x["metric_schema_counts"])
  matrix.append({"row":k,"year":r["year"],"scope":v["scope"],"closed_stage_statuses":{s:status[s,k] for s in ("scope","identifiers","roles","windows","metrics","routes")},"ledger_records":v["ledger_records"],"unresolved_relevant_roles":len(pending[k]),"documented_new_role_limits":k in accepted_roles,"verified_scoped_metric_records":len(records[k]),"metric_schema_counts":dict(schema),"numeric_branch_metrics_available":any(x["numeric_available"] for x in records[k]),"partial_coverage_state":state,"draft_positive_tool_categories":t["corroborated_day_positive_categories"],"prior_tool_labels_pending_reverification":t["other_reviewed_role_labels_pending_reverification"],"verified_tool_absence":False,"incident_wide_speed":"unknown","unobserved_remainder":"unknown","candidate_records":v["candidate_records"],"unreconciled_planned_positions":len(plans[k]-reconciled[k]),"incomplete_token_windows":len(incomplete[k])})
 for y in range(2020,2027):
  rr=[r for r in matrix if r["year"]==y and r["scope"]=="include_final"];n=len(rr)
  cov=Counter(r["partial_coverage_state"] for r in rr);assert sum(cov.values())==n
  annual.append({"year":y,"N":n,"partial_coverage":cov["partial_route"],"initial_debit_only":cov["initial_debit_only"],"unknown":cov["unknown"],"cases_with_scoped_metric_records":sum(r["verified_scoped_metric_records"]>0 for r in rr),"cases_with_numeric_branch_bounds":sum(r["numeric_branch_metrics_available"] for r in rr),"incident_wide_speed_known":0,"cases_with_draft_positive_tool_category":sum(bool(r["draft_positive_tool_categories"]) for r in rr),"comparative_trend":"not_established"})
 assert len(matrix)==145 and sum(r["N"] for r in annual)==143
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"acceptance-decisions.json",{"decisions":decisions})
 dump(out/"acceptance-case-matrix.json",matrix);dump(out/"acceptance-metric-qa.json",{"checks":dict(checks),"issues":issues,"qualification":"Arithmetic and stored schema audit; legacy status-only observations not validated as numeric timing bounds."})
 dump(out/"acceptance-annual-coverage.json",annual)
 with (out/"acceptance-annual-coverage.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 stats={"cases_reviewed":145,"role_cases_with_exhausted_bounded_review":len(accepted_roles),"role_records_preserved_unknown":role_records,"role_source_outcomes":dict(role_reasons),"new_stage_decisions":dict(Counter(d["stage"]+":"+d["status"] for d in decisions)),"measurable_prerequisite_limited_cases":len(dependency_limited),"additional_supported_window_cases":len(derived_supported),"metric_checks":dict(checks),"annual_years":len(annual),"new_tool_observations":0,"new_economic_roles":0,"rpc_requests":0}
 dump(out/"acceptance-summary.json",stats);print("BATCH_ACCEPTANCE "+encode(stats));print("ACCEPTANCE_ANNUAL "+encode(annual))
if __name__=="__main__":main()
