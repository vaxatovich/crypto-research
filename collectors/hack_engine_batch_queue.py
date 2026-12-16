"""Offline batch audit of all remaining roles, producing evidence-first work packets.
No ownership or economic attribution inferred from address labels alone."""
import argparse,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_engine import connect,encode,dump,evm_receipt,decode_evm

def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 packets=defaultdict(list);known=defaultdict(set)
 for t in c.execute("SELECT * FROM tx WHERE status IN ('reviewed_movement','branch_movement_bound_verified')"):
  for e in c.execute("SELECT * FROM graph_event WHERE row=? AND chain=? AND hash=? AND kind='token_transfer'",(t["row"],t["chain"],t["hash"])):
   known[(t["row"],t["chain"],e["asset"])].update([e["src"],e["dst"]])
 for t in c.execute("SELECT * FROM tx WHERE status IN ('role_unresolved','source_role_only') ORDER BY row,chain,hash"):
  v=json.loads(t["payload"]);o=c.execute("SELECT o.payload FROM observation o JOIN task q ON q.id=o.task_id WHERE q.row=? AND q.chain=? AND q.hash=? AND q.stage='decode_receipt'",(t["row"],t["chain"],t["hash"])).fetchone()
  obs=json.loads(o[0]) if o else {}
  events=[dict(e) for e in c.execute("SELECT asset,src,dst,raw,log_index,kind FROM graph_event WHERE row=? AND chain=? AND hash=? ORDER BY log_index",(t["row"],t["chain"],t["hash"]))]
  matches=[e for e in events if e["src"] in known[(t["row"],t["chain"],e["asset"])] or e["dst"] in known[(t["row"],t["chain"],e["asset"])]]
  z={"hash":t["hash"],"chain":t["chain"],"status":t["status"],"timestamp":obs.get("timestamp"),"operation":obs.get("operation"),"source_evidence":v.get("evidence"),"additional_review":v.get("additional_review"),"events":events,"address_overlap_events":len(matches),"observation":obs if not events else {k:obs.get(k) for k in ("status","operation","timestamp","evidence_sha256")},"qualification":"address overlap only, no role or lot attribution"}
  packets[t["row"]].append(z)
 rows=[]
 for r in c.execute("SELECT * FROM incident"):
  v=json.loads(r["payload"]);row=r["row"];pck=packets[row]
  rows.append({"row":row,"name":r["name"],"year":r["year"],"inclusion":v.get("annual_inclusion"),"identifier_missing":bool(r["identifier_missing"]),"unresolved":len(pck),"chains":dict(Counter(z["chain"] for z in pck)),"operation_types":dict(Counter(str(z["operation"]) for z in pck)),"overlap_candidates":sum(bool(z["address_overlap_events"]) for z in pck),"root_windows":c.execute("SELECT count(*) FROM token_window WHERE row=? AND status='reconciled'",(row,)).fetchone()[0]})
 rows.sort(key=lambda z:(-z["unresolved"],z["year"],z["row"]))
 dump(a.out/"batch-role-packets.json",dict(packets));dump(a.out/"batch-incident-queue.json",rows)
 print("QUEUE "+encode([z for z in rows if z["unresolved"] or z["identifier_missing"]]))
 print("TOTAL "+encode({"unresolved":sum(z["unresolved"] for z in rows),"affected_incidents":sum(z["unresolved"]>0 for z in rows),"missing_identifiers":sum(z["identifier_missing"] for z in rows),"overlap_candidates":sum(z["overlap_candidates"] for z in rows)}))
 c.close()
if __name__=="__main__":main()
