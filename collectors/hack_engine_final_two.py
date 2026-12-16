"""Final two-case evidence assessment; no new chain collection or route inference.

Documentary sources were retrieved by the editorial review. The absence of
a saved candidate receipt does not mean the transaction does not exist.
Stop assessment of this fixed corpus, not an exhaustive external search.
"""
import argparse,json,hashlib
from collections import Counter
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from collectors.hack_engine import connect,encode,dump
from collectors.hack_seed_inventory import R

def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 def read(n):return json.loads((o/n).read_text())
 c=connect(a.db,True)
 ledger={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 inv={v["row"]:v for v in read("unified-case-inventory.json")}
 manifest=json.loads((R/"final-audit/final-two-documentary-review-dec11.json").read_text())
 src={v["row"]:v for v in manifest["cases"]}
 residual={k for k in inv if ledger["windows",k]["status"]=="open"}
 assert residual==set(src)=={"252","1242"}
 assert all({k for k in inv if ledger[s,k]["status"]=="open"}==residual for s in ("metrics","routes"))
 tool={v["row"]:v for v in read("tool-observation-draft.json")}
 plan=read("window-plan.json")["all"];assert not residual & {v["row"] for v in plan}
 report=[];decisions=[]
 for k in sorted(residual):
  assert inv[k]["scope"]=="include_final" and ledger["roles",k]["status"]=="closed_limited" and ledger["roles",k]["attempts_logged"]==3
  n=0;cached=0;tasks=0
  for rr in c.execute("SELECT payload FROM candidate WHERE row=?",(k,)):
   v=json.loads(rr[0]);h=v.get("hash",v.get("transaction_id"));ch=v["chain"]
   if c.execute("SELECT 1 FROM tx WHERE row=? AND chain=? AND hash=?",(k,ch,h)).fetchone():continue
   n+=1;cached+=bool(c.execute("SELECT 1 FROM raw_call WHERE chain=? AND identity=?",(ch,h)).fetchone());tasks+=bool(c.execute("SELECT 1 FROM task WHERE row=? AND chain=? AND hash=?",(k,ch,h)).fetchone())
  assert n==src[k]["candidate_source"]["candidate_mentions"] and cached==tasks==0
  obs=list(c.execute("SELECT o.payload FROM task q JOIN observation o ON q.id=o.task_id WHERE q.row=? AND q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'",(k,)))
  dates=Counter();refs=0
  for rr in obs:
   v=json.loads(rr[0]);ts=v["timestamp"];assert type(ts)==int
   z=datetime.fromtimestamp(ts,timezone.utc)
   dates[z.date().isoformat() if k=="252" else z.astimezone(ZoneInfo("Asia/Seoul")).date().isoformat()]+=1
   for h in v["evidence_sha256"]:
    b=c.execute("SELECT payload FROM raw_blob WHERE sha=?",(h,)).fetchone();assert b and hashlib.sha256(b[0].encode()).hexdigest()==h;refs+=1
  if k=="252":
   assert dates=={"2024-10-14":1}
   assert date.fromisoformat(next(iter(dates)))>date.fromisoformat(src[k]["incident_date"])+timedelta(days=4)
   late=1;reason="Retained execution is outside the incident window established by the independently reported June incident date; two documentary candidates are explicitly late in the source, while two have no individually verified date. None establishes an eligible original asset position."
  else:
   assert dates=={"2025-11-27":10}
   late=0;reason="Ten retained executions agree with the local incident day, but remain source-role-only. The additional candidate is explicitly described as suspected in the retrieved source, with no saved execution proof. No independently attributed original asset position is established."
  states=Counter(r[0] for r in c.execute("SELECT status FROM tx WHERE row=?",(k,)))
  assert states=={"source_role_only":len(obs)}
  assert all(c.execute("SELECT count(*) FROM "+t+" WHERE row=?",(k,)).fetchone()[0]==0 for t in ("token_window","share_window","utxo_metric","metric_regression"))
  assert not tool[k]["corroborated_day_positive_categories"] and not tool[k]["other_reviewed_role_labels_pending_reverification"]
  report.append({"row":k,"name":inv[k]["name"],"scope":"include_final","verified_execution_records":len(obs),"raw_references_checked":refs,"retained_records_outside_window_in_publication_view":late,"unmatched_documentary_candidates":n,"candidate_source_mentions_reviewed":n,"candidate_receipts_verified_this_pass":0,"candidate_cached_execution_records":cached,"candidate_tasks":tasks,"source_reported_late_candidate_count":src[k]["candidate_source"]["explicit_late_source_dates"],"candidate_date_not_independently_verified_count":n,"selected_windows":0,"eligible_metrics":0,"strict_tool_state":"unknown","qualification":reason})
  attempts=[
   {"method":"independent_incident_scope_and_date_review","source":"; ".join(x["url"] for x in src[k]["incident_sources"]),"result":"Incident date and reported loss threshold corroborated; dollar estimates do not provide a reconciled token denominator."},
   {"method":"recorded_candidate_source_context_review","source":src[k]["candidate_source"]["url"],"result":src[k]["candidate_source"]["finding"]+" Documentary source mentions are not new verified receipts."},
   {"method":"retained_execution_time_and_measurement_prerequisite_review","source":"final-two-evidence-assessment.json; store.sqlite; window-plan.json","result":f"{len(obs)} execution records and {refs} raw references checked; no eligible measured position. {n} documentary candidates have no saved exact execution or task entry. No new chain retrieval."}]
  for s,impact in (("windows","No original-position balance estimate; all unmeasured components remain unknown."),("metrics","No new branch or incident timing; unknown is not zero or censoring."),("routes","No verified strict tool occurrence or absence. No investigation of later destinations.")):
   assert ledger[s,k]["status"]=="open" and ledger[s,k]["attempts_logged"]==0
   decisions.append({"stage":s,"unit":k,"status":"closed_limited","reason":reason+" Terminal assessment of the fixed retained corpus after three distinct documentary and evidence checks. This is an explicit decision to stop this study's assessment, not exhaustion of every potential external receipt or balance retrieval.","impact":impact,"evidence":["final-two-documentary-review-dec11.json","final-two-evidence-assessment.json","window-plan.json"],"attempts":attempts})
 assert sum(v["unmatched_documentary_candidates"] for v in report)==5 and sum(v["verified_execution_records"] for v in report)==11 and len(decisions)==6
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 summary={"cases":2,"verified_retained_executions":11,"retained_execution_excluded_in_publication_view":1,"documentary_candidates_reviewed":5,"new_verified_candidate_receipts":0,"source_reported_late_candidates":2,"new_measurements":0,"new_tool_positives":0,"new_stage_decisions":dict(Counter(d["stage"] for d in decisions)),"remaining_open_incident_assessments":0,"final_qa_approved":False}
 dump(o/"final-two-evidence-assessment.json",{"summary":summary,"cases":report,"qualification":"Bounded evidence assessment only. Raw candidate verification remains incomplete; no claim of exhaustive research or complete routes. Lykke date correction is a publication overlay, not mutation of the retained canonical time field."})
 dump(o/"final-two-evidence-decisions.json",{"decisions":decisions})
 print("FINAL_TWO "+encode(summary))
if __name__=="__main__":main()
