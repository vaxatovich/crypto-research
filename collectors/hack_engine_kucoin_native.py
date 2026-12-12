"""Append verified KuCoin initial native debits, preserving the source snapshot.
Only source-linked, successful, direct value transfers to documented recipient."""
import argparse,json,time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,identity,decode_evm
from collectors.hack_engine_windows import CONFIG
from onchain.rpc import CachedRPC
ACTOR="0xeb31973e0febf3e3d7058234a5ebbae1ab4b8c23"
S1="0x2b5634c42055806a59e9107ed44d43c426e58258"
S2="0x689c56aef474df92d44a1b70850f808488f9769c"
SOURCE="https://www.kucoin.com/uk/announcement/kucoin-ceo-livestream-recap-latest-updates-about-security-incident"
INDEX="https://etherscan.io/address/0xeb31973e0febf3e3d7058234a5ebbae1ab4b8c23?amt=1-1m"
SPECS=[
("0x02bcb11691a2ce8f1e8ca4f3f943bdea2308a89308ca42bc67dea4bcb5de1413",S2,1601059739),
("0x4b738df5d7f12e3fa1cbe83b8165c542da461ef0c9255fc1a3f275259a92623b",S1,1601059758),
("0xe3ed91d38c71134f83d9746765581e22a83ae08fba503f37f8afea6082e74679",S2,1601065267),
("0x6a99fc55957c4baf686f5000109b54f75c0cab46929f15ebcd7ed23ad894a756",S1,1601067743)]
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 start=time.perf_counter();c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")];c.close()
 def fetch(spec):
  h,sender,ts=spec;cid,_,_,urls,_=CONFIG["ethereum"];rpc=CachedRPC(urls,cid,a.out/"raw"/"ethereum",timeout=8)
  z={"row":"799","chain":"ethereum","hash":h,"source":SOURCE,"corroboration":INDEX,"status":"incomplete"}
  try:
   r=rpc.receipt(h);b=rpc.block(int(r["blockNumber"],16));t=rpc.call("eth_getTransactionByHash",[h])
   assert r["transactionHash"].lower()==t["hash"].lower()==h and r["blockHash"].lower()==t["blockHash"].lower()==b["hash"].lower()
   assert int(r["status"],16)==1 and int(t["blockNumber"],16)==int(r["blockNumber"],16)==int(b["number"],16)
   assert t["from"].lower()==r["from"].lower()==sender and t["to"].lower()==r["to"].lower()==ACTOR
   assert int(b["timestamp"],16)==ts and int(t["value"],16)>0 and t["input"]=="0x" and not r["logs"]
   z.update(status="verified",timestamp=ts,block=int(b["number"],16),sender=sender,recipient=ACTOR,native_raw=str(int(t["value"],16)),scope="direct native debit from source-labelled exchange hot wallet to documented compromised-funds recipient; no claim of all stolen ETH")
  except Exception as e:z["error"]=type(e).__name__+": "+str(e)[:400]
  return z
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(fetch,SPECS))
 c=connect(a.db)
 for f in sorted((a.out/"raw").glob("*/*/*.json")):
  obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
  c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"kucoin-native/"+sha))
 for z in results:
  h=z["hash"];row="799";ch="ethereum"
  if z["status"]=="verified":
   data,st,refs=evm_receipt(c,ch,h);assert st=="verified" and data[1]==z["timestamp"];z["receipt_refs"]=refs
   prior=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",(row,ch,h)).fetchone();assert prior is None
   v={"row":row,"year":2020,"name":"KuCoin","chain":ch,"transaction_id":h,"status":"reviewed_movement","reviewed_roles":["initial_debit"],"all_evidence_roles":["initial_debit"],"evidence":[{"role":"initial_debit","source":SOURCE,"corroboration":INDEX,"qualification":"direct source-labelled hot wallet debit to identified recipient"}],"receipt":{"chain":ch,"hash":h,"timestamp":z["timestamp"],"block":z["block"],"grade":"verified","economic_role":"initial_debit"},"additional_review":[z]}
   c.execute("INSERT INTO tx VALUES(?,?,?,?,?)",(row,ch,h,v["status"],encode(v)))
   for stage in ("acquire_or_review_evidence","decode_receipt"):
    ident=digest(encode([row,ch,h,stage]));c.execute("INSERT INTO task VALUES(?,?,?,?,?,?,?,?)",(ident,row,ch,h,stage,1,0,"verified"))
    if stage=="decode_receipt":
     o={"id":ident,"row":row,"chain":ch,"hash":h,"stage":stage,"status":"verified","execution_success":True,"timestamp":z["timestamp"],"block":z["block"],"operation":"direct_native_transfer","native_raw":z["native_raw"],"sender":z["sender"],"recipient":z["recipient"],"evidence_sha256":refs}
     c.execute("INSERT INTO observation VALUES(?,?,?)",(ident,"verified",encode(o)))
  c.execute("INSERT OR REPLACE INTO source_seed_review VALUES(?,?,?,?)",(digest(encode([row,h])),row,z["status"],encode(z)))
 good=[z for z in results if z["status"]=="verified"]
 keys={z["hash"] for z in good};assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash") if r["hash"] not in keys]
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"attempted":len(results),"statuses":dict(Counter(z["status"] for z in results)),"new_ledger_movements":len(good),"selected_native_raw":str(sum(int(z["native_raw"]) for z in good)),"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"kucoin-native-seeds.json",results);print("KUCOIN_NATIVE "+encode(info));print("NATIVE_CASES "+encode([{k:z.get(k) for k in ("hash","status","native_raw","timestamp","error")} for z in results]));c.close()
if __name__=="__main__":main()
