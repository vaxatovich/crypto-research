"""Reconcile residual scope and publication evidence; no new chain collection.

The dated external-source manifest records actual editorial source checks,
not automatically verified source-body hashes or exact incident onset.
Keep prior branch observations, distinguish strict incident-level unknowns.
"""
import argparse,csv,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump
from collectors.hack_seed_inventory import R

def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 def read(n):return json.loads((out/n).read_text())
 u={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 inv={v["row"]:v for v in read("unified-case-inventory.json")}
 prior={v["row"]:v for v in read("remaining-twenty-scope-review.json")}
 tool={v["row"]:v for v in read("tool-observation-draft.json")}
 source=json.loads((R/"final-audit/strict-evidence-source-review-dec11.json").read_text())
 day={v["row"]:v for v in source["incident_days"]}
 scope={v["row"]:v for v in source["remaining_scope_source_reviews"]}
 assert len(inv)==145 and set(inv)==set(tool)
 residual={k for k in inv if u["windows",k]["status"]=="open"}
 assert len(residual)==13 and all({k for k in inv if u[s,k]["status"]=="open"}==residual for s in ("metrics","routes"))
 roles=defaultdict(Counter);records=defaultdict(Counter)
 for t in c.execute("SELECT row,status,payload FROM tx"):
  records[t["row"]][t["status"]]+=1
  roles[t["row"]].update(json.loads(t["payload"]).get("reviewed_roles",[]))
 assert sum(sum(v.values()) for v in records.values())==537
 # Distinguish valid separate-role caveats from genuinely unresolved
 # recipient/incident-scope labels in a nominally supported role bundle.
 flags=[]
 for k in inv:
  if u["roles",k]["status"]!="closed_supported":continue
  for label,n in roles[k].items():
   if "role_open" in label or "scope_disputed" in label or "not_realized_loss" in label:
    flags.append({"row":k,"name":inv[k]["name"],"label":label,"records":n,"flag":"unresolved_recipient_or_scope" if "role_open" in label or "scope_disputed" in label else "issuance_not_realized_loss"})
 assert len(flags)==5
 # Prior same-day checks did not retrieve external sources at runtime.
 # The reviewed manifest now independently records incident calendar days.
 # Calendar dates do not establish original-asset attribution or exact onset.
 old_evidence=read("tool-observation-evidence.json")
 assert len(old_evidence)==64 and {v["row"] for v in old_evidence}==set(day)
 revised=[]
 for v in old_evidence:
  revised.append({**v,"tier":"retained_scoped_interaction_incident_calendar_day_reviewed","prior_tier":v["tier"],"date_sources":[q["url"] for q in day[v["row"]]["sources"]],"date_review":day[v["row"]]["qualification"],"strict_incident_occurrence":"not_independently_approved","full_source_body_archived":False})
 dump(out/"tool-evidence-provenance-revision.json",revised)
 # Review scope-only cases with no selected initial attributable lot.
 # These are explicit limitations, not affirmative observations or negatives.
 decisions=[]
 for k in ("823","1274"):
  v=prior[k];assert k in residual and all(not v[x] for x in ("initial_debit_records","recorded_candidates","unmatched_selected_plans","incomplete_selected_windows","eligible_scoped_metric_records","reconciled_token_windows","matched_legacy_components"))
  assert u["roles",k]["status"]=="closed_supported" and not tool[k]["corroborated_day_positive_categories"]
  if k=="823":
   assert roles[k]["unauthorized_bridge_issuance_not_realized_loss"]==1 and sum(records[k].values())==40
   reason="Operator distinguishes unauthorized issuance from realized theft; retained ledger does not establish an independently attributed original stolen-asset quantity."
  else:
   assert roles[k]=={"escrow_debit_recipient_role_open":7} and sum(records[k].values())==7
   reason="Operator distinguishes theft and protective recovery; seven retained escrow debits do not establish which recipients held malicious proceeds."
  methods=[
   {"method":"independent_incident_scope_source_review","source":"strict-evidence-source-review-dec11.json; "+"; ".join(q["url"] for q in scope[k]["sources"]),"result":scope[k]["qualification"]},
   {"method":"retained_role_and_execution_inventory_review","source":"final-fifteen-evidence-audit.json; store.sqlite","result":str(sum(records[k].values()))+" retained records checked against role counts; no independently attributed initial stolen-asset lot. Existing role labels are preserved, including explicit uncertainties."},
   {"method":"selected_measurement_and_publication_eligibility_review","source":"remaining-twenty-scope-review.json; strict-residual-quality-audit.json","result":"No retained selected initial position, eligible metric or unresolved selected measurement plan. Strict subsequent tool use not established; prior labels preserved as unapproved."}]
  for s,impact in (("windows","Original attributable balances and coverage remain unknown."),("metrics","No incident-wide or scoped original-proceeds timing denominator is established; no imputation."),("routes","All strict tool categories unknown. Prior branch labels retained separately; no new positive or absence.")):
   assert u[s,k]["status"]=="open" and u[s,k]["attempts_logged"]==0
   decisions.append({"stage":s,"unit":k,"status":"closed_limited","reason":reason+" Limited-scope terminal review of retained evidence; further evidence may exist.","impact":impact,"evidence":["strict-evidence-source-review-dec11.json","strict-residual-quality-audit.json","final-fifteen-evidence-audit.json"],"attempts":methods})
 audit=[]
 for k in sorted(residual,key=int):
  v=prior[k];t=tool[k]
  audit.append({"row":k,"name":inv[k]["name"],"year":inv[k]["year"],"records":sum(records[k].values()),"scope_review":scope.get(k),"initial_debit_records":v["initial_debit_records"],"selected_plan_remaining":v["unmatched_selected_plans"],"incomplete_windows":v["incomplete_selected_windows"],"existing_metric_records":v["eligible_scoped_metric_records"],"candidates":v["recorded_candidates"],"prior_tool_label_count":len(t["other_reviewed_role_labels_pending_reverification"]),"reason":v["qualification"],"new_disposition":"closed_limited" if k in ("823","1274") else "open"})
 # Conservative publication readiness matrix, not replacement of the
 # existing draft or a claim that no tool use took place.
 annual=[]
 for y in range(2020,2027):
  rr=[k for k,v in inv.items() if v["year"]==y and v["scope"]=="include_final"]
  annual.append({"year":y,"working_primary_N":len(rr),"scoped_balance_cases":sum(bool(inv[k]["window_observed"]) for k in rr),"scoped_metric_cases":sum(bool(inv[k]["metric_observed"]) for k in rr),"provisional_tool_positive_cases":sum(bool(tool[k]["corroborated_day_positive_categories"]) for k in rr),"strict_tool_occurrence_approved_by_this_pass":0,"verified_absence":0,"not_approved_for_strict_comparison":len(rr),"trend_conclusion":"not_established"})
 assert sum(v["working_primary_N"] for v in annual)==143
 assert sum(v["provisional_tool_positive_cases"] for v in annual)==4
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 summary={"residual_cases_reviewed":len(audit),"new_limited_cases":2,"remaining_open_cases":11,"new_stage_decisions":dict(Counter(v["stage"] for v in decisions)),"source_calendar_days_reviewed":len(day),"scope_source_cases_reviewed":len(scope),"retained_tool_evidence_records_requalified":len(revised),"role_quality_flags":len(flags),"unresolved_recipient_or_scope_flags":sum(v["flag"]=="unresolved_recipient_or_scope" for v in flags),"issuance_only_caveats":sum(v["flag"]=="issuance_not_realized_loss" for v in flags),"new_chain_measurements":0,"new_strict_tool_positives":0,"final_qa_approved":False}
 dump(out/"strict-residual-quality-audit.json",{"summary":summary,"residual_cases":audit,"role_quality_flags":flags,"qualification":"Scope and calendar-day review only. Primary cohort frozen; scope disputes and outside-catalog queue remain for final QA."})
 dump(out/"strict-residual-decisions.json",{"decisions":decisions})
 dump(out/"strict-annual-readiness.json",annual)
 with (out/"strict-annual-readiness.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print("STRICT_RESIDUAL "+encode(summary));print("STRICT_ANNUAL "+encode(annual))
if __name__=="__main__":main()
