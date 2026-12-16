"""Final-priority review of the 20 remaining selected-scope cases.

Retained evidence and explicitly re-read incident reports only. No new chain
queries, destination tracing, new tool positives or incident-wide timing.
All source statements below are paraphrased from the indicated public reports;
the current pass did not archive the complete response bodies.
"""
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import CLOSED

SCOPE={
"580":("https://www.certik.com/blog/wormhole-bridge-exploit-incident-analysis","The report distinguishes the Solana issuance incident from reserve movements. Retained selected accounting measures a WETH position only; other native reserve components and Solana coverage are not established."),
"1170":("https://www.elliptic.co/insights/477-million-in-unauthorized-transfers-from-ftx/","The incident involves multiple unauthorized outflows and separate transfers; retained measured USDT component is not the total stolen amount. Native and other positions remain unmeasured."),
"430":("https://medium.com/orbit-chain/official-statement-regarding-orbit-bridge-exploit-551928f3dc52","Operator describes theft of five assets from the Ethereum vault. Four retained token components are reconciled; the native ETH component is unmeasured. The operator's January 1 local date must not replace the retained UTC date without a timezone conversion."),
"278":("https://blog.penpiexyz.io/penpie-post-mortem-report-1ac9863b663a","Operator confirms the incident across Ethereum and Arbitrum. Eight selected Ethereum net-credit windows are reconciled. The Arbitrum initial component and unresolved attribution remain outside the measured scope."),
"416":("https://chainflip.io/blog/incident-report-vault-exploit-21-november-2026-part-1","Operator confirms theft from Bitcoin and Ethereum vaults. Two selected token windows are reconciled. Bitcoin history and other initial components are not measured by these records.")
}
HOLD={
"799":"Retained legacy measure is a downstream token component, not a verified initial incident denominator.",
"880":"Initial execution can now be independently corroborated as a component debit; no measured window.",
"1289":"Three previously attempted selected positions remain incomplete; failure is not successful balance coverage.",
"306":"Operator reports approximately USD 77m of non-Bean assets stolen, unlike the catalog gross estimate. Complex execution logs are not yet a reconciled original-asset lot.",
"823":"Issuance and realized loss require distinct accounting; prior tool labels remain unresolved for strict timing.",
"857":"Initial extraction observation exists, but no eligible balance window is retained.",
"1274":"Escrow debits and recipient economic roles remain distinct; no selected net original-proceeds denominator.",
"252":"Late record and four unmatched documentary candidates; no verified initial position.",
"590":"Existing two measured positions do not cover the complete current selected plan.",
"623":"Operator-linked first execution and exact receipt establish a component debit; no measured window.",
"707":"Native-related receipts and cached transaction records need an independent quantity/role reconciliation.",
"1122":"Copycat execution must not automatically be treated as original stolen proceeds; remaining role unknown.",
"1242":"Ten documentary identifiers match execution records, one remains unmatched; origin attribution unresolved.",
"413":"Recorded governance treasury transfer and non-transaction candidate require separate scope review.",
"1349":"Four Cardano initial debit records; candidate identities matched, but balance window and threshold sensitivity remain open."
}
def read(o,n):return json.loads((o/n).read_text())
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db,True)
 u={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 inv={v["row"]:v for v in read(out,"unified-case-inventory.json")}
 tools={v["row"]:v for v in read(out,"tool-observation-draft.json")}
 rows={k for k in inv if u["windows",k]["status"]=="open"};assert rows==set(SCOPE)|set(HOLD) and len(rows)==20
 assert all({k for k in inv if u[s,k]["status"]=="open"}==rows for s in ("metrics","routes"))
 plan=defaultdict(set)
 for w in read(out,"window-plan.json")["all"]:plan[w["row"]].add(w["id"])
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 legacy={w["branch"]:w for w in canon["branch_metric_audit"]["windows"]}
 obs=defaultdict(list)
 for t in c.execute("SELECT t.row,t.chain,t.hash,t.status,t.payload,o.payload AS observation FROM tx t JOIN task q ON (q.row,q.chain,q.hash)=(t.row,t.chain,t.hash) JOIN observation o ON q.id=o.task_id WHERE q.stage='decode_receipt' AND q.state='verified'"):
  if t["row"] in rows:obs[t["row"]].append((t,json.loads(t["payload"]),json.loads(t["observation"])))
 raw={r["sha"] for r in c.execute("SELECT sha FROM raw_blob")}
 decisions=[];audit=[];sources=[]
 for k in sorted(rows,key=int):
  invk=inv[k];rr=obs[k];anchors={(t["chain"],t["hash"]) for t,v,o in rr if "initial_debit" in v.get("reviewed_roles",[])}
  assert all(o.get("evidence_sha256") and all(x in raw for x in o["evidence_sha256"]) for _,_,o in rr)
  good={};cov=set();incomplete=0;eligible=0;excluded=0
  for r in c.execute("SELECT * FROM token_window WHERE row=?",(k,)):
   v=json.loads(r["payload"])
   if r["status"]!="reconciled":incomplete+=1;continue
   assert v["balance_reconciled"] and int(v["opening_raw"])+int(v["incoming_raw"])-int(v["outgoing_raw"])==int(v["closing_raw"])
   good[r["id"]]=v;cov.update((v["chain"],x["hash"]) for x in v["anchors"])
   if v.get("metric_eligible") and not any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[])):eligible+=1
   else:excluded+=1
  historic=[]
  for r in c.execute("SELECT * FROM metric_regression WHERE row=? AND status='matched'",(k,)):
   v=json.loads(r["payload"]);w=legacy[r["branch"]];assert not v.get("differences") and w["balance_status"]=="saved_window_reconciled"
   assert int(w["opening_raw"])+int(w["incoming_raw"])-int(w["outgoing_raw"])==int(w["closing_raw"])
   assert int(v["metric"]["closing_raw"])==int(w["closing_raw"])
   assert all(w[x+"_status"]==v["metric"]["crossings"][x]["status"] for x in ("first","t70","t80","t90","t100"))
   historic.append(r["branch"]);cov.update(("ethereum",h.lower()) for h in w["anchor_hashes"].split("|"));eligible+=1
  pending=plan[k]-set(good)
  z={"row":k,"name":invk["name"],"year":invk["year"],"verified_ledger_records":len(rr),"initial_debit_records":len(anchors),"initial_debit_identifiers_not_covered":len(anchors-cov),"reconciled_token_windows":len(good),"matched_legacy_components":len(historic),"eligible_scoped_metric_records":eligible,"conversion_only_or_ineligible_records":excluded,"unmatched_selected_plans":len(pending),"incomplete_selected_windows":incomplete,"recorded_candidates":invk["candidate_records"],"incident_wide_metric":"unknown"}
  if k in SCOPE:
   url,note=SCOPE[k]
   assert u["roles",k]["status"] in CLOSED and not invk["candidate_records"]
   assert not pending and not incomplete and (good or historic) and anchors-cov
   assert not tools[k]["other_reviewed_role_labels_pending_reverification"] and not tools[k]["corroborated_day_positive_categories"]
   assert z["eligible_scoped_metric_records"]==({"580":0,"1170":1,"430":4,"278":8,"416":2}[k])
   methods=[
    {"method":"public_incident_scope_reverification","source":url,"result":note+" Current report read; original body bytes not archived."},
    {"method":"retained_selected_balance_equations_and_plan_check","source":"remaining-twenty-scope-review.json; window-plan.json; metric-regression.json","result":str(len(good)+len(historic))+" existing selected accounting records pass balance reconciliation; no remaining unmatched selected plan. Unmeasured original components remain explicit."},
    {"method":"incident_vs_component_eligibility_review","source":"remaining-twenty-scope-review.json; acceptance-metric-qa.json; tool-observation-draft.json","result":"Retain "+str(eligible)+" eligible scoped metric records and "+str(excluded)+" excluded conversion or ineligible records. None establishes incident-wide timing, coverage or a new tool occurrence."}]
   for stage,impact in (("windows","Existing selected balances only; omitted assets and networks are unknown."),("metrics","Preserve scoped observations and exclude ineligible conversion-only measures. Whole-incident time and unmeasured denominators remain unknown."),("routes","Partial evidence is retained; strict first-72-hour tool categories remain unknown unless separately proven. No verified absence or complete route claimed.")):
    assert u[stage,k]["attempts_logged"]==0
    decisions.append({"stage":stage,"unit":k,"status":"closed_limited","reason":note+" The selected measurement plan has been completed; this accepts only existing scoped observations under the approved limited-coverage design, not a finding that additional external evidence is impossible.","impact":impact,"evidence":[url,"remaining-twenty-scope-review.json","window-plan.json","acceptance-metric-qa.json","tool-observation-draft.json"],"attempts":methods})
   z.update(disposition="closed_limited_selected_scope",scope_source=url,qualification=note)
  else:z.update(disposition="open",qualification=HOLD[k])
  audit.append(z)
 # Two initial source checks: verify matching source statements against
 # already retained receipts. They are corroboration records, not new
 # canonical role mutations, new anchors in a plan, or window measurements.
 for k,asset,quantity,dec,ts,url in [
  ("623","0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",1303910120000,6,1713510407,"https://medium.com/hedgey/hedgey-exploit-post-mortem-784e9860fd8d"),
  ("880","0x913d8adf7ce6986a8cbfee5a54725d9eea4f0729",1799990000000000000000000,18,1618827979,"https://medium.com/easify-network/easyfi-security-incident-pre-post-mortem-33f2942016e9")]:
  assert len(obs[k])==1
  t,v,o=obs[k][0];assert t["chain"]=="ethereum" and t["status"]=="reviewed_separate_role" and "initial_exploit_execution" in v["reviewed_roles"]
  assert o["timestamp"]==ts and len(o["transfers"])==1
  e=o["transfers"][0];assert e["asset"].lower()==asset and int(e["raw"])==quantity and e["from"].lower()!=e["to"].lower() and e["from"].lower()!="0x"+"0"*40
  if k=="623":assert t["hash"].lower()=="0x2606d459a50ca4920722a111745c2eeced1d8a01ff25ee762e22d5d4b1595739";basis="Exact initial execution linked by operator, reported approximate amount corroborated by the single retained transfer."
  else:assert e["to"].lower()=="0x83a2eb63b6cc296529468afa85dbde4a469d8b37";basis="Primary founder report names the recipient of stolen existing tokens; retained original-token transfer agrees. Independent incident chronology also identifies the execution. This is one component, not the entire reported amount."
  sources.append({"row":k,"source":url,"corroborating_source":"https://dn.institute/research/cyberattacks/incidents/2021-04-19-easyfi/" if k=="880" else None,"verified_receipt_component":True,"basis":basis,"raw_quantity":str(quantity),"decimals":dec,"scope":"initial component only; canonical role review remains pending; no time-to-tool or subsequent movement asserted"})
 assert len(audit)==20 and len(decisions)==15
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"remaining-twenty-scope-review.json",audit)
 dump(out/"remaining-twenty-source-corroboration.json",{"component_reviews":sources,"beanstalk_loss_qualification":{"source":"https://bean.money/blog/beanstalk-governance-exploit","reported_non_bean_stolen_usd_approx":77000000,"qualification":"Operator estimate, not reconstructed net quantity or replacement for all catalog loss concepts."}})
 dump(out/"remaining-twenty-decisions.json",{"decisions":decisions})
 print("REMAINING_TWENTY "+encode({"cases_reviewed":20,"limited_cases":5,"new_stage_decisions":dict(Counter(d["stage"] for d in decisions)),"accepted_reconciled_records":sum(v["reconciled_token_windows"]+v["matched_legacy_components"] for v in audit if v["row"] in SCOPE),"accepted_eligible_metric_records":sum(v["eligible_scoped_metric_records"] for v in audit if v["row"] in SCOPE),"source_corroborated_initial_components":len(sources),"still_open_cases":15,"new_chain_measurements":0,"new_tool_positives":0,"rpc_requests":0}))
if __name__=="__main__":main()
