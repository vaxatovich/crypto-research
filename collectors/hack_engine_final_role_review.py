"""Final bounded review of the 26 remaining economic-role cases.

Only retained canonical execution and source context are evaluated. No new
transactions, RPC requests, route discovery or post-theft tool attribution.
"""
import argparse,json
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm
from collectors.hack_engine_closeout import ROLE_OK
from collectors.hack_seed_inventory import R

SOURCE=R/"batch-input/final-role-source-review-dec10.json"
USDC="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
def key(v):return (str(v["row"]),v["chain"],v["hash"])
def read(out,n):return json.loads((out/n).read_text())
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;c=connect(a.db)
 close={(v["stage"],v["unit"]):v for v in read(out,"closeout-ledger.json")}
 openrows={k for (s,k),v in close.items() if s=="roles" and v["status"]=="open"}
 assert len(openrows)==26
 source=json.loads(SOURCE.read_text());reports={v["row"]:v for v in source["reports"]};assert set(reports)==openrows
 old={key(v):v for v in read(out,"remaining-role-operator-source-audit.json")}
 diagnostic={key(v) for v in read(out,"remaining-role-diagnostic.json")};assert len(diagnostic)==188
 assert not read(out,"bounded-role-review.json") and not read(out,"bounded-role-review-errors.json") and not read(out,"bounded-role-crosscheck.json")
 outside={key(v) for v in c.execute("SELECT row,chain,hash FROM research_time_scope WHERE status='definitely_after_72h'")}
 obs={key(v):json.loads(v["payload"]) for v in c.execute("SELECT t.row,t.chain,t.hash,o.payload FROM task t JOIN observation o ON o.task_id=t.id WHERE t.stage='decode_receipt' AND t.state='verified' AND o.status='verified'")}
 tx=list(c.execute("SELECT * FROM tx ORDER BY row,chain,hash"));baseline={key(t):t["status"] for t in tx}
 results=[];holds=[];cases=defaultdict(list);reasons=Counter()
 for t in tx:
  k=key(t);row,ch,h=k
  if row not in openrows or t["status"] in ROLE_OK or k in outside:continue
  assert k in diagnostic and k in old and k in obs
  v=json.loads(t["payload"]);o=obs[k];z=old[k]
  assert o.get("evidence_sha256")
  ts=o["timestamp"];dt=datetime.fromtimestamp(ts,timezone.utc).isoformat()
  rs=z["prior_source_results"]+z["new_source_results"]+z.get("operator_domain_review",[])
  exact=[r for r in rs if r.get("exact_identifier_match")]
  ctx=" ".join(s for r in exact for s in r.get("context",[])).casefold()
  ref=reports[row];role=None;why=None;refs=o["evidence_sha256"]
  try:
   if row=="264":
    assert ch=="solana" and "funded with 5 million usdc" in ctx
    assert o["execution_success"] is True and dt.startswith("2022-10-11")
    es=o["token_deltas"];assert len(es)==2
    assert all(e["mint"]==USDC and e["decimals"]==6 for e in es)
    ds=[int(e["delta_raw"]) for e in es];assert sum(ds)==0 and 4999998000000<=max(ds)<=5000000000000
    role="preparation_funding";why="Corrected erroneous USDC mint constant using issuer registry. Exact retained source and balanced USDC deltas agree; funding is separate from subsequent stolen proceeds."
   elif row=="623":
    assert ch=="ethereum" and h==source["hedgey_exact"] and dt=="2024-04-19T07:06:47+00:00"
    data,st,refs=evm_receipt(c,ch,h);assert st=="verified"
    r,when=data;assert when==ts and int(r["status"],16)==1 and decode_evm(ch,r)["transfers"]
    role="initial_exploit_execution";why="Exact operator-linked successful execution; not a separately proven net debit denominator."
   elif row=="880":
    assert ch=="ethereum" and dt=="2021-04-19T10:26:19+00:00" and "hacker conducts the malicious transaction" in ctx
    data,st,refs=evm_receipt(c,ch,h);assert st=="verified"
    r,when=data;assert when==ts and int(r["status"],16)==1 and decode_evm(ch,r)["operation"]=="direct_erc20_transfer"
    role="initial_exploit_execution";why="Exact secondary source links execution, and operator confirms incident and token theft; no net loss or further use attributed."
   elif row=="306":
    assert ch=="ethereum" and dt.startswith("2022-04-17T12:24:") and "approve their own proposals" in ctx
    data,st,refs=evm_receipt(c,ch,h);assert st=="verified"
    r,when=data;assert when==ts and int(r["status"],16)==1 and decode_evm(ch,r)["transfers"]
    role="initial_exploit_execution";why="Exact secondary reference and operator's incident time corroborate execution. The recorded gross token events are not net stolen value."
   elif row=="823":
    assert ch=="bsc" and dt.startswith("2020-08-29") and "sample handlepackage payload" in ctx
    role="unrelated_historical_source_example";why="Source describes an illustrative historical example two years before the October 2022 incident. Preserve record but do not treat it as associated economic movement."
  except (AssertionError,KeyError,ValueError,TypeError) as e:
   role=None;holds.append({"row":row,"reason":"Role test did not pass: "+(str(e) or type(e).__name__)})
  record={"row":row,"chain":ch,"hash":h,"prior_status":t["status"],"canonical_execution_verified":True,"verified_timestamp":ts,"operation_class":o.get("operation"),"existing_exact_source_count":len(exact),"source_report":ref["source"],"source_review_result":ref["result"],"source_manifest_sha256":digest(SOURCE.read_bytes()),"disposition":"unknown","receipt_refs":refs}
  if role:
   record.update(disposition="reviewed_separate_role",role=role,reason=why)
   updated={**v,"status":"reviewed_separate_role","reviewed_roles":sorted(set(v.get("reviewed_roles",[]))|{role}),"additional_review":(v.get("additional_review") or [])+[record]}
   c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",("reviewed_separate_role",encode(updated),*k))
   c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([*k,"final_role_review_dec10_v1"])),*k,encode({**record,"prior_payload":v})))
   results.append(record)
  else:
   # Precise unknown reason by observed data class. Source context and
   # transaction execution are independently checked, but not conflated.
   if row=="862":reason="source_chronology_and_attribution_conflict"
   elif row=="252":reason="reported_later_record_outside_observation_period"
   elif row=="1198":reason="issuance_observed_not_verified_theft_of_existing_assets"
   elif row=="1043":reason="source_date_conflict_or_unverified_native_role"
   elif o.get("operation")=="other_or_native_trace_needed":reason="native_or_internal_value_role_not_established"
   elif ch in {"bitcoin","stellar","tron"}:reason="network_execution_without_sufficient_role_reconciliation"
   else:reason="economic_role_or_asset_lineage_not_established"
   record["reason"]=reason;reasons[reason]+=1
  cases[row].append(record)
 assert set(cases)==openrows
 decisions=[];support=0
 for k,rr in sorted(cases.items()):
  unresolved=[v for v in rr if v["disposition"]=="unknown"]
  if not unresolved:support+=1;continue
  assert close["roles",k]["attempts_logged"]==0
  methods=[
   {"method":"cached_receipt_nonmovement_screen","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48460640667; remaining-role-diagnostic.json","result":"All remaining records were part of the 188-record bounded receipt screen; no additional nonmovement assignment was established."},
   {"method":"reconciled_branch_evidence_crosscheck","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48531621727; bounded-role-crosscheck.json","result":"The same queue was checked against reconciled movement evidence; no promotion was established."},
   {"method":"final_record_specific_source_and_execution_review","source":reports[k]["source"]+"; final-role-review-records.json; remaining-role-operator-source-audit.json","result":"Reviewed all "+str(len(rr))+" remaining records with verified execution and retained context. "+reports[k]["result"]+" Remaining unresolved: "+encode(dict(Counter(v["reason"] for v in unresolved)))+"."}]
  decisions.append({"stage":"roles","unit":k,"status":"closed_limited","reason":"All retained unresolved records were individually assessed by three documented bounded review methods; the remaining economic roles are unknown.","impact":"Keep original unresolved statuses and source/canonical evidence separate. Do not infer nonmovement, theft amount, post-theft tool use, or exhaustive source discovery. Recorded candidates remain in evidence.","evidence":["final-role-review-records.json","remaining-role-diagnostic.json","remaining-role-operator-source-audit.json",reports[k]["source"]],"attempts":methods})
 changed={key(v) for v in results}
 assert len(baseline)==c.execute("SELECT count(*) FROM tx").fetchone()[0]
 assert all(t["status"]==baseline[key(t)] for t in c.execute("SELECT row,chain,hash,status FROM tx") if key(t) not in changed)
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"final-role-review-records.json",[v for rr in cases.values() for v in rr]);dump(out/"final-role-review-decisions.json",{"decisions":decisions});dump(out/"final-role-review-holds.json",holds)
 stats={"cases_reviewed":len(cases),"records_reviewed":sum(map(len,cases.values())),"new_separate_role_decisions":len(results),"new_supported_cases_expected":support,"limited_cases":len(decisions),"unknown_records_preserved":sum(reasons.values()),"unknown_reasons":dict(reasons),"role_counts":dict(Counter(v["role"] for v in results)),"failed_tests":holds,"new_post_theft_observations":0,"rpc_requests":0}
 dump(out/"final-role-review-summary.json",stats);print("FINAL_ROLE_REVIEW "+encode(stats))
if __name__=="__main__":main()
