"""Accept the retained LI.FI measurement revision without duplicating branches.

Only saved artifacts are examined; no network or new attribution. Prior
branch calculations remain historical. The effective revision is identified
explicitly in a separate publication registry; not silently merged with
prior metrics or dependent classifications.
"""
import argparse,json,hashlib
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
ROW="590"
KEYS=("hash","index","block","block_hash","src","dst","raw","timestamp")
def identity(e):return tuple(e[k] for k in KEYS)
def ak(e):return (e["hash"].lower(),e["index"],e["asset"].lower(),str(e["raw"]))
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;c=connect(a.db,True)
 def read(n):return json.loads((o/n).read_text())
 ledger={(v["stage"],v["unit"]):v for v in read("closeout-ledger.json")}
 assert all(ledger[s,ROW]["status"]=="open" and ledger[s,ROW]["attempts_logged"]==0 for s in ("windows","metrics","routes"))
 rev=list(c.execute("SELECT * FROM token_window_revision WHERE status='reconciled'"));assert len(rev)==1
 r=rev[0];v=json.loads(r["payload"]);new=v["revision"];old=v["prior"]
 assert new["row"]==ROW and r["window_id"]==old["id"] and r["id"]==new["id"]
 assert json.loads(c.execute("SELECT payload FROM token_window WHERE id=?",(old["id"],)).fetchone()[0])==old
 detail=read("windows/"+new["id"]+".json")
 assert detail["window"]==new and new in read("lifi-window-reviews.json")
 events=detail["events"]
 stored=[json.loads(x[0]) for x in c.execute("SELECT payload FROM token_window_event WHERE window_id=?",(old["id"],))]
 assert len(stored)==len(events)==67 and set(map(identity,stored))==set(map(identity,events))
 assert len({(e["hash"],e["index"]) for e in events})==67
 assert all(e["kind"]=="token_transfer" for e in events)
 dims=("row","chain","wallet","asset","start","end")
 assert all(old[k]==new[k] for k in dims)
 plans=[w for w in read("window-plan.json")["all"] if w["row"]==ROW];assert len(plans)==1
 plan=plans[0];assert all(plan[k]==new[k] for k in dims)
 assert len(plan["anchors"])==2 and len(old["anchors"])==1 and len(new["anchors"])==10
 assert set(map(ak,old["anchors"]))<set(map(ak,new["anchors"])) and set(map(ak,plan["anchors"]))<=set(map(ak,new["anchors"]))
 refs={h for e in new["anchors"] for h in e["receipt_refs"]};assert len(refs)==6
 for h in refs:
  b=c.execute("SELECT payload FROM raw_blob WHERE sha=?",(h,)).fetchone()
  assert b and hashlib.sha256(b[0].encode()).hexdigest()==h
 # Independent balance identity and anchor membership from the saved log.
 wallet=new["wallet"].lower()
 inc=sum(int(e["raw"]) for e in events if e["dst"].lower()==wallet and e["src"].lower()!=wallet)
 out=sum(int(e["raw"]) for e in events if e["src"].lower()==wallet and e["dst"].lower()!=wallet)
 assert inc==int(new["incoming_raw"]) and out==int(new["outgoing_raw"])
 assert int(new["opening_raw"])+inc-out==int(new["closing_raw"])
 assert new["balance_reconciled"] and new["metric_eligible"] and new["end"]-new["start"]==259200
 byid={(e["hash"],e["index"]):e for e in events}
 assert sum(int(e["raw"]) for e in new["anchors"])==int(new["anchor_raw"])
 for e in new["anchors"]:
  q=byid[e["hash"],e["index"]]
  assert all(q[k]==e[k] for k in ("raw","block","src","dst","timestamp"))
 # Retain the prior metric version explicitly. We validate structural
 # consistency, not newly infer transaction ownership or time-to-tool.
 prevlo=prevhi=-1
 for label in ("first","t70","t80","t90","t100"):
  m=new["metric"]["crossings"][label];lo=m.get("earliest_seconds");hi=m.get("latest_seconds")
  assert all(type(x)==int and 0<=x<=259200 for x in (lo,hi) if x is not None)
  assert lo is None or hi is None or lo<=hi
  assert lo is None or lo>=prevlo
  assert hi is None or hi>=prevhi
  if lo is not None:prevlo=lo
  if hi is not None:prevhi=hi
  if m["status"] in ("same_block","block_timestamp_exact"):assert lo is not None and lo==hi
  elif m["status"]=="right_censored":assert lo is None and hi is None
  elif m["status"]=="interval":assert lo is not None and hi is not None and lo<hi
  else:assert m["status"]=="crossing_not_proven"
 assert new["metric"]["closing_raw"]==new["closing_raw"]
 others=[json.loads(x[0]) for x in c.execute("SELECT payload FROM token_window WHERE row=? AND id<>? AND status='reconciled'",(ROW,old["id"]))]
 assert len(others)==1 and len(others[0]["anchors"])==14
 roles=[json.loads(x[0]) for x in c.execute("SELECT payload FROM tx WHERE row=?",(ROW,))]
 known=sum("initial_debit" in x.get("reviewed_roles",[]) for x in roles)
 covered={e["hash"] for w in [new]+others for e in w["anchors"]}
 assert known==3 and len(covered)==3
 assert c.execute("SELECT count(*) FROM downstream_window WHERE parent_window=?",(old["id"],)).fetchone()[0]==0
 frontier=c.execute("SELECT count(*) FROM window_frontier WHERE window_id=?",(old["id"],)).fetchone()[0]
 assert frontier==8
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
 result={"row":ROW,"revision_table":"token_window_revision","previous_window_id":old["id"],"effective_revision_id":new["id"],"unchanged_other_window_id":others[0]["id"],"verified_event_count":len(events),"verified_receipt_reference_count":len(refs),"planned_anchor_count":len(plan["anchors"]),"planned_anchors_covered":2,"prior_anchor_count":1,"revision_anchor_count":10,"other_window_anchor_count":14,"known_initial_transaction_records":known,"known_initial_records_covered":len(covered),"effective_branch_count":2,"previous_branch_count":2,"legacy_frontier_records_preserved":frontier,"qualification":"Accept archived revision for selected-scope balance coverage only. Original canonical metric and frontier remain historical; do not pool previous and revised metric estimates. No incident-wide timing or tool claim. No new blockchain records or external report verification."}
 dump(o/"measurement-revision-publication-registry.json",[result])
 # This is a material acceptance of the existing window revision. Close
 # only the balance-stage obligation; the dependent metric version and
 # tool classification require explicit publication reconciliation.
 decision={"stage":"windows","unit":ROW,"status":"closed_supported","reason":"The retained reconciled revision covers both planned anchor records and is supported by all 67 previously verified log events. The other retained window covers its selected position. Original measurement versions remain separate.","impact":"Selected balance accounting only. Incident-wide coverage and time-to-tool not established. Dependent metric revision and tool classification remain open.","evidence":["measurement-revision-publication-registry.json","lifi-window-reviews.json","window-plan.json","token_window_revision in store.sqlite"],"attempts":[]}
 dump(o/"measurement-revision-acceptance-decisions.json",{"decisions":[decision]})
 print("MEASUREMENT_REVISION "+encode({k:v for k,v in result.items() if not k.endswith("_id")}))
if __name__=="__main__":main()
