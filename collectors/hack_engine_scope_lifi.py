"""Scope review and LI.FI receipt-level attribution, preserving old metric scope."""
import argparse,json,time
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm,identity
from collectors.hack_engine_windows import run,CONFIG
from onchain.rpc import CachedRPC
SCOPE=[
("1184","IRA Financial / Gemini",2022,36000000,"https://news.bloomberglaw.com/banking-law/gemini-security-failures-to-blame-for-crypto-hack-ira-suit-says","https://www.sec.gov/Archives/edgar/data/2055592/000110465925055841/filename1.htm","Court allegations $36m; SEC issuer filing corroborates third-party theft, liability not decided here."),
("1193","Pando Rings",2022,21877098,"https://pando.im/news/2022/2022-11-06-alert-to-pando-community-hack-of-pando-rings/","","Operator confirms actual withdrawal; $70m attempted and frozen amounts distinct."),
("772","Elrond",2022,113000000,"https://www.beosin.com/resources/beosin-global-web3-security-report-2022","https://cointelegraph.com/news/maiar-decentralized-crypto-exchange-goes-offline-after-bug-discovery","June 5 Maiar event; subsequent recovery distinct."),
("431","Wintermute",2022,15000000,"https://www.coindesk.com/tech/2022/06/09/15m-of-optimism-tokens-stolen-by-an-attacker-after-wintermute-sent-wrong-wallet-address","https://gov.optimism.io/t/message-to-optimism-community-from-wintermute/2595","20m existing OP stolen; contemporaneous $15m estimate, not September case."),
("823","Binance Bridge",2022,147500000,"https://www.coinbase.com/en-sg/blog/bsc-token-hub-compromise-investigation-and-analysis-8","","Existing Venus stablecoin withdrawals exceed threshold; nominal unauthorized BNB issuance not counted again."),
("1306","Floating Point Group",2023,15000000,"https://www.theblock.co/news/business/2023-06-14-crypto-fpg-halts-withdrawals-cyber-attack-234587","","Company spokesperson reports $15m-$20m loss; lower bound."),
("770","Fortress Trust",2023,12000000,"https://fortune.com/crypto/2023/09/12/fortress-trust-12-to-15-million-hack-bitcoin-usdc-usdt-ripple/","","CEO confirms $12m-$15m theft; lower bound."),
("1212","Rain",2024,14800000,"https://www.theblock.co/news/regulation/2024-05-13-crypto-exchange-rain-likely-exploited-for-14-8-million-zachxbt-294036","https://www.govinfo.gov/content/pkg/USCOURTS-dcd-1_24-cv-03375/pdf/USCOURTS-dcd-1_24-cv-03375-0.pdf","Forfeiture decision corroborates theft ($16.13m), original estimate retained."),
("135","M2 Exchange",2024,13700000,"https://cryptoslate.com/uaes-m2-crypto-exchange-hacked-for-13-7m-assures-full-fund-recovery/","https://news.bitcoin.com/crypto-exchange-m2-confirms-13-7-million-breach-says-issue-resolved-within-16-minutes/","Both report operator confirmation, October 31."),
("252","Lykke",2024,22000000,"https://ct.com/news/lykke-crypto-exchange-acknowledges-hack-halting-withdrawals","","Operator acknowledges June 4 outflows and $22m estimate."),
]
ROW="590";CH="ethereum";W="0x8b3cb6bf982798fba233bca56749e22eec42dcf3"
USDT="0xdac17f958d2ee523a2206206994597c13d831ec7";USDC="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
H1="0xd82fe84e63b1aa52e1ce540582ee0895ba4a71ec5e7a632a3faa1aff3e763873"
H2="0x047056478cabe20b7c32a85b34f558dd90e7b3235b77d1a4342fdc15b74c910f"
PRIMARY="https://www.quillaudits.com/blog/hack-analysis/lifi-protocol-exploit"
CORROBORATION="https://metasleuth.io/blog/illicit-fund-flow-case-study-lifi-attack-metasleuth"
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 c=connect(a.db);start=time.perf_counter();decisions=[];reviews=[]
 for row,name,year,amount,url,other,basis in SCOPE:
  t=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert t and t["name"]==name and t["year"]==year
  v=json.loads(t["payload"]);assert v["annual_inclusion"]=="pending" and v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"] and amount>=10000000
  z={"row":row,"name":name,"year":year,"source":url,"corroboration":other,"source_threshold_estimate_usd":amount,"basis":basis,"decision":"include_final","scope":"identity and threshold only; source estimates not normalized amounts","prior_payload":v.copy()}
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));decisions.append(z)
 # The second hash is not explicitly identified by the independent postmortem.
 # Keep it on hold unless its call data references the vulnerable contract
 # and the receipt is wholly consistent with the documented debit pattern.
 cid,_,_,urls,_=CONFIG[CH];rpc=CachedRPC(urls,cid,a.out/"raw"/CH,timeout=8)
 anchors=[]
 for h in (H1,H2):
  t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",(ROW,CH,h)).fetchone();assert t and t["status"]=="role_unresolved"
  data,st,refs=evm_receipt(c,CH,h);assert st=="verified";r,ts=data;d=decode_evm(CH,r)
  ev=d["transfers"];assert int(r["status"],16)==1 and r["from"].lower()==W and all(e["to"]==W and e["from"]!=W and e["asset"] in {USDT,USDC} for e in ev)
  assert len({e["index"] for e in ev})==len(ev)
  z={"row":ROW,"chain":CH,"hash":h,"source":PRIMARY,"corroboration":CORROBORATION,"receipt_refs":refs,"observed_credits":ev,"timestamp":ts,"status":"hold:source_hash_not_explicit"}
  if h==H1:
   assert len(ev)==1 and ev[0]["index"]==474 and ev[0]["raw"]=="2276295880553"
   z["status"]="reviewed_initial_debit"
  else:
   assert len(ev)==22
   try:
    raw=rpc.call("eth_getTransactionByHash",[h])
    assert raw["hash"].lower()==h and raw["from"].lower()==W and raw["blockHash"].lower()==r["blockHash"].lower()
    calldata=raw["input"].lower()
    z["call_reference_verified"]="1231deb6f5749ef6ce6943a275a1d3e7486f4eae" in calldata
    if z["call_reference_verified"]:z["status"]="reviewed_initial_debit"
   except Exception as e:z["error"]=type(e).__name__+": "+str(e)[:200]
  if z["status"]=="reviewed_initial_debit":
   v=json.loads(t["payload"]);z["prior_payload"]=v.copy()
   v["status"]="reviewed_movement";v["reviewed_roles"]=sorted(set(v.get("reviewed_roles",[])+["initial_debit"]))
   v.setdefault("additional_review",[]).append({"role":"initial_debit","source":PRIMARY,"corroboration":CORROBORATION,"scope":"selected credits in canonical receipt; not whole incident","check":{k:x for k,x in z.items() if k!="prior_payload"}})
   c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(v["status"],encode(v),ROW,CH,h))
   for e in ev:anchors.append({"hash":h,"index":e["index"],"block":int(r["blockNumber"],16),"timestamp":ts,"src":e["from"],"dst":e["to"],"asset":e["asset"],"raw":e["raw"],"receipt_refs":refs,"role_sources":[{"source":PRIMARY,"role":"initial_debit"}]})
  c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([ROW,CH,h,"lifi_v1"])),ROW,CH,h,encode(z)));reviews.append(z)
 c.commit()
 old=list(c.execute("SELECT * FROM token_window WHERE row=? AND status='reconciled'",(ROW,)));assert len(old)==1
 old=json.loads(old[0]["payload"]);assert old["asset"]==USDT
 results=[]
 # A revision uses the original horizon and same original ID in a separate
 # revision table, never counted as a second independent root window.
 c.execute("CREATE TABLE IF NOT EXISTS token_window_revision(id TEXT PRIMARY KEY,window_id TEXT NOT NULL REFERENCES token_window(id),status TEXT NOT NULL,payload TEXT NOT NULL)")
 for asset in (USDT,USDC):
  selected=[e for e in anchors if e["asset"]==asset]
  if not selected:continue
  if asset==USDT:selected=old["anchors"]+selected
  selected.sort(key=lambda e:(e["block"],e["index"]))
  spec={"row":ROW,"chain":CH,"wallet":W,"asset":asset,"anchors":selected,"start":selected[0]["timestamp"],"end":old["end"] if asset==USDT else selected[0]["timestamp"]+259200,"scope":"selected reviewed LI.FI credits, not total incident"}
  spec["id"]=digest(encode([ROW,CH,W,asset,[(e["hash"],e["index"]) for e in selected]]))
  c.commit();z=run(spec,a.db,a.out);results.append(z)
  if asset==USDT:
   c.execute("INSERT INTO token_window_revision VALUES(?,?,?,?)",(z["id"],old["id"],z["status"],encode({"prior":old,"revision":z,"qualification":"expanded selected anchor set; original window retained, no additional branch count"})))
  elif z["status"]=="reconciled":
   detail=json.loads((a.out/"windows"/(z["id"]+".json")).read_text())
   c.execute("INSERT INTO token_window VALUES(?,?,?,?,?)",(z["id"],ROW,CH,z["status"],encode(z)))
   for e in detail["events"]:c.execute("INSERT INTO token_window_event VALUES(?,?,?,?)",(z["id"],e["hash"],e["index"],encode(e)))
 for f in sorted((a.out/"raw").glob("*/*/*.json")):
  obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"];payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
  c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload));c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"lifi-review/"+sha))
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(decisions),"role_reviews":dict(Counter(z["status"] for z in reviews)),"windows":[{k:z.get(k) for k in ("asset","status","anchor_raw","metric","error","events")} for z in results],"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"scope-batch6.json",decisions);dump(a.out/"lifi-role-review.json",reviews);dump(a.out/"lifi-window-reviews.json",results);dump(a.out/"scope-batch6-summary.json",info);print("BATCH6 "+encode(info));c.close()
if __name__=="__main__":main()
