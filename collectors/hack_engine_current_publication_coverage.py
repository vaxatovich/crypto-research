"""Rebuild publication coverage from the current scope, not stale drafts.

No new transaction collection, attribution, or route analysis. Historical
files remain immutable. This report is the sole current coverage snapshot;
it is not an approval of annual comparisons or of catalog completeness.
"""
import argparse,csv,json
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,dump
from collectors.hack_seed_inventory import R

def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 def read(n):return json.loads((o/n).read_text())
 c=connect(a.db,True)
 inv={r["row"]:r for r in read("unified-case-inventory.json")}
 tool={r["row"]:r for r in read("tool-observation-draft.json")}
 metrics={r["row"]:r for r in read("acceptance-case-matrix.json")}
 ledger={(r["stage"],r["unit"]):r for r in read("closeout-ledger.json")}
 actual={r["row"]:json.loads(r["payload"])["annual_inclusion"] for r in c.execute("SELECT row,payload FROM incident")}
 assert len(inv)==145 and set(inv)==set(tool)==set(metrics)==set(actual)
 assert all(inv[k]["scope"]==v for k,v in actual.items())
 scope_counts=Counter(actual.values()); primary_n=scope_counts["include_final"]
 assert sum(scope_counts.values())==145 and primary_n>0
 cat=json.loads((R/"final-audit/catalog-completeness-reconciliation-dec10.json").read_text())
 outside=Counter(x["year"] for x in cat["unresolved_scope_queue"])
 assert sum(outside.values())==79
 stale=[]
 for name,field in (("annual-tool-prevalence-draft.json","N"),("acceptance-annual-coverage.json","N"),("strict-annual-readiness.json","working_primary_N"),("publication-annual-scope-sensitivity.json","primary_rows"),("annual-observation-coverage.json","N")):
  rows=read(name)
  den=sum(r[field] for r in rows if r.get("tool_category","dex")=="dex")
  stale.append({"file":name,"archived_denominator":den,"current_denominator":primary_n,"status":"superseded" if den!=primary_n else "historical_not_release"})
 old=read("metric-quality-revision.json")
 assert old["summary"]["working_primary_N"]==143
 stale.append({"file":"metric-quality-revision.json","archived_denominator":143,"current_denominator":primary_n,"status":"annual_section_superseded_arithmetic_checks_retained"})
 annual=[]
 for y in range(2020,2027):
  rr=[k for k in inv if inv[k]["year"]==y]
  primary=[k for k in rr if actual[k]=="include_final"]
  n=len(primary);pending=sum(actual[k]=="pending" for k in rr);excluded=sum(actual[k]=="exclude_final" for k in rr)
  numeric=sum(bool(metrics[k]["numeric_branch_metrics_available"]) for k in primary)
  scoped=sum(inv[k]["metric_observed"] for k in primary)
  window=sum(inv[k]["window_observed"] for k in primary)
  assert 0<=numeric<=scoped<=n
  annual.append({"year":y,"working_rows":len(rr),"primary_N":n,"pending_within_working_registry":pending,"excluded_within_working_registry":excluded,"unadjudicated_outside_registry_rows":outside[y],"cases_with_scoped_balance":window,"cases_with_scoped_metrics":scoped,"cases_with_numeric_branch_metrics":numeric,"cases_without_scoped_metrics":n-scoped,"cases_with_branch_metrics_percent":round(100*scoped/n,2),"cases_with_numeric_branch_metrics_percent":round(100*numeric/n,2),"provisional_tool_observation_cases":sum(bool(tool[k]["corroborated_day_positive_categories"]) for k in primary),"strict_incident_tool_occurrence_approved":0,"strict_incident_tool_absence_approved":0,"strict_tool_state_unknown":n,"incident_wide_speed_established":0,"year_comparison":"not_approved"})
 assert sum(r["primary_N"] for r in annual)==primary_n and sum(r["working_rows"] for r in annual)==145
 assert sum(r["pending_within_working_registry"] for r in annual)==scope_counts["pending"] and sum(r["excluded_within_working_registry"] for r in annual)==scope_counts["exclude_final"]
 assert sum(r["cases_with_scoped_metrics"] for r in annual)==35
 assert sum(r["unadjudicated_outside_registry_rows"] for r in annual)==79
 residual=[]
 review={r["row"]:r for r in read("remaining-twenty-scope-review.json")}
 for k,r in inv.items():
  if ledger["windows",k]["status"]!="open":continue
  assert all(ledger[s,k]["status"]=="open" for s in ("metrics","routes"))
  v=review[k]
  residual.append({"row":k,"name":r["name"],"year":r["year"],"scope":actual[k],"verified_execution_records":r["canonical_verified_records"],"selected_metric_records":v["eligible_scoped_metric_records"],"candidate_identifiers_not_matched":r["candidate_unmatched_transaction_identifiers"],"uncompleted_selected_plans":v["unmatched_selected_plans"],"documented_limitation":v["qualification"],"decision":"open_no_new_evidence"})
 assert len(residual)==sum(v["stage"]=="windows" and v["status"]=="open" for v in ledger.values())
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
 assert not list(c.execute("PRAGMA foreign_key_check"));c.close()
 report={"schema_version":1,"baseline_run":48733188418,"cutoff":"2026-12-06 UTC","primary_N":primary_n,"working_rows":145,"annual":annual,"superseded_coverage_reports":stale,"open_case_review":residual,"release_gate":{"catalog_completeness_approved":False,"strict_tool_comparisons_approved":False,"incident_wide_speed_comparisons_approved":False,"final_qa_approved":False},"qualification":"Descriptive evidence coverage of the revised working cohort only. Unadjudicated catalog rows may include duplicates or ineligible cases. Unknown is not zero or verified absence. Existing source claims are not independently reverified by this report."}
 dump(o/"current-publication-coverage.json",report)
 with (o/"current-publication-coverage.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print("CURRENT_COVERAGE "+encode({"primary_N":primary_n,"working_rows":145,"annual":annual,"superseded_reports":sum(r["status"].startswith("superseded") or "superseded" in r["status"] for r in stale),"open_cases":len(residual),"new_terminal_decisions":0,"new_measurements":0}))
if __name__=="__main__":main()
