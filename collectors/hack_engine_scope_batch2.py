"""Batch 2: independently sourced inclusion flags and exact recovery-role corrections.
Original catalog loss is not overwritten. Role certainty and amount certainty are separate."""
import argparse,json,time
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm

SCOPE=[
("319","Harvest Finance",2020,"https://harvest.finance/docs/other/security/incidents/fusdc-fusdt-economic-attack-oct-26-2020",24000000,"Official vault drain, October 26"),
("736","Eminence",2020,"https://www.theblock.co/news/defi/2020-09-29-yfi-eminence-defi-protocol-exploited-79061",15000000,"Initial drain before $8m return; unfinished protocol but user funds held by contracts"),
("1384","AscenDEX",2021,"https://www.theblock.co/news/regulation/2021-12-12-crypto-exchange-ascendex-hacked-for-78-million-in-latest-swindle-127231",77700000,"December 11 hot-wallet compromise"),
("1224","BitMart",2021,"https://www.theblock.co/news/markets/2021-12-04-crypto-exchange-bitmart-reportedly-hacked-for-100-million-126367",150000000,"Exchange-confirmed lower estimate; catalog estimate not overwritten"),
("477","Vulcan Forged",2021,"https://decrypt.co/88177/hacker-steals-140-million-from-polygon-gaming-platform-nft-marketplace-vulcan-forged",140000000,"Custodial wallet keys compromised December 13"),
("687","Liquid Global",2021,"https://www.elliptic.co/insights/liquid-exchange-hacked-94-million-stolen/",97000000,"August 19 exchange wallet loss; updated Elliptic estimate"),
("1233","Vee Finance",2021,"https://www.coindesk.com/tech/2021/09/21/vee-finance-hit-for-35m-in-second-major-exploit-on-avalanche",35000000,"September Avalanche protocol exploit"),
("592","Grim Finance",2021,"https://www.coindesk.com/tech/2021/12/20/fantom-defi-project-grim-finance-exploited-for-30m",30000000,"December vault theft; publication date distinct"),
("588","Indexed Finance",2021,"https://blocksec.com/blog/the-analysis-of-indexed-finance-security-incident",16000000,"October Ethereum pool exploit"),
("1305","Deribit",2022,"https://insights.deribit.com/exchange-updates/1-november-incident-report-and-next-steps/",28000000,"Official November 1 hot-wallet incident"),
("1274","Nomad",2022,"https://www.theblock.co/news/ecosystems/2022-08-01-nomad-cross-chain-crypto-bridge-suffers-possible-exploit-160731",190000000,"August bridge asset theft"),
("338","Qubit",2022,"https://www.coindesk.com/markets/2022/01/28/defi-protocol-qubit-finance-exploited-for-80m",80000000,"January bridge asset theft"),
("466","Crypto-com",2022,"https://www.coindesk.com/business/2022/01/20/cryptocom-says-hackers-stole-nearly-34m-from-users",33800000,"January 17 unauthorized withdrawals; catalog January 18 retained"),
("962","Euler V1",2023,"https://euler.finance/blog/war-peace-behind-the-scenes-of-eulers-240m-exploit-recovery",197000000,"Official initial theft estimate, not eventual recovery"),
("1043","Mixin Network",2023,"https://www.theblock.co/news/regulation/2023-09-24-mixin-network-suspends-services-after-hack-involving-200-million-in-funds-252698",200000000,"September 23 cloud compromise"),
("276","Poloniex",2023,"https://www.theblock.co/news/ecosystems/2024-01-01-the-10-largest-crypto-hacks-and-exploits-of-2023-268831",120000000,"November hot-wallet theft"),
("1038","CoinEx",2023,"https://www.investing.com/news/economy/blockchain-analysts-suspect-n-korealinked-hackers-behind-70m-crypto-theft-3175793",70000000,"September exchange theft, updated reported estimate"),
("381","DMM Bitcoin",2024,"https://www.fbi.gov/news/press-releases/fbi-dc3-and-npa-identification-of-north-korean-cyber-actors-tracked-as-tradertraitor-responsible-for-theft-of-308-million-from-bitcoindmmcom",308000000,"May 31 theft confirmed by FBI, DC3, NPA"),
("533","WazirX: India",2024,"https://www.elliptic.co/insights/235-million-lost-by-wazirx-in-north-korea-linked-breach/",235000000,"July multisig compromise"),
("185","Munchables",2024,"https://www.theblock.co/news/regulation/2024-03-27-munchables-recovers-62-million-taken-in-security-breach-284927",62000000,"March theft followed by return; initial theft criterion"),
("1301","Radiant V2",2024,"https://medium.com/%40RadiantCapital/radiant-post-mortem-fecd6cd38081",50000000,"Official October 16 incident, distinct from January exploit"),
("590","LiFi Finance",2024,"https://li.fi/knowledge-hub/incident-report-16th-july?s=09",11600000,"Official revised loss above threshold; catalog $9.73m preserved"),
("1382","Cetus CLMM",2025,"https://www.elliptic.co/insights/cetus-protocol-hacked-for-more-than-200-million/",200000000,"May 22 Sui incident; conservative lower estimate"),
("1323","CoinDCX",2025,"https://coindcx.com/blog/announcements/incident-report-july-19-2025",44000000,"Official July 19 report"),
("961","Phemex",2025,"https://therecord.media/69-million-stolen-cyberattack-crypto-platform-phemex",69000000,"January 23 hot-wallet theft; lower estimate"),
("1365","Infini",2025,"https://www.certik.com/blog/0xinfini-incident-analysis",49000000,"February 24 exploit"),
("977","Drift Trade",2026,"https://www.drift.trade/updates/incident-recovery-update-april-16-2026-now",295000000,"April 1 exploit, outstanding losses stated in April 16 report"),
]
RECOVERY=[
("0xb17e03e2467167b020f4fbe2b6f4c0f1dada09e82105f283ad3c4003a9d43469","0x03b54a6e9a984069379fae1a4fc4dbae93b3bccd","0xa4c92d7482066878bb1e2c0510f42b20d79a7ea9",5*10**18,261500000000000000000),
("0xe113177dc8a9943c2c920d042b024eea18589da9c710e795d26a811d1c2a29a5","0x7ceb23fd6bc0add59e62ac25578270cff1b9f619","0xa4c92d7482066878bb1e2c0510f42b20d79a7ea9",8*10**18,441800000000000000000),
("0xed42e9b9f44b080c0b4a8b895a08fca3be3e47866d97b263cbdf85c46dfa5e8a","0xd7bb095a60d7666d4a6f236423b47ddd6ae6cfa7","0xae7e16caa7a4d572fff09924bf077a89485850cb",92*10**18,361920000000000000000)]
SOURCE="https://blog.kyberswap.com/post-mortem-kyberswap-elastic-exploit/"
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 start=time.perf_counter();c=connect(a.db)
 decisions=[];reviews=[];holds=[]
 for row,name,year,url,amount,basis in SCOPE:
  r=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert r and r["name"]==name and r["year"]==year
  v=json.loads(r["payload"]);assert v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"] and amount>=10000000
  assert v["annual_inclusion"]=="pending"
  z={"row":row,"name":name,"year":year,"source":url,"source_reported_usd":amount,"basis":basis,"decision":"include_final","scope":"identity and USD 10m initial theft threshold; not final normalized loss or catalog closure","prior_payload":v.copy()}
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));decisions.append(z)
 for h,asset,sender,reported,observed in RECOVERY:
  t=c.execute("SELECT * FROM tx WHERE row='992' AND chain='polygon' AND hash=?",(h,)).fetchone();assert t and t["status"]=="source_role_only"
  data,status,refs=evm_receipt(c,"polygon",h);assert status=="verified";r,ts=data;assert int(r["status"],16)==1
  d=decode_evm("polygon",r);assert d["operation"]=="direct_erc20_transfer" and len(d["transfers"])==1
  e=d["transfers"][0];assert (e["asset"],e["from"],e["to"],int(e["raw"]))==(asset,sender,"0x8180a5ca4e3b94045e05a9313777955f7518d757",observed)
  assert ts>int(datetime(2023,11,22,22,54,9,tzinfo=timezone.utc).timestamp())+259200
  v=json.loads(t["payload"]);z={"row":"992","chain":"polygon","hash":h,"source":SOURCE,"source_transaction_link":"https://polygonscan.com/tx/"+h,"status":"recovery_role_verified_amount_discrepancy_open","reported_raw":str(reported),"observed_raw":str(observed),"observed_event":e,"receipt_refs":refs,"timestamp":ts,"prior_payload":v.copy(),"qualification":"Official recovery transaction link and confirmed Exploiter 2 sender match exact recipient; amount discrepancy remains open; observed amount not substituted into report or approved recovery totals"}
  v["status"]="reviewed_separate_role";v["reviewed_roles"]=sorted(set(v.get("reviewed_roles",[])+["recovery_outside_72h","source_amount_discrepancy_open"]))
  v.setdefault("additional_review",[]).append({k:x for k,x in z.items() if k!="prior_payload"})
  c.execute("UPDATE tx SET status=?,payload=? WHERE row='992' AND chain='polygon' AND hash=?",(v["status"],encode(v),h))
  c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode(["992","polygon",h,"recovery_role_v2"])),"992","polygon",h,encode(z)));reviews.append(z)
 # Timing exclusions are separate from economic role classification.
 c.execute("CREATE TABLE IF NOT EXISTS temporal_review(id TEXT PRIMARY KEY,row TEXT NOT NULL,chain TEXT NOT NULL,hash TEXT NOT NULL,payload TEXT NOT NULL)")
 midnight=int(datetime(2026,4,1,tzinfo=timezone.utc).timestamp())
 for t in c.execute("SELECT t.*,o.payload AS obs FROM tx t JOIN task q USING(row,chain,hash) JOIN observation o ON q.id=o.task_id WHERE t.row='977' AND q.stage='decode_receipt' AND t.status='role_unresolved'"):
  o=json.loads(t["obs"])
  if o["status"]=="verified" and o["timestamp"]<midnight:
   z={"row":t["row"],"chain":t["chain"],"hash":t["hash"],"timestamp":o["timestamp"],"status":"before_documented_incident_date","source":"https://www.drift.trade/updates/incident-recovery-update-april-16-2026-now","qualification":"Excluded from post-incident metrics only; role and preparation intent remain unresolved"}
   c.execute("INSERT OR REPLACE INTO temporal_review VALUES(?,?,?,?,?)",(digest(encode([t["row"],t["chain"],t["hash"]])),t["row"],t["chain"],t["hash"],encode(z)));holds.append(z)
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(decisions),"total_scope":c.execute("SELECT count(*) FROM scope_decision").fetchone()[0],"recovery_roles":len(reviews),"amount_holds":len(reviews),"preincident_temporal_exclusions":len(holds),"ledger_statuses":dict(Counter(r[0] for r in c.execute("SELECT status FROM tx"))),"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"scope-batch2.json",decisions);dump(a.out/"recovery-role-batch2.json",reviews);dump(a.out/"temporal-review-batch2.json",holds);dump(a.out/"scope-batch2-summary.json",info);print("SCOPE2 "+encode(info));c.close()
if __name__=="__main__":main()
