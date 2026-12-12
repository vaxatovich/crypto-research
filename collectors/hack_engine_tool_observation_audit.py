"""Aggregate evidence classification, independent of route completeness.

No new chain queries or route discovery. Counts unique incident/category pairs,
not transaction counts. Existing role labels are reported separately unless
the underlying reconciled input or original-proceeds evidence is verified.
Calendar-date corroboration establishes a conservative observation bound, not
an exact incident onset or time to first use.
"""
import argparse,csv,json
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import ROLE_OK
DATE_SOURCES={
 "100":("2023-09-04",["https://www.fbi.gov/news/press-releases/fbi-identifies-lazarus-group-cyber-actors-as-responsible-for-theft-of-41-million-from-stakecom","https://www.beosin.com/resources/q3-2023-global-web3-security-report?lang=en-US"]),
 "414":("2023-11-22",["https://www.certik.com/blog/heco-bridge-exploit","https://www.theblock.co/news/regulation/2023-11-22-heco-bridge-appears-to-have-been-drained-for-86-6-million-264271"]),
 "1059":("2022-03-23",["https://conisec.com/incidents/ronin-bridge-validator-key-compromise-march-2022/","https://evbn.org/community-alert-ronin-validators-compromised-1678035622/"]),
 "1077":("2026-07-15",["https://www.theblock.co/news/ecosystems/2026-07-30-ostium-post-mortem-exploit-410122","https://teapawt.net/Ostium/article/2082540358219747422"])
}
ROLE_MAP={
 "post_theft_dex":"dex","post_event_swap":"dex","dex_aggregator_swap_usdc_to_native_eth":"dex",
 "post_theft_bridge":"bridge","post_event_bridge_debit":"bridge","post_event_bridge_credit":"bridge",
 "post_theft_lending":"lending","post_event_borrow":"lending","post_event_collateral_deposit":"lending",
 "curve_liquidity_deposit":"liquidity","curve_liquidity_withdrawal":"liquidity","post_theft_liquidity":"liquidity",
 "post_theft_psm":"stablecoin_conversion"
}
TOOLS=["dex","bridge","lending","liquidity","stablecoin_conversion","custodial_exchange","privacy_service","other"]
MOVEMENT={"reviewed_movement","branch_movement_bound_verified"}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True)
 c=connect(a.db,True)
 inc={r["row"]:r for r in c.execute("SELECT * FROM incident")};assert len(inc)==145
 inv={r["row"]:r for r in json.loads((out/"unified-case-inventory.json").read_text())}
 assert set(inv)==set(inc)
 obs={(r["row"],r["chain"],r["hash"]):json.loads(r["payload"]) for r in c.execute("SELECT q.row,q.chain,q.hash,o.payload FROM task q JOIN observation o ON q.id=o.task_id WHERE q.stage='decode_receipt' AND q.state='verified' AND o.status='verified'")}
 tx=defaultdict(list);labels=defaultdict(set);source_records=0;held=Counter()
 times={(r["row"],r["chain"],r["hash"]):r["status"] for r in c.execute("SELECT * FROM research_time_scope")}
 for r in c.execute("SELECT * FROM tx"):
  k=(r["row"],r["chain"],r["hash"]);v=json.loads(r["payload"]);tx[k[0]].append((r,v))
  if r["status"] not in MOVEMENT or k not in obs or times.get(k)=="definitely_after_72h":continue
  rr=set(v.get("reviewed_roles",[]));cats={ROLE_MAP[role] for role in rr if role in ROLE_MAP}
  if cats:
   source_records+=1
   labels[k[0]].update(cats)
 windows={r["id"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM token_window WHERE status='reconciled'")}
 classifications={r["id"]:json.loads(r["payload"]) for r in c.execute("SELECT * FROM downstream_classification WHERE category='pool_swap_input_matched'")}
 def date_corroborated(row,ts):
  if row not in DATE_SOURCES or type(ts)!=int:return False
  day,_=DATE_SOURCES[row]
  return datetime.fromtimestamp(ts,timezone.utc).date().isoformat()==day
 # The primary statistical unit is a unique case/category. The exact
 # branch-derived evidence supports only an occurrence, not complete use,
 # route ownership, total amount, frequency ranking or time to first use.
 positives=defaultdict(set);paired_count=Counter();audit=[]
 for r in c.execute("SELECT * FROM swap_settlement WHERE status='pool_input_output_matched'"):
  v=json.loads(r["payload"]);row=v["row"];w=windows.get(v["root_window"]);d=classifications.get(v["classification_id"])
  if not w or not d or not w.get("balance_reconciled"):
   held["missing_reconciled_input"]+=1;continue
  e=d["event"]
  if int(e["first_exit_lower_raw"])!=int(v["input"]["raw"]) or int(v["input"]["raw"])<=0 or int(v["output"]["raw"])<=0 or not v.get("receipt_refs") or not w["start"]<=v["timestamp"]<=w["end"]:
   held["input_or_identity_check_failed"]+=1;continue
  if not date_corroborated(row,v["timestamp"]):
   held["incident_day_unresolved"]+=1;continue
  if not date_corroborated(row,w["start"]):
   held["root_day_unresolved"]+=1;continue
  positives[row].add("dex");paired_count[row]+=1
  audit.append({"row":row,"category":"dex","tier":"reconciled_branch_paired_input_output_same_corroborated_incident_day","record_id":r["id"],"date_sources":DATE_SOURCES[row][1]})
 # Independent retained first-exit audit: positive original-proceeds input
 # is proven at the scoped group level, and canonical receipt decode confirms
 # each operation. Native output verification is explicitly not required for
 # an occurrence of a confirmed exchange interaction.
 canonical=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
 oa=canonical["ostium_first_exit_tool_audit"]
 ss=[v for v in oa["checks"] if v["role"]=="dex_aggregator_swap_usdc_to_native_eth"]
 assert len(ss)==oa["swaps"]==6
 matched=[]
 for v in ss:
  kk=[k for k in obs if k[0]=="1077" and k[2]==v["hash"]];assert len(kk)==1;k=kk[0];o=obs[k]
  if o.get("operation")=="dex_aggregator_swap" and o.get("evidence_sha256") and o.get("input_raw")==v["spent_usdc_raw"] and date_corroborated(k[0],o.get("timestamp")):matched.append(k)
 if len(matched)==len(ss) and oa["all_first_exits_operation_classified"] and int(oa["swap_input_original_lower_raw"])>0:
  positives["1077"].add("dex")
  audit.append({"row":"1077","category":"dex","tier":"reconciled_original_proceeds_input_group_same_corroborated_incident_day","record_id":"canonical:ostium_first_exit_tool_audit","date_sources":DATE_SOURCES["1077"][1]})
 else:held["original_proceeds_group_not_fully_matched"]+=1
 rows=[];coverage=Counter()
 for k,r in sorted(inc.items(),key=lambda x:(x[1]["year"],int(x[0]))):
  v=inv[k]
  initial=any(t["status"] in MOVEMENT and bool(set(p.get("reviewed_roles",[]))&{"initial_debit","initial_extraction_swap","initial_pegout_release"}) and (k,t["chain"],t["hash"]) in obs for t,p in tx[k])
  # Role labels by themselves do not prove a route. Retain as candidates
  # for later source and time validation. No verified_no is asserted.
  state="partial_route" if v["window_observed"] or positives[k] else "initial_debit_only" if initial else "unknown"
  coverage[state]+=1
  rows.append({"row":k,"year":r["year"],"scope":v["scope"],"route_coverage_lower_bound":state,
    "scoped_window_observed":v["window_observed"],"scoped_metric_observed":v["metric_observed"],"initial_debit_verified":initial,
    "corroborated_day_positive_categories":sorted(positives[k]),"other_reviewed_role_labels_pending_reverification":sorted(labels[k]-positives[k]),
    "tool_state_draft":{t:"observed_yes_draft" if t in positives[k] else "unknown" for t in TOOLS},
    "qualification":"Conservative partial coverage lower bound. No exact onset, first-use time, volume share, complete incident route or verified absence inferred. Prior role labels not independently reverified by this pass."})
 annual=[]
 for y in range(2020,2027):
  rr=[r for r in rows if r["year"]==y and r["scope"]=="include_final"];n=len(rr)
  for t in TOOLS:
   yes=sum(t in r["corroborated_day_positive_categories"] for r in rr);u=n-yes
   annual.append({"year":y,"tool_category":t,"N":n,"observed_yes_draft":yes,"verified_no":0,"unknown":u,"documented_min_draft_percent":round(100*yes/n,4) if n else None,"maximum_percent":100 if n else None,"comparison":"not_approved"})
 assert len(rows)==145 and sum(v["N"] for v in annual if v["tool_category"]=="dex")==143
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"));c.close()
 dump(out/"tool-observation-draft.json",rows);dump(out/"tool-observation-evidence.json",audit);dump(out/"annual-tool-prevalence-draft.json",annual)
 with (out/"annual-tool-prevalence-draft.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 stats={"cases_reviewed":len(rows),"coverage_lower_bound":dict(coverage),"prior_reviewed_role_label_records":source_records,"cases_with_prior_tool_labels":sum(bool(v) for v in labels.values()),"paired_exchange_events_reverified":sum(paired_count.values()),"paired_exchange_cases":len(paired_count),"other_group_exchange_records_matched":len(matched),"positive_draft_cases":sum(bool(v) for v in positives.values()),"positive_case_category_pairs":sum(len(v) for v in positives.values()),"held":dict(held),"annual_rows":len(annual),"verified_absences":0,"new_economic_roles":0,"new_terminal_decisions":0,"rpc_requests":0}
 dump(out/"tool-observation-summary.json",stats);print("TOOL_OBSERVATION "+encode(stats));print("ANNUAL_TOOL_DEX_DRAFT "+encode([v for v in annual if v["tool_category"]=="dex"]))
if __name__=="__main__":main()
