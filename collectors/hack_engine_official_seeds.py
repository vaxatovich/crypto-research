"""Recover exact official KuCoin incident seeds omitted from the ledger.
Preserve source claims separately from independently verified execution.
Garden negative crosswalk is not proof of unrelatedness.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm,identity
from collectors.hack_engine_windows import CONFIG
from onchain.rpc import CachedRPC
SOURCE="https://www.kucoin.com/uk/announcement/kucoin-ceo-livestream-recap-latest-updates-about-security-incident"
CORROBORATION="https://www.chainalysis.com/blog/kucoin-hack-2020-defi-uniswap/"
ACTOR="0xeb31973e0febf3e3d7058234a5ebbae1ab4b8c23"
HASHES=[
"0x4b738df5d7f12e3fa1cbe83b8165c542da461ef0c9255fc1a3f275259a92623b",
"0x56fd1c3c8cc861c8abceafac7a175ccfb53bb87877750b0bfbd9581d8c52c1bc",
"0x57e205922325104f9d132ff7cdbb7eb94bfe15049b5c71cb7328f72bc69a7122",
"0xd2b21c8bb5c0bfafc98e86a2e924f3fe4223356748486bdccccdb8f58e16aa93",
"0xdf1f8ce5d491728a2573591b253e2a9ec6abda723c7d984af1f6f154cd231ed9",
"0xc3bd740534a530cfa5060daf937a24c5c90b1783550c6d9fa61daa2c1873e734",
"0x5bf11bd22b6653870c1ba8cad69ae0691e08d9f73762a5adfc9e37f1892d9eee"]
GARDEN="https://garden.finance/blog/garden-incident-report-october-30-2025"
GADDR={"0x98bcc6c34a489cefdd9dfa8d792cfe fb02ea2d12".replace(" ",""),"0x862f02faea46d8455a6784665d1424676ed99701","0xa9a166febace09fd620a3b85cbc6d40e535fbdf1","0x7d76ee241512d1b2db5a7e09fd04f5dA71b31369".lower()}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 c=connect(a.db);start=time.perf_counter();assert len(HASHES)==len(set(HASHES))==7
 assert not list(c.execute("SELECT hash FROM tx WHERE row='799' AND hash IN ("+",".join("?" for _ in HASHES)+")",HASHES))
 c.execute("CREATE TABLE IF NOT EXISTS source_seed_review(id TEXT PRIMARY KEY,row TEXT NOT NULL REFERENCES incident(row),status TEXT NOT NULL,payload TEXT NOT NULL)")
 c.execute("CREATE TABLE IF NOT EXISTS role_crosswalk_review(id TEXT PRIMARY KEY,row TEXT NOT NULL REFERENCES incident(row),status TEXT NOT NULL,payload TEXT NOT NULL)")
 garden=[]
 for t in c.execute("SELECT * FROM tx WHERE row='343' AND status='role_unresolved'"):
  data,st,refs=evm_receipt(c,t["chain"],t["hash"]);assert st=="verified"
  r,ts=data;d=decode_evm(t["chain"],r)
  addresses={r["from"].lower(),(r.get("to") or "").lower()}|{e[k] for e in d["transfers"] for k in ("from","to")}
  z={"row":"343","chain":t["chain"],"hash":t["hash"],"source":GARDEN,"receipt_refs":refs,"timestamp":ts,"matched_official_evm_addresses":sorted(addresses&GADDR),"status":"direct_address_match" if addresses&GADDR else "no_direct_address_match","scope":"outer endpoints and ERC20 transfers only; does not disprove indirect linkage"}
  c.execute("INSERT OR REPLACE INTO role_crosswalk_review VALUES(?,?,?,?)",(digest(encode(["343",t["hash"],"garden_official_address_crosswalk"])), "343",z["status"],encode(z)));garden.append(z)
 assert len(garden)==23
 c.commit();c.close()
 def fetch(h):
  cid,_,_,urls,archives=CONFIG["ethereum"];rpc=CachedRPC(urls,cid,a.out/"raw"/"ethereum",timeout=8)
  z={"row":"799","chain":"ethereum","hash":h,"source":SOURCE,"corroboration":CORROBORATION,"status":"incomplete"}
  try:
   r=rpc.receipt(h);b=rpc.block(int(r["blockNumber"],16));t=rpc.call("eth_getTransactionByHash",[h])
   assert r["transactionHash"].lower()==t["hash"].lower()==h and r["blockHash"].lower()==t["blockHash"].lower()==b["hash"].lower()
   assert int(r["status"],16)==1 and int(t["blockNumber"],16)==int(r["blockNumber"],16)==int(b["number"],16)
   assert t["from"].lower()==r["from"].lower() and (t.get("to") or "").lower()==(r.get("to") or "").lower()
   ts=int(b["timestamp"],16);assert int(datetime(2020,9,25,18,tzinfo=timezone.utc).timestamp())<=ts<int(datetime(2020,9,27,tzinfo=timezone.utc).timestamp())
   d=decode_evm("ethereum",r)
   z.update(status="verified",timestamp=ts,block=int(b["number"],16),sender=t["from"].lower(),recipient=(t.get("to") or "").lower(),native_raw=str(int(t["value"],16)),transfers=d["transfers"],scope="officially identified abnormal transaction; independently verify direction and initial-vs-subsequent role before promoting")
  except Exception as e:z["error"]=type(e).__name__+": "+str(e)[:400]
  return z
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(fetch,HASHES))
 c=connect(a.db)
 for f in sorted((a.out/"raw").glob("*/*/*.json")):
  obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
  c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"official-seed/"+sha))
 for z in results:
  if z["status"]=="verified":
   data,st,refs=evm_receipt(c,"ethereum",z["hash"]);assert st=="verified" and data[1]==z["timestamp"]
   z["receipt_refs"]=refs
  c.execute("INSERT OR REPLACE INTO source_seed_review VALUES(?,?,?,?)",(digest(encode(["799",z["hash"]])), "799",z["status"],encode(z)))
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"kucoin_new_source_hashes":len(results),"seed_statuses":dict(Counter(z["status"] for z in results)),"garden_crosswalk":dict(Counter(z["status"] for z in garden)),"ledger_promotions":0,"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"kucoin-official-seeds.json",results);dump(a.out/"garden-address-crosswalk.json",garden);print("SEEDS "+encode(info));print("SEED_CASES "+encode([{k:z.get(k) for k in ("hash","status","sender","recipient","native_raw","transfers","error")} for z in results]));c.close()
if __name__=="__main__":main()
