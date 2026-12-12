"""Bybit stETH position audit in invariant Lido share units, not token units.
Keep the failed token-denominated window and raw receipts immutable.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter
from Crypto.Hash import keccak
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,identity,TRANSFER
from collectors.hack_engine_metrics import first_exit_bounds,timed
from collectors.hack_engine_windows import CONFIG
from onchain.rpc import CachedRPC

ASSET="0xae7ab96520de3a18e5e111b5eaab095312d7fe84"
SOURCE="https://docs.lido.fi/guides/steth-integration-guide/"
def sig(s):return keccak.new(digest_bits=256,data=s.encode()).hexdigest()
SHARES="0x"+sig("TransferShares(address,address,uint256)")
SELECTOR="0x"+sig("sharesOf(address)")[:8]
def parse(l,topic):
 assert l["address"].lower()==ASSET and not l.get("removed") and len(l["topics"])==3 and l["topics"][0].lower()==topic and len(l["data"])==66
 return {"hash":l["transactionHash"].lower(),"index":int(l["logIndex"],16),"block":int(l["blockNumber"],16),"block_hash":l["blockHash"].lower(),"src":"0x"+l["topics"][1][-40:].lower(),"dst":"0x"+l["topics"][2][-40:].lower(),"raw":str(int(l["data"],16))}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 start=time.perf_counter()
 old=c.execute("SELECT * FROM token_window WHERE row='540' AND status='incomplete'").fetchone();assert old
 w=json.loads(old["payload"]);assert w["asset"]==ASSET and len(w["anchors"])==1
 wallet=w["wallet"];f,l=w["first_block"],w["last_block"];t="0x"+wallet[2:].rjust(64,"0")
 cid,_,width,urls,archive_urls=CONFIG["ethereum"];rpc=CachedRPC(urls,cid,a.out/"raw"/"ethereum",timeout=8);arc=CachedRPC(archive_urls,cid,a.out/"raw"/"ethereum",timeout=8)
 z={"row":"540","chain":"ethereum","asset":ASSET,"wallet":wallet,"id":w["id"],"status":"incomplete","metric_eligible":False,"source":SOURCE,"accounting_unit":"lido_shares","prior_window":w};pages=[];seq=[];refs={}
 try:
  assert SHARES=="0x9d9c909296d9c674451c0c24f02cb64981eb3b727f99865939192f880a755dcb"
  prior=json.loads((a.out/"windows"/(w["id"]+".json")).read_text())
  assert len(prior["events"])==12
  ev={}
  for direction,topics in [("in",[SHARES,None,t]),("out",[SHARES,t])]:
   for lo in range(f,l+1,width):
    hi=min(l,lo+width-1)
    logs=rpc.call("eth_getLogs",[{"fromBlock":hex(lo),"toBlock":hex(hi),"address":ASSET,"topics":topics}])
    assert isinstance(logs,list) and len(logs)<10000
    pages.append({"direction":direction,"first":lo,"last":hi,"logs":logs})
    for raw in logs:
     e=parse(raw,SHARES);assert lo<=e["block"]<=hi and e["src" if direction=="out" else "dst"]==wallet
     k=(e["hash"],e["index"]);assert k not in ev or ev[k]==e;ev[k]=e
  seq=sorted(ev.values(),key=lambda e:(e["block"],e["index"]))
  old_events={(e["hash"],e["index"]):e for e in prior["events"]}
  assert len(seq)==len(old_events),"share/token event count mismatch"
  timestamps={}
  for h in sorted({e["hash"] for e in seq}):
   data,status,sha=evm_receipt(c,"ethereum",h);assert status=="verified",(h,status)
   r,ts=data;assert int(r["status"],16)==1
   b=int(r["blockNumber"],16);assert b not in timestamps or timestamps[b]==ts;timestamps[b]=ts;refs[h]=sha
   actual={}
   for raw in r["logs"]:
    if raw["address"].lower()!=ASSET or not raw["topics"] or raw["topics"][0].lower()!=SHARES:continue
    e=parse(raw,SHARES)
    if wallet in (e["src"],e["dst"]):actual[(h,e["index"])]=e
   assert actual=={k:e for k,e in ev.items() if k[0]==h}
   for k in actual:
    e=ev[k]
    assert e["block"]==b and e["block_hash"]==r["blockHash"].lower()
    prev=old_events[(h,e["index"]-1)];assert all(prev[k]==e[k] for k in ("hash","block","block_hash","src","dst"))
    e["token_raw"]=prev["raw"];e["token_log_index"]=prev["index"];e["timestamp"]=ts
  a0=w["anchors"][0];anchor=ev[(a0["hash"],a0["index"]+1)];assert anchor["token_raw"]==a0["raw"] and anchor["dst"]==wallet
  def balance(n):return int(arc.call("eth_call",[{"to":ASSET,"data":SELECTOR+wallet[2:].rjust(64,"0")},hex(n)]),16)
  op,cl=balance(f-1),balance(l);inc=sum(int(e["raw"]) for e in seq if e["dst"]==wallet and e["src"]!=wallet);out=sum(int(e["raw"]) for e in seq if e["src"]==wallet and e["dst"]!=wallet)
  z.update(opening_shares_raw=str(op),closing_shares_raw=str(cl),incoming_shares_raw=str(inc),outgoing_shares_raw=str(out),residual_shares_raw=str(op+inc-out-cl))
  assert op+inc-out==cl,"shares balance residual"
  assert int(rpc.block(f-1)["timestamp"],16)<w["start"]<=int(rpc.block(f)["timestamp"],16)
  assert int(rpc.block(l)["timestamp"],16)<=w["end"]<int(rpc.block(l+1)["timestamp"],16)
  entries=[(e["block"],e["index"],int(e["raw"])*(1 if e["dst"]==wallet else -1),e is anchor) for e in seq if e["src"]!=e["dst"] and int(e["raw"])]
  m=first_exit_bounds(entries,op,int(anchor["raw"]));assert m["closing_raw"]==str(cl)
  timed(m,lambda n:timestamps[n],w["start"],w["end"]-w["start"])
  z.update(status="reconciled",metric_eligible=True,metric=m,anchor_shares_raw=anchor["raw"],anchor_token_raw=a0["raw"],start=w["start"],end=w["end"],scope="first exit of selected stETH position in invariant Lido shares; not whole Bybit incident or proceeds in ETH")
 except Exception as e:z["error"]=type(e).__name__+": "+str(e)[:500]
 z.update(events=len(seq),pages=len(pages),seconds=round(time.perf_counter()-start,3))
 c.execute("CREATE TABLE IF NOT EXISTS share_window(id TEXT PRIMARY KEY REFERENCES token_window(id),row TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL)")
 c.execute("INSERT OR REPLACE INTO share_window VALUES(?,?,?,?)",(z["id"],z["row"],z["status"],encode(z)))
 for fp in sorted((a.out/"raw").glob("*/*/*.json")):
  obj=json.loads(fp.read_text());ch=fp.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
  c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"steth-share-audit/"+sha))
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 dump(a.out/"steth-share-window.json",{"window":z,"events":seq,"pages":pages,"receipt_refs":refs})
 print("STETH "+encode({k:v for k,v in z.items() if k!="prior_window"}));c.close()
if __name__=="__main__":main()
