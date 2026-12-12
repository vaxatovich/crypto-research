"""Bounded review of last five cases and publication missingness.

No new chain collection, identity expansion or route reconstruction.
External excerpts reviewed separately on 2026-12-11; full bodies not archived.
Close only the assessment of retained evidence for three cases. Two cases
with unexamined candidate identifiers remain open.
"""
import argparse,json,csv,hashlib
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,dump
from collectors.hack_seed_inventory import R

SOURCES={
 "880":[{"url":"https://medium.com/easify-network/easyfi-security-incident-66c02a277a91","finding":"Operator distinguishes USD 6m of pool deposits from 2.98m existing EASY tokens stolen."},{"url":"https://dn.institute/research/cyberattacks/incidents/2021-04-19-easyfi/","finding":"Secondary incident account corroborates the token theft and estimates total loss; it is not a reconciled balance series."}],
 "857":[{"url":"https://www.certik.com/zh-CN/blog/cashio-app-incident-analysis","finding":"CertiK reports roughly USD 52m stolen, separately from unauthorized issuance and later recovery."},{"url":"https://www.theblock.co/news/defi/2022-03-23-stablecoin-cashio-on-solana-exploited-for-28-million-in-infinite-mint-glitch-138934","finding":"Contemporaneous report estimates USD 52.8m loss; estimate is not a net-position balance series."}],
 "707":[{"url":"https://blog.indodax.com/volume-transaksi-melebihi-setengah-triliun-indodax-kembali-dominasi-pasar-kripto-indonesia-paska-insiden/","finding":"Operator confirms the September 11, 2024 security incident and service recovery."},{"url":"https://www.coindesk.com/markets/2024/09/11/indonesian-crypto-exchange-indodax-hacked-for-22m-pauses-activity-before-bigger-hit","finding":"Reports approximately USD 20m transferred from several wallets; the published incident estimate does not reconcile the two retained native-related records."}]
}
REASONS={
 "880":"One receipt-level token component and an operator report survive; other stolen assets and all subsequent balance coverage are unmeasured.",
 "857":"Five execution records include a reviewed initial extraction observation. Neither gross issuance nor the published dollar loss supplies a reconciled original-proceeds balance window.",
 "707":"Two reviewed initial records have verified execution, but their decoder explicitly requires native/trace evidence. No reconciled native quantity or balance series is retained."
}
EXPECTED={"880":(1,2,"direct_erc20_transfer"),"857":(5,10,"solana_balance_deltas"),"707":(2,4,"other_or_native_trace_needed")}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;c=connect(a.db,True)
 def read(n):return json.loads((o/n).read_text())
 inv={v["row"]:v for v in read("unified-case-inventory.json")}
 ledger={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 tool={v["row"]:v for v in read("tool-observation-draft.json")}
 effective=read("effective-metric-release-audit.json")
 primary=[k for k,v in inv.items() if v["scope"]=="include_final"]
 assert len(inv)==145 and len(primary)==139
 residual={k for k in inv if ledger["windows",k]["status"]=="open"}
 assert residual==set(SOURCES)|{"252","1242"}
 assert all({k for k in inv if ledger[s,k]["status"]=="open"}==residual for s in ("metrics","routes"))
 plan=read("window-plan.json")["all"]
 assert not residual & {x["row"] for x in plan}
 rows=[];decisions=[]
 for k in sorted(residual,key=int):
  rr=list(c.execute("SELECT o.payload FROM task q JOIN observation o ON q.id=o.task_id WHERE q.row=? AND q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'",(k,)))
  refs=[];ops=Counter()
  for r in rr:
   v=json.loads(r[0]);ops[v["operation"]]+=1;refs.extend(v["evidence_sha256"])
  for h in set(refs):
   b=c.execute("SELECT payload FROM raw_blob WHERE sha=?",(h,)).fetchone()
   assert b and hashlib.sha256(b[0].encode()).hexdigest()==h
  counts={t:c.execute("SELECT count(*) FROM "+t+" WHERE row=?",(k,)).fetchone()[0] for t in ("token_window","share_window","utxo_metric","metric_regression","candidate")}
  assert not any(counts[t] for t in ("token_window","share_window","utxo_metric","metric_regression"))
  z={"row":k,"name":inv[k]["name"],"verified_execution_records":len(rr),"verified_raw_references":len(refs),"operation_classes":dict(ops),"retained_measurement_counts":counts,"selected_plans":0,"disposition":"open"}
  if k in SOURCES:
   nr,nf,op=EXPECTED[k];assert len(rr)==nr and len(refs)==nf and ops=={op:nr} and counts["candidate"]==0
   assert not tool[k]["corroborated_day_positive_categories"] and not tool[k]["other_reviewed_role_labels_pending_reverification"]
   z.update(disposition="closed_limited_retained_evidence_assessment",sources=SOURCES[k],qualification=REASONS[k])
   attempts=[
    {"method":"published_incident_scope_review","source":"; ".join(q["url"] for q in SOURCES[k]),"result":"Published incident-level excerpts checked. "+" ".join(q["finding"] for q in SOURCES[k])},
    {"method":"verified_receipt_and_raw_reference_review","source":"final-five-retained-evidence-audit.json; store.sqlite","result":f"{nr} verified execution records, {nf} raw references rehashed. Retained execution is not a complete original-asset balance series."},
    {"method":"selected_measurement_availability_review","source":"window-plan.json; final-five-retained-evidence-audit.json","result":"No selected balance plan, reconciled window, UTXO metric, or historical regression is present. No value can be estimated from the retained measurement archive."}]
   for s,impact in (("windows","No reconciled original-position balance; unmeasured components explicitly unknown."),("metrics","No branch or incident-wide timing added; unknown is neither zero nor right censoring."),("routes","No strict tool occurrence or absence inferred; prior initial evidence preserved.")):
    assert ledger[s,k]["attempts_logged"]==0
    decisions.append({"stage":s,"unit":k,"status":"closed_limited","reason":REASONS[k]+" Bounded assessment of the retained dataset; no claim of exhausted external balance retrieval or technical impossibility.","impact":impact,"evidence":["final-five-retained-evidence-audit.json","window-plan.json"]+[q["url"] for q in SOURCES[k]],"attempts":attempts})
  else:
   gaps=next(v for v in effective["candidate_gaps"] if v["row"]==k)
   assert gaps["unmatched_candidates"]==({"252":4,"1242":1}[k]) and gaps["exact_match_in_two_saved_provider_check_logs"]==0
   z.update(unmatched_candidates=gaps["unmatched_candidates"],qualification="Candidate verification is not documented as exhausted. No terminal decision.")
  rows.append(z)
 # Recheck immutable catalog snapshots against the archived reconciliation.
 ca=json.loads((R/"final-audit/catalog-completeness-reconciliation-dec10.json").read_text())
 for f in ca["source_files"]:
  b=Path(f["path"]).read_bytes();sha=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest();assert sha==f["blob_sha"]
 def csvread(n):
  with (R/"final-audit"/n).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
 catalog=csvread("crypto-hacks-2020-2026.csv");subset=csvread("crypto-hacks-strict-subset.csv")
 ids={r["snapshot_row"] for r in catalog};subids={r["snapshot_row"] for r in subset}
 assert len(catalog)==len(ids)==1307 and len(subset)==len(subids)==145 and subids==set(inv) and subids<=ids
 outside={v["row"] for v in ca["unresolved_scope_queue"]};assert len(outside)==79 and outside<=ids and not outside&subids
 outsideyear=Counter(v["year"] for v in ca["unresolved_scope_queue"])
 # Missingness and selection sensitivity are coverage diagnostics, not
 # estimates of population prevalence or evidence of no tool use.
 annual=[]
 for y in range(2020,2027):
  ks=[k for k in primary if inv[k]["year"]==y];n=len(ks);assert n
  pnd=sum(v["year"]==y and v["scope"]=="pending" for v in inv.values())
  ident=sum(inv[k]["identifier_closeout"]=="closed_supported" for k in ks)
  m=sum(inv[k]["metric_observed"] for k in ks)
  both=sum(inv[k]["metric_observed"] and inv[k]["window_observed"] for k in ks)
  win=sum(inv[k]["window_observed"] for k in ks)
  numeric=next(v["cases_with_numeric_branch_metrics"] for v in effective["annual"] if v["year"]==y)
  assert m<=ident<=n and both<=min(m,win) and numeric<=m
  scenario=n+pnd+outsideyear[y]
  annual.append({"year":y,"primary_N":n,"verified_identifier_cases":ident,"scoped_metric_cases":m,"numeric_metric_cases":numeric,"scoped_balance_cases":win,"both_balance_and_metric_cases":both,"neither_balance_nor_metric_cases":n-(m+win-both),"identified_without_metric":ident-m,"pending_inside":pnd,"unadjudicated_outside_rows":outsideyear[y],"primary_metric_coverage_percent":round(100*m/n,2),"all_pending_rows_added_no_new_measurements_scenario_N":scenario,"scenario_metric_coverage_percent":round(100*m/scenario,2)})
 assert sum(v["primary_N"] for v in annual)==139 and sum(v["scoped_metric_cases"] for v in annual)==35 and sum(v["numeric_metric_cases"] for v in annual)==31 and sum(v["identified_without_metric"] for v in annual)==66 and sum(v["neither_balance_nor_metric_cases"] for v in annual)==103
 scenario=sum(v["all_pending_rows_added_no_new_measurements_scenario_N"] for v in annual);assert scenario==223
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 summary={"reviewed_residual_cases":5,"retained_evidence_cases_accepted_limited":3,"new_stage_decisions":dict(Counter(d["stage"] for d in decisions)),"remaining_open_cases":2,"new_chain_measurements":0,"new_tool_positives":0,"catalog_snapshot_rows":1307,"catalog_hashes_verified":2,"outside_unadjudicated_rows":79,"primary_N":139,"cases_with_verified_identifier":101,"identified_without_metric":66,"cases_with_metric":35,"cases_with_numeric_metric":31,"cases_with_neither_balance_nor_metric":103,"primary_metric_coverage_percent":round(3500/139,2),"all_pending_rows_added_no_new_measurements_scenario_N":scenario,"scenario_metric_coverage_percent":round(3500/scenario,2),"final_qa_approved":False}
 dump(o/"final-five-retained-evidence-audit.json",{"summary":summary,"cases":rows,"annual_missingness":annual,"qualification":"Three distinct retained-evidence assessment methods, not three new archival balance retrieval attempts. External source excerpts reviewed; full report bodies not archived. The sensitivity scenario adds unresolved rows mechanically and assumes no new measurements; neither a population count nor a true upper bound. Catalog completeness and strict annual trends not approved."})
 dump(o/"final-five-retained-evidence-decisions.json",{"decisions":decisions})
 with (o/"annual-missingness-and-selection-sensitivity.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print("FINAL_FIVE "+encode(summary));print("MISSINGNESS "+encode(annual))
if __name__=="__main__":main()
