"""Reconcile the final fifteen retained cases without new chain collection."""
import argparse,json,hashlib
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,dump
from collectors.hack_seed_inventory import R

def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;c=connect(a.db,True)
 def read(n):return json.loads((o/n).read_text())
 u={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 m={v["row"]:v for v in read("remaining-twenty-scope-review.json")}
 tools={v["row"]:v for v in read("tool-observation-draft.json")}
 src=json.loads((R/"final-audit/final-fifteen-source-review-dec11.json").read_text())
 reports={v["row"]:v for v in src["sources"]}
 rows={k for (s,k),v in u.items() if s=="windows" and v["status"]=="open"}
 assert rows==set(reports) and len(rows)==15
 assert all({k for (s,k),v in u.items() if s==stage and v["status"]=="open"}==rows for stage in ("metrics","routes"))
 raw={r["sha"] for r in c.execute("SELECT sha,payload FROM raw_blob") if hashlib.sha256(r["payload"].encode()).hexdigest()==r["sha"]};assert len(raw)==5718
 prior=read("remaining-role-operator-source-audit.json")
 audit=[];decisions=[]
 for k in sorted(rows,key=int):
  v=m[k];source=reports[k];roles=Counter();states=Counter();refs=events=0
  rr=list(c.execute("SELECT t.status,t.payload,o.payload AS obs FROM tx t JOIN task q ON (t.row,t.chain,t.hash)=(q.row,q.chain,q.hash) JOIN observation o ON o.task_id=q.id WHERE t.row=? AND q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'",(k,)))
  for r in rr:
   x=json.loads(r["payload"]);d=json.loads(r["obs"]);rrefs=d["evidence_sha256"];assert rrefs and all(h in raw for h in rrefs);refs+=len(rrefs);roles.update(x.get("reviewed_roles",[]));states[r["status"]]+=1;events+=len(d.get("transfers",[]))
  assert len(rr)==v["verified_ledger_records"]
  z={"row":k,"name":v["name"],"year":v["year"],"source":source,"verified_execution_records":len(rr),"evidence_refs":refs,"reviewed_role_counts":dict(roles),"execution_status_counts":dict(states),"decoded_token_event_count":events,"prior_scope_review":v,"strict_incident_metric":"unknown","disposition":"open"}
  if k in {"306","1122"}:
   assert not any(v[x] for x in ("initial_debit_records","recorded_candidates","unmatched_selected_plans","incomplete_selected_windows","eligible_scoped_metric_records","reconciled_token_windows","matched_legacy_components"))
   assert not tools[k]["other_reviewed_role_labels_pending_reverification"] and not tools[k]["corroborated_day_positive_categories"]
   if k=="306":
    assert roles=={"initial_exploit_execution":1} and states=={"reviewed_separate_role":1} and events==54
    assert any(q.get("exact_identifier_match") and q.get("body_sha256") and q.get("context") for s in prior if s["row"]==k for q in s.get("prior_source_results",[])+s.get("new_source_results",[])+s.get("operator_domain_review",[]))
    reason="Complex retained initial execution; operator reports incident-level theft estimate but no separately reconciled initial asset lot in current store."
   else:
    assert roles=={"copycat_withdrawal":2,"preparation":2} and states["role_unresolved"]==1
    assert u["roles",k]["status"]=="closed_limited" and u["roles",k]["attempts_logged"]==3
    reason="Principal execution remains role-unresolved in retained ledger; subsequent copycat and preparation records do not establish the principal original asset lot."
   methods=[{"method":"incident_report_scope_check","source":source["url"],"result":source["finding"]+" Public excerpt reviewed; full original report body not archived."},{"method":"retained_execution_evidence_check","source":"final-fifteen-evidence-audit.json; store.sqlite","result":str(len(rr))+" retained execution records verified against raw evidence links; role counts "+encode(dict(roles))+". No separately attributed initial lot established."},{"method":"selected_measurement_prerequisite_check","source":"remaining-twenty-scope-review.json; final-fifteen-evidence-audit.json","result":"No retained original-position measurement, eligible metric, outstanding selected plan or candidate. Cannot establish a denominator from the fixed retained evidence."}]
   for stage,impact in (("windows","Original asset quantity and coverage unknown."),("metrics","Unknown incident timing; no inferred zero or censoring."),("routes","Retain unknown strict tool states; no new occurrence or verified absence asserted.")):
    assert u[stage,k]["status"]=="open" and u[stage,k]["attempts_logged"]==0
    decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":reason+" Limited acceptance of retained evidence under bounded study design; additional evidence may exist.","impact":impact,"evidence":[source["url"],"final-fifteen-evidence-audit.json","remaining-twenty-scope-review.json"],"attempts":methods})
   z["disposition"]="closed_limited_retained_scope"
  audit.append(z)
 assert len(decisions)==6 and sum(v["verified_execution_records"] for v in audit)==113 and sum(v["evidence_refs"] for v in audit)==232
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 summary={"reviewed_cases":15,"verified_execution_records":113,"raw_evidence_references_checked":232,"public_source_cases":15,"full_report_bodies_archived":0,"limited_cases":2,"new_stage_decisions":dict(Counter(d["stage"] for d in decisions)),"remaining_open_cases":13,"new_chain_measurements":0,"new_tool_positives":0,"rpc_requests":0,"final_qa_approved":False}
 dump(o/"final-fifteen-evidence-audit.json",{"summary":summary,"records":audit});dump(o/"final-fifteen-decisions.json",{"decisions":decisions});print("FINAL_FIFTEEN "+encode(summary))
if __name__=="__main__":main()
