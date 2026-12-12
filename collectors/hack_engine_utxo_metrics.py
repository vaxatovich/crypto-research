"""Source-linked Bitcoin selected-lot first exit, using exact spent outpoints.
No full 72h address-history claim. Fees are separate, never new destinations.
"""
import argparse,json
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump
CASES=[
("381","975ec405ac9dc9fa5ab8009d94d6a1fe31dff8a8127ea90d023104e52754e4d7",0,450290000000,"https://www.elliptic.co/insights/dmm-bitcoin-loses-308-million-in-unauthorized-leak/"),
("265","8db751a650ae2f12006b7e8c69a75e4df360e8afd6b9e05ae0b9fa6458a7b140",0,399601834922,"https://blog.liquid.net/liquid-network-security-incident-assessment/")]
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 c.execute("CREATE TABLE IF NOT EXISTS utxo_metric(id TEXT PRIMARY KEY,row TEXT NOT NULL REFERENCES incident(row),status TEXT NOT NULL,payload TEXT NOT NULL)")
 results=[]
 for row,h,v,q,source in CASES:
  obs={}
  for r in c.execute("SELECT t.hash,t.state,o.payload,x.status AS role_status FROM task t JOIN observation o ON o.task_id=t.id JOIN tx x USING(row,chain,hash) WHERE t.row=? AND t.chain='bitcoin' AND t.stage='decode_receipt' AND t.state='verified' AND x.status IN ('reviewed_movement','branch_movement_bound_verified')",(row,)):
   o=json.loads(r["payload"]);assert o["execution_success"] and o["status"]=="verified";obs[r["hash"]]=o
  anchor=obs[h];start=anchor["timestamp"];out=next(x for x in anchor["outputs"] if x["vout"]==v);assert int(out["satoshis"])==q
  script=out["scriptpubkey"];prev=(h,v);remaining=q;external=fees=0;events=[];visited=set();cross={}
  while remaining:
   matches=[(hh,o) for hh,o in obs.items() if any((x["txid"],x["vout"])==prev for x in o["inputs"])]
   assert len(matches)==1,(row,prev,len(matches))
   hh,o=matches[0];assert hh not in visited;visited.add(hh)
   assert len(o["inputs"])==1 and int(o["inputs"][0]["satoshis"])==remaining and o["inputs"][0]["scriptpubkey"]==script
   assert o["block"]==anchor["block"] and o["timestamp"]==start
   change=[x for x in o["outputs"] if x["scriptpubkey"]==script];assert len(change)<=1
   paid=sum(int(x["satoshis"]) for x in o["outputs"] if x["scriptpubkey"]!=script)
   fee=int(o["fee_satoshis"]);rest=sum(int(x["satoshis"]) for x in change)
   assert remaining==paid+fee+rest
   external+=paid;fees+=fee
   events.append({"hash":hh,"block":o["block"],"spent_outpoint":list(prev),"external_output_raw":str(paid),"fee_raw":str(fee),"remaining_same_script_raw":str(rest),"evidence_sha256":o["evidence_sha256"]})
   for label,n in [("first",1),("t70",(q*70+99)//100),("t80",(q*80+99)//100),("t90",(q*90+99)//100)]:
    if external>=n and label not in cross:cross[label]={"status":"same_block","earliest_seconds":0,"latest_seconds":0,"guaranteed_block":o["block"]}
   remaining=rest
   if change:prev=(hh,change[0]["vout"])
  assert external+fees==q and "t90" in cross
  cross["t100"]={"status":"fee_excluded_threshold_not_reached","qualification":"entire selected lot spent; network fees are not external recipient credits"}
  z={"id":digest(encode([row,h,v,"selected_utxo_script_exit_v1"])),"row":row,"chain":"bitcoin","status":"verified","metric_eligible":True,"accounting_unit":"satoshi","anchor_raw":str(q),"external_exit_raw":str(external),"fee_raw":str(fees),"retained_selected_lot_raw":"0","crossings":cross,"start":start,"source":source,"anchor_evidence":anchor["evidence_sha256"],"steps":events,"scope":"exact selected UTXO lineage until first exit from original script; no full 72h address history, ownership, or incident route claim"}
  c.execute("INSERT OR REPLACE INTO utxo_metric VALUES(?,?,?,?)",(z["id"],row,z["status"],encode(z)));results.append(z)
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 dump(a.out/"utxo-first-exit-metrics.json",results)
 print("UTXO "+encode([{k:z[k] for k in ("row","anchor_raw","external_exit_raw","fee_raw","crossings")} for z in results]));c.close()
if __name__=="__main__":main()
