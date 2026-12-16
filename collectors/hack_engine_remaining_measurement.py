"""Acceptance of already retained scoped evidence, preserving all unknowns.

No network queries, new identifiers, address discovery or transaction tracing.
Check the entire open window/metric queue and distinguish schema mismatches
from actual missing measurement prerequisites.
"""
import argparse,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import CLOSED
LABELS=("first","t70","t80","t90","t100")
def read(o,n):return json.loads((o/n).read_text())
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 u={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 mx={v["row"]:v for v in read(out,"dependent-stage-case-matrix.json")}
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 assert len(mx)==145 and set(mx)==set(inv)==set(tools)
 openrows={k for k in mx if u["windows",k]["status"]=="open" or u["metrics",k]["status"]=="open"};assert len(openrows)==36
 assert sum(u["routes",k]["status"]=="open" for k in mx)==46
 plans=defaultdict(list)
 for v in read(out,"window-plan.json")["all"]:plans[v["row"]].append(v)
 records=defaultdict(lambda:defaultdict(list))
 for tab in ("token_window","share_window","utxo_metric","metric_regression"):
  for r in c.execute("SELECT * FROM "+tab):
   records[r["row"]][tab].append(json.loads(r["payload"]))
 obs={(r["row"],r["chain"],r["hash"]):json.loads(r["payload"]) for r in c.execute("SELECT q.row,q.chain,q.hash,o.payload FROM task q JOIN observation o ON o.task_id=q.id WHERE q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'")}
 tx=defaultdict(list)
 for t in c.execute("SELECT * FROM tx"):
  v=json.loads(t["payload"]);o=obs.get((t["row"],t["chain"],t["hash"]),{})
  n=c.execute("SELECT count(*) FROM raw_call WHERE chain=? AND method='eth_getTransactionByHash' AND identity=?",(t["chain"],t["hash"])).fetchone()[0]
  tx[t["row"]].append({"chain":t["chain"],"hash":t["hash"],"roles":v.get("reviewed_roles",[]),"operation":o.get("operation"),"verified_receipt":bool(o.get("evidence_sha256")),"decoded_transfer_count":len(o.get("transfers",[])),"cached_native_transaction_records":n})
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 def validate_metric(m):
  for label in LABELS:
   q=m["crossings"][label];lo=q.get("earliest_seconds");hi=q.get("latest_seconds")
   assert q["status"] in {"block_timestamp_exact","same_block","interval","right_censored","crossing_not_proven","fee_excluded_threshold_not_reached"}
   assert all(type(x)==int and 0<=x<=259200 for x in (lo,hi) if x is not None)
   assert lo is None or hi is None or lo<=hi
   if q["status"] in {"same_block","block_timestamp_exact"}:assert lo is not None and lo==hi
   if q["status"]=="interval":assert lo is not None and hi is not None
   if q["status"]=="right_censored":assert lo is None and hi is None
 decisions=[];audit=[];why=Counter();status={k:v["status"] for k,v in u.items()}
 def accept(stage,k,reason,impact,refs,method,blocker):
  assert status[stage,k]=="open" and u[stage,k]["attempts_logged"]==0
  decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":reason,"impact":impact,"evidence":refs+["remaining-measurement-audit.json"],"structural_blocker":blocker,"attempts":[{"method":method,"source":"remaining-measurement-audit.json; "+"; ".join(refs),"result":reason}]})
  status[stage,k]="closed_limited"
 for k in sorted(openrows,key=int):
  a=mx[k];r=records[k];initial=[t for t in tx[k] if set(t["roles"])&{"initial_debit","initial_pegout_release","initial_extraction_swap","initial_exploit_execution","copycat_withdrawal","escrow_debit_recipient_role_open","unauthorized_bridge_issuance_not_realized_loss"}]
  native=[t for t in initial if t["operation"]=="other_or_native_trace_needed" and not t["decoded_transfer_count"] and not t["cached_native_transaction_records"] and t["verified_receipt"]]
  good=[v for v in r["token_window"] if v["status"]=="reconciled"]
  for v in good:
   assert v["balance_reconciled"] and int(v["opening_raw"])+int(v["incoming_raw"])-int(v["outgoing_raw"])==int(v["closing_raw"])
  reason=None;refs=[];blocker=None;metric_reason=None
  if k in {"381","265"}:
   assert len(r["utxo_metric"])==1 and not a["recorded_candidates"] and not plans[k]
   v=r["utxo_metric"][0];assert v["status"]=="verified" and v["metric_eligible"]
   assert int(v["anchor_raw"])==sum(int(v[x]) for x in ("external_exit_raw","fee_raw","retained_selected_lot_raw"))
   refs_hash=v["anchor_evidence"]+[x for s in v["steps"] for x in s["evidence_sha256"]]
   assert refs_hash and all(c.execute("SELECT 1 FROM raw_blob WHERE sha=?",(h,)).fetchone() for h in refs_hash)
   assert len(initial)==1 and initial[0]["operation"]=="bitcoin_utxo_transaction" and initial[0]["verified_receipt"]
   validate_metric(v);reason="utxo_scoped_measurement";refs=["utxo-first-exit-metrics.json","acceptance-metric-qa.json"];blocker="Selected UTXO accounting is verified, but full incident address history and 72-hour completeness are not established by this evidence.";metric_reason="Five retained selected-UTXO crossing states validated; no whole-incident metric or censoring inferred."
  elif k=="540":
   assert len(plans[k])==1 and len(r["share_window"])==1 and not a["recorded_candidates"]
   v=r["share_window"][0];p=plans[k][0];assert v["status"]=="reconciled" and v["metric_eligible"]
   assert v["prior_window"]["id"]==p["id"] and v["prior_window"]["status"]=="incomplete"
   assert all(p[x]==v[x] for x in ("asset","wallet","start","end"))
   assert int(v["opening_shares_raw"])+int(v["incoming_shares_raw"])-int(v["outgoing_shares_raw"])==int(v["closing_shares_raw"]) and int(v["residual_shares_raw"])==0
   validate_metric(v["metric"]);reason="superseded_token_accounting";refs=["steth-share-window.json","acceptance-metric-qa.json"];blocker="The failed token-unit record is superseded by a reconciled share-unit record for the identical selected scope; the rest of the incident remains outside that scope.";metric_reason="Verified share-denominated branch metric retained separately from token amounts and whole-incident timing."
  elif k=="1077":
   w=canon["ostium_72h_window"];assert w["balance_reconciled"] and int(w["opening_raw"])+int(w["incoming_raw"])-int(w["outgoing_raw"])==int(w["closing_raw"])
   v=[x for x in r["metric_regression"] if x["branch"]=="ostium_sequential" and x["status"]=="matched"];assert len(v)==1
   assert int(v[0]["metric"]["closing_raw"])==int(w["closing_raw"]) and not plans[k] and not a["recorded_candidates"]
   validate_metric(v[0]["metric"]);reason="retained_net_component";refs=["metric-regression.json","acceptance-metric-qa.json"];blocker="Verified selected net-credit accounting does not establish all incident assets or exact incident onset.";metric_reason="Retain validated selected net-credit metrics; any broader denominator or start remains unknown."
  elif k in {"100","414","1224","1384"}:
   assert u["roles",k]["status"]=="closed_limited" and u["roles",k]["attempts_logged"]==3 and not a["recorded_candidates"]
   covered={(v["chain"],x["hash"]) for v in good for x in v["anchors"]}
   missing=[t for t in initial if (t["chain"],t["hash"]) not in covered]
   assert missing and all(t in native for t in missing) and not (set(x["id"] for x in plans[k])-set(v["id"] for v in good))
   assert not any(v["status"]!="reconciled" for v in r["token_window"])
   for v in good:validate_metric(v["metric"])
   reason="native_quantity_prerequisite_missing";refs=["closeout-ledger.json","remaining-role-operator-source-audit.json","window-plan.json","acceptance-metric-qa.json"];blocker="Uncovered original components have retained receipt evidence but no decoded asset movement or cached native transaction record. The upstream role review exhausted its three documented methods; the missing native quantity is not established in retained evidence. This is a study-scope limit, not a claim that other data cannot exist."
   metric_reason="Existing measured token branches are preserved where present. No incident-wide metric or unmeasured native component time is inferred."
  if reason:
   detail="Existing scoped evidence accepted after arithmetic, schema and prerequisite checks: "+reason+". "+blocker
   accept("windows",k,detail,"Only the already verified measurement scope is retained. Unknown balances remain unknown.",refs,"retained_measurement_scope_review",blocker)
   accept("metrics",k,metric_reason,"No invented numerical values; branch results and unknown incident-wide timing are separated.",refs,"retained_metric_scope_review",blocker)
   if status["routes",k]=="open" and not tools[k]["other_reviewed_role_labels_pending_reverification"] and not a["recorded_candidates"]:
    accept("routes",k,"Terminal selected-scope review; retained partial observation or unknown state only. Existing draft tool observations retain their qualification.","No new tool occurrence, verified absence or complete route asserted.",refs+["tool-observation-draft.json"],"retained_coverage_review",blocker)
  elif a["recorded_candidates"]:reason="recorded_candidate_requires_review"
  elif a["incomplete_selected_windows"] or a["unreconciled_planned_positions"]:reason="unreconciled_or_unmatched_selected_plan"
  elif not a["known_anchor_transaction_count"]:reason="initial_execution_quantity_not_established"
  else:reason="uncovered_initial_component_requires_review"
  why[reason]+=1
  audit.append({"row":k,"name":inv[k]["name"],"review_disposition":reason,"initial_execution_records":len(initial),"receipt_only_native_records":len(native),"retained_reconciled_token_windows":len(good),"recorded_candidates":a["recorded_candidates"],"stage_statuses":{s:status[s,k] for s in ("windows","metrics","routes")},"qualification":"Current retained evidence only; no new movement or tool observation."})
 assert len(audit)==36
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"remaining-measurement-audit.json",audit);dump(out/"remaining-measurement-decisions.json",{"decisions":decisions})
 stats={"reviewed_cases":len(audit),"case_dispositions":dict(why),"new_stage_decisions":dict(Counter(x["stage"]+":"+x["status"] for x in decisions)),"remaining_open":dict(Counter(s for (s,k),v in status.items() if v=="open")),"new_measurements":0,"new_tool_observations":0,"rpc_requests":0}
 dump(out/"remaining-measurement-summary.json",stats);print("MEASUREMENT_ACCEPTANCE "+encode(stats))
if __name__=="__main__":main()
