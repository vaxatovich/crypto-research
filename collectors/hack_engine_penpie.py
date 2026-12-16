"""Reconcile selected net retained Penpie positions, excluding repaid principal.
Raw receipts and event logs are retained. Do not claim actor-wide profit or sum USD."""
import argparse,json,time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,identity,decode_evm
from collectors.hack_engine_windows import run
SOURCE="https://blog.penpiexyz.io/penpie-post-mortem-report-1ac9863b663a"
OTHER="https://research.blockscope.co/penpie"
LENDER="0xba12222222228d8ba445958a75a0704d566bf2c8"
SPECS=[
("0x56e09abb35ff12271fdb38ff8a23e4d4a7396844426a94c4d3af2e8b7a0a2813","0x4af4c234b8cb6e060797e87afb724cfb1d320bb7",[(0,5,155,215),(1,31,174,216),(2,55,193,217),(3,81,212,218)]),
("0x42b2ec27c732100dd9037c76da415e10329ea41598de453bb0c0c9ea7ce0d8e5","0x4476b6ca46b28182944ed750e74e2bb1752f87ae",[(82,85,169,191),(83,111,188,192)]),
("0x663b55a1ee992603f7636ef23ff5cf19d3b261ab81494d06e218c86482df5342","0xcde2cd6aeaaf0238f4ce33295be13704e4a97de2",[(30,33,117,139),(31,59,136,140)])]
ROW="278";CH="ethereum"
def plan(c):
 jobs=[]
 for h,w,sets in SPECS:
  t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",(ROW,CH,h)).fetchone()
  assert t and t["status"]=="reviewed_movement" and "initial_debit" in json.loads(t["payload"])["reviewed_roles"]
  data,status,refs=evm_receipt(c,CH,h);assert status=="verified";r,ts=data;assert int(r["status"],16)==1
  d=decode_evm(CH,r);ev=d["transfers"];by={e["index"]:e for e in ev};assert len(by)==len(ev)
  for ids in sets:
   a,b,g,p=[by[i] for i in ids];asset=a["asset"];principal=int(a["raw"]);net=int(g["raw"])-principal
   assert net>0 and all(e["asset"]==asset for e in [a,b,g,p])
   assert a["from"]==LENDER and a["to"]==w and b["from"]==w and int(b["raw"])==principal
   assert g["to"]==w and g["from"]!=LENDER and p["from"]==w and p["to"]==LENDER and int(p["raw"])==principal
   scoped=[e for e in ev if e["asset"]==asset and w in (e["from"],e["to"])]
   assert [e["index"] for e in scoped]==list(ids)
   anchor={"hash":h,"index":p["index"],"block":int(r["blockNumber"],16),"timestamp":ts,"src":g["from"],"dst":w,"asset":asset,"raw":str(net),"receipt_refs":refs,"role_sources":[{"role":"initial_debit","source":SOURCE,"corroboration":OTHER}],"scoped_events":[[e["index"],e["from"],e["to"],e["raw"]] for e in scoped],"principal_raw":str(principal),"gross_return_raw":g["raw"],"scope":"atomic net retained position, not gross withdrawal"}
   z={"row":ROW,"chain":CH,"wallet":w,"asset":asset,"anchors":[anchor],"start":ts,"end":ts+259200,"atomic_net_credit":True,"scope":"selected net credit after loan principal repayment, not aggregate theft or final recipient ownership"}
   z["id"]=digest(encode([ROW,CH,w,asset,h,"atomic_net_credit_v1"]))
   jobs.append(z)
 assert len(jobs)==8 and len({z["id"] for z in jobs})==8
 return jobs
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--workers",type=int,default=2);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 start=time.perf_counter();c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 jobs=plan(c);done={r[0] for r in c.execute("SELECT id FROM token_window WHERE status='reconciled'")};c.close();jobs=[z for z in jobs if z["id"] not in done]
 dump(a.out/"penpie-net-plan.json",jobs)
 with ThreadPoolExecutor(max_workers=a.workers) as pool:results=list(pool.map(lambda z:run(z,a.db,a.out),jobs))
 c=connect(a.db)
 for z in results:
  i=z["id"];v=json.loads((a.out/"windows"/(i+".json")).read_text())
  c.execute("DELETE FROM token_window_event WHERE window_id=?",(i,))
  c.execute("INSERT OR REPLACE INTO token_window VALUES(?,?,?,?,?)",(i,z["row"],z["chain"],z["status"],encode(z)))
  for e in v["events"]:c.execute("INSERT INTO token_window_event VALUES(?,?,?,?)",(i,e["hash"],e["index"],encode(e)))
 for f in sorted((a.out/"raw").glob("*/*/*.json")):
  obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
  c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"penpie-net/"+sha))
 assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 good=[z for z in results if z["status"]=="reconciled"]
 info={"attempted":len(results),"statuses":dict(Counter(z["status"] for z in results)),"events":sum(z["events"] for z in good),"post_credit_exits":sum(len(z["frontier"]) for z in good),"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"penpie-net-summary.json",info);dump(a.out/"penpie-net-results.json",results);print("PENPIE "+encode(info));print("PENPIE_CASES "+encode([{k:z.get(k) for k in ("asset","status","anchor_raw","events","metric","error")} for z in results]));c.close()
if __name__=="__main__":main()
