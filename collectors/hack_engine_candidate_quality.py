"""Quality-control pass: integrity and candidate identity reconciliation.

Do not modify the transaction ledger, infer new economic roles, retrieve
new chain data, or promote tool-use observations. Candidate records are
retained verbatim. Limited closure is possible only for verified duplicate
identities with terminal role decisions and no measurable initial position.
"""
import argparse,json,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import CLOSED

def read(p,n):return json.loads((p/n).read_text())
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 u={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 mx={v["row"]:v for v in read(out,"dependent-stage-case-matrix.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 assert len(inv)==145 and set(inv)==set(mx)==set(tools)
 raw={r["sha"] for r in c.execute("SELECT sha,payload FROM raw_blob") if hashlib.sha256(r["payload"].encode()).hexdigest()==r["sha"]}
 assert len(raw)==c.execute("SELECT count(*) FROM raw_blob").fetchone()[0]
 docs=list(c.execute("SELECT * FROM source_document"))
 assert all(hashlib.sha256(r["payload"].encode()).hexdigest()==r["sha256"] for r in docs)
 assert not c.execute("SELECT 1 FROM raw_call q LEFT JOIN raw_blob b ON q.sha=b.sha WHERE b.sha IS NULL").fetchone()
 obs={};refs=0
 for r in c.execute("SELECT q.row,q.chain,q.hash,o.payload FROM task q JOIN observation o ON o.task_id=q.id WHERE q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'"):
  v=json.loads(r["payload"]);rr=v["evidence_sha256"];assert rr and all(x in raw for x in rr);refs+=len(rr);obs[r["row"],r["chain"],r["hash"]]=v
 tx=defaultdict(list)
 for r in c.execute("SELECT * FROM tx"):
  k=(r["row"],r["chain"],r["hash"]);assert k in obs;tx[k[0]].append((r,json.loads(r["payload"])))
 assert sum(map(len,tx.values()))==len(obs)==537
 candidates=defaultdict(Counter);candidate_audit=defaultdict(list)
 for r in c.execute("SELECT * FROM candidate"):
  k=r["row"];v=json.loads(r["payload"]);h=v.get("hash",v.get("transaction_id"));key=(k,v.get("chain"),h)
  cat="identity_already_in_verified_ledger" if h and key in obs else "unmatched_transaction_identifier" if h else "non_transaction_candidate"
  candidates[k][cat]+=1
  candidate_audit[k].append({"candidate_id":r["id"],"identity_disposition":cat,"qualification":"Execution identity only; no new attribution."})
 counts=sum(candidates.values(),Counter());assert sum(counts.values())==44
 only={k for k,v in candidates.items() if v["identity_already_in_verified_ledger"] and not v["unmatched_transaction_identifier"] and not v["non_transaction_candidate"]}
 decisions=[];accepted=[];held=[]
 plans=read(out,"window-plan.json")["all"]
 for k in sorted(only,key=int):
  if not all(u[s,k]["status"]=="open" and u[s,k]["attempts_logged"]==0 for s in ("windows","metrics","routes")):
   held.append({"row":k,"reason":"not_an_open_three_stage_bundle"});continue
  assert u["identifiers",k]["status"]=="closed_supported"
  m=mx[k];role=u["roles",k]
  if role["status"] not in CLOSED or m["known_anchor_transaction_count"] or m["selected_balance_records"] or m["eligible_metric_records"] or any(v["row"]==k for v in plans) or m["incomplete_selected_windows"] or tools[k]["other_reviewed_role_labels_pending_reverification"] or tools[k]["corroborated_day_positive_categories"]:
   held.append({"row":k,"reason":"initial_position_or_other_substantive_review_required"});continue
  rr={x for _,v in tx[k] for x in v.get("reviewed_roles",[])}
  # Non-debit roles are expressly documented; unknown roles require
  # the exhausted three-method bounded review already in the ledger.
  if role["status"]=="closed_supported" and rr and rr<={"return","source_reported_control_change_not_debit"}:
   basis="Only previously reviewed return or administrative-control records exist; there is no verified initial debit."
  elif role["status"]=="closed_limited" and role["attempts_logged"]==3 and not rr:
   basis="All known unresolved execution records were reviewed under the exhausted three-method role budget; no attributable starting position was established."
  else:
   held.append({"row":k,"reason":"initial_role_not_resolved_by_existing_evidence"});continue
  assert len(tx[k])==candidates[k]["identity_already_in_verified_ledger"]
  accepted.append(k)
  blocker=basis+" All recorded transaction candidates match existing verified ledger identities; no unexamined selected position exists in the retained evidence. This is a finite-study evidence limitation, not proof that further evidence cannot exist."
  for stage,impact in (
   ("windows","Opening quantity and balance coverage unknown; no zero imputed."),
   ("metrics","No eligible incident or branch timing denominator; do not infer right censoring."),
   ("routes","Tool usage and unobserved movements remain unknown, not verified absent.")):
   decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":blocker,"impact":impact,"evidence":["candidate-identity-quality-audit.json","dependent-stage-case-matrix.json","closeout-ledger.json"],"structural_blocker":blocker,"attempts":[{"method":"verified_candidate_identity_and_measurement_prerequisite_audit","source":"candidate-identity-quality-audit.json; dependent-stage-case-matrix.json","result":blocker}]})
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"))
 assert not c.execute("SELECT 1 FROM tx GROUP BY chain,hash HAVING count(DISTINCT row)>1").fetchone()
 stats={"cases_reviewed":len(inv),"raw_blob_digests_verified":len(raw),"source_document_digests_verified":len(docs),"verified_execution_records":len(obs),"observation_evidence_references_checked":refs,"raw_call_records":c.execute("SELECT count(*) FROM raw_call").fetchone()[0],"economic_role_revisions":c.execute("SELECT count(*) FROM economic_role_revision").fetchone()[0],"candidate_partition":dict(counts),"cases_with_matching_candidate_identities":sum(v["identity_already_in_verified_ledger"]>0 for v in candidates.values()),"cases_with_unmatched_or_other_candidates":sum(v["unmatched_transaction_identifier"]+v["non_transaction_candidate"]>0 for v in candidates.values()),"only_matched_candidate_cases":len(only),"accepted_limited_cases":len(accepted),"new_stage_decisions":dict(Counter(x["stage"] for x in decisions)),"new_chain_records":0,"new_tool_observations":0,"independent_external_source_validation":"not established by integrity checks","final_qa_approved":False}
 c.close()
 dump(out/"candidate-identity-quality-audit.json",{"summary":stats,"case_candidate_counts":{k:dict(v) for k,v in candidates.items()},"candidate_audit":dict(candidate_audit),"accepted_limited_cases":accepted,"held":held})
 dump(out/"candidate-identity-quality-decisions.json",{"decisions":decisions})
 print("CANDIDATE_QA "+encode(stats))
if __name__=="__main__":main()
