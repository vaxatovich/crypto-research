"""Correct the legacy censoring classification and audit stored metrics.

Read-only evidence audit. No new chain queries, source claims, route expansion
or economic attribution. A metric entry is one branch/threshold combination,
not an independent incident. Annual output contains coverage counts only.
"""
import argparse,csv,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump

LABELS=("first","t70","t80","t90","t100")
VALID={"block_timestamp_exact","same_block","interval","right_censored","crossing_not_proven","fee_excluded_threshold_not_reached"}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 def read(n):return json.loads((out/n).read_text())
 inv={v["row"]:v for v in read("unified-case-inventory.json")}
 assert len(inv)==145
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 legacy={v["branch"]:v for v in canon["branch_metric_audit"]["windows"]}
 total=Counter();bycase=defaultdict(Counter);nbranch=Counter();issues=[];exclusions=Counter();durations=Counter()
 for table,status in (("token_window","reconciled"),("share_window","reconciled"),("utxo_metric","verified"),("metric_regression","matched")):
  for r in c.execute("SELECT * FROM "+table+" WHERE status=?",(status,)):
   v=json.loads(r["payload"]);k=r["row"]
   if table!="metric_regression" and (not v.get("metric_eligible") or any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[]))):
    exclusions[table]+=1;continue
   m=v if table=="utxo_metric" else v["metric"]
   if table in ("token_window","share_window"):duration=v["end"]-v["start"]
   elif table=="metric_regression":
    if r["branch"]=="ostium_sequential":
     w=canon["ostium_72h_window"];duration=w["end"]-w["start"]
    else:duration=legacy[r["branch"]]["observed_seconds"]
   else:duration=None
   assert duration is None or 0<=duration<=259200
   durations["selected_lineage_no_complete_window" if duration is None else "full_72h_branch" if duration==259200 else "shorter_branch"]+=1
   nbranch[k]+=1;prevlo=prevhi=-1
   for label in LABELS:
    q=m["crossings"][label];s=q["status"];lo=q.get("earliest_seconds");hi=q.get("latest_seconds")
    assert s in VALID and all(type(x)==int and 0<=x<=259200 for x in (lo,hi) if x is not None)
    assert lo is None or hi is None or lo<=hi
    assert lo is None or lo>=prevlo
    assert hi is None or hi>=prevhi
    assert duration is None or all(x<=duration for x in (lo,hi) if x is not None)
    if lo is not None:prevlo=lo
    if hi is not None:prevhi=hi
    if s in ("block_timestamp_exact","same_block"):assert lo is not None and lo==hi
    if s=="same_block":assert lo==hi==0
    if s=="interval":assert lo is not None and hi is not None and lo<hi
    if s=="right_censored":assert lo is None and hi is None and duration is not None
    total[s]+=1;bycase[k][s]+=1
 assert sum(nbranch.values())==84 and sum(total.values())==420 and len(nbranch)==35
 assert total=={"block_timestamp_exact":248,"same_block":12,"right_censored":144,"interval":10,"crossing_not_proven":4,"fee_excluded_threshold_not_reached":2}
 prev=read("acceptance-metric-qa.json")
 assert prev["checks"]["legacy_status_only"]==16 and prev["checks"]["right_censored"]==128
 corrected={**prev,"checks":{**prev["checks"],"legacy_status_only":0,"right_censored":144},"qualification":"Corrected classification: 16 legacy records without numeric crossing bounds are right-censored, not missing values. All 420 entries rechecked against actual observed duration and monotonic thresholds. Branch only. Selected UTXO lineage does not imply full window coverage."}
 dump(out/"acceptance-metric-qa-corrected.json",corrected)
 # A separate release-gate check: an earlier positive draft is not an
 # approved incident-level occurrence, even if a calendar date agrees.
 review=read("strict-residual-quality-audit.json")
 flags=review["role_quality_flags"]
 disputed={v["row"] for v in flags if v["flag"]=="unresolved_recipient_or_scope"}
 # No base cohort mutation: distinguish strict eligibility sensitivity
 # from observed evidence and original catalog scope.
 scope_disputed=disputed & {"1289","413"}
 scope_disputed.update({"1349"})
 assert len(scope_disputed)==3
 ledger={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 outside=read("publication-annual-scope-sensitivity.json")
 outside={v["year"]:v["outside_working_cohort_scope_queue_rows"] for v in outside}
 tool={v["row"]:v for v in read("tool-observation-draft.json")}
 annual=[]
 for year in range(2020,2027):
  rr=[k for k,v in inv.items() if v["year"]==year and v["scope"]=="include_final"]
  sensitivity=[k for k in rr if k not in scope_disputed]
  cs=sum((bycase[k] for k in rr),Counter())
  annual.append({"year":year,"working_primary_N":len(rr),"scope_sensitivity_N":len(sensitivity),"scope_sensitivity_omitted_rows":len(rr)-len(sensitivity),"unadjudicated_outside_cohort_rows":outside[year],"cases_with_eligible_branch_metrics":sum(nbranch[k]>0 for k in rr),"cases_with_any_numeric_metric":sum(bycase[k]["block_timestamp_exact"]+bycase[k]["same_block"]+bycase[k]["interval"]>0 for k in rr),"branch_metric_records":sum(nbranch[k] for k in rr),"exact_numeric_entries":cs["block_timestamp_exact"]+cs["same_block"],"interval_entries":cs["interval"],"branch_right_censored_entries":cs["right_censored"],"threshold_unproven_or_excluded_entries":cs["crossing_not_proven"]+cs["fee_excluded_threshold_not_reached"],"provisional_tool_cases":sum(bool(tool[k]["corroborated_day_positive_categories"]) for k in rr),"strict_incident_tool_positives_approved":0,"strict_incident_tool_negatives_approved":0,"strict_comparison":"not_established"})
 assert sum(v["working_primary_N"] for v in annual)==143
 assert sum(v["scope_sensitivity_N"] for v in annual)==140
 assert sum(v["unadjudicated_outside_cohort_rows"] for v in annual)==79
 assert sum(v["branch_metric_records"] for v in annual)==84
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 residual=[{"row":k,"year":inv[k]["year"],"name":inv[k]["name"],"prior_reason":ledger["windows",k]["reason"],"open_stages":[s for s in ("windows","metrics","routes") if ledger[s,k]["status"]=="open"]} for k in inv if ledger["windows",k]["status"]=="open"]
 assert len(residual)==11
 summary={"branches":sum(nbranch.values()),"cases_with_branch_metrics":len(nbranch),"threshold_entries":sum(total.values()),"metric_states":dict(total),"duration_classes":dict(durations),"excluded_records":dict(exclusions),"legacy_censoring_correction":16,"numeric_missing_for_exact_or_interval":0,"monotonicity_or_duration_violations":0,"working_primary_N":143,"scope_sensitivity_N":140,"outside_scope_queue":79,"remaining_open_cases":len(residual),"new_measurements":0,"new_terminal_decisions":0,"final_qa_approved":False}
 dump(out/"metric-quality-revision.json",{"summary":summary,"annual":annual,"residual":residual,"qualification":"Read-only audit. Scope sensitivity omits StableMagnet, BonkDAO and Wanchain only as a stated scenario; it is not a final alternate cohort. No independent report retrieval in this pass."})
 with (out/"annual-metric-quality-revision.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print("METRIC_QUALITY_REVISION "+encode(summary))
 print("ANNUAL_METRIC_QUALITY "+encode(annual))
if __name__=="__main__":main()
