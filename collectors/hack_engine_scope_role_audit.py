"""Source-grounded cohort inclusion and recovery role audit.
Inclusion is independent of full route coverage. Original catalog fields
and canonical source snapshot are immutable; preserve before/after decisions.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm

# External corroboration of theft above threshold, not normalized loss amounts.
SCOPE={
"100":("Stake.com",2023,"https://www.fbi.gov/news/press-releases/fbi-identifies-lazarus-group-cyber-actors-as-responsible-for-theft-of-41-million-from-stakecom","approximately USD 41m stolen from the service"),
"1059":("Ronin Bridge",2022,"https://www.fbi.gov/news/press-releases/fbi-statement-on-attribution-of-malicious-cyber-activity-posed-by-the-democratic-peoples-republic-of-korea","USD 620m theft reported March 29; withdrawal and discovery dates distinct"),
"1242":("Upbit",2025,"https://www.theblock.co/news/regulation/2025-11-28-upbit-says-emergency-audit-of-30m-hack-uncovered-flaw-that-could-expose-private-keys-380764","revised KRW 44.5bn approximately USD 30m; November 27 local date corresponds to November 26 UTC"),
"188":("Furucombo",2021,"https://medium.com/furucombo/furucombo-post-mortem-march-2021-ad19afd415e","project reports USD 15m stolen from 22 users via platform exploit"),
"337":("Balancer V2",2025,"https://research.checkpoint.com/2025/how-an-attacker-drained-128m-from-balancer-through-rounding-error-exploitation/","USD 128.64m reported across networks; no inference that all forks belong to same row"),
"516":("Harmony Bridge",2022,"https://www.fbi.gov/news/press-releases/fbi-confirms-lazarus-group-cyber-actors-responsible-for-harmonys-horizon-bridge-currency-theft","USD 100m stolen; reported June 24"),
"902":("Wintermute",2022,"https://www.theblock.co/news/defi/2022-09-20-wintermute-ceo-gaevoy-updates-on-hack-says-firm-will-continue-on-chain-trading-171559","CEO confirmed USD 160m Ethereum incident in September; distinct from earlier Wintermute incident"),
"992":("KyberSwap Elastic",2023,"https://blog.kyberswap.com/post-mortem-kyberswap-elastic-exploit/","primary extraction approximately USD 48.89m; locked assets not required to meet threshold"),
"799":("KuCoin",2020,"https://www.chainalysis.com/blog/kucoin-hack-2020-defi-uniswap/","over USD 275m stolen September 25; catalog September 29 date remains unmodified"),
"1226":("Pickle",2020,"https://rekt.news/pickle-finance-rekt","19.7m DAI drained from cDAI jar; source published November 22"),
"370":("Badger DAO",2021,"https://rekt.news/badger-rekt","USD 120m taken through compromised frontend"),
"1018":("Poly Network",2021,"https://www.chainalysis.com/blog/poly-network-hack-august-2021/","USD 612m stolen August 2021; later return does not negate initial theft"),
"1256":("Popsicle Finance",2021,"https://rekt.news/popsicle-rekt","approximately USD 20m gone; publication August 4 distinct from UTC event date"),
"540":("Bybit",2025,"https://www.fbi.gov/investigate/cyber/alerts/2025/north-korea-responsible-for-1-5-billion-bybit-hack","approximately USD 1.5bn stolen February 21"),
}
SOURCE="https://blog.kyberswap.com/post-mortem-kyberswap-elastic-exploit/"
# Exact links from postmortem, expected integer token amounts when unambiguous.
RECOVERY={
"0x145630f201fcfced20efc1d2269b02103173a380f2098e0e34efa2a05ad3f068":("avalanche","0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664",361876000000,"361876 USDC"),
"0x3ab5b8feaf93720e2c7c076cb2b516ce1345ce2f9619b58545f69f9845a2ceed":("avalanche","0xc7198437980c041c805a1edcba50c1ce5db95118",119770000000,"119770 USDT"),
"0x5f65f63eeefb424eaee6390da74442bb71c61c55ad1758256c1a8294cee89e87":("avalanche","0xfab550568c688d5d8a52c7d794cb93edc26ec0ec",26932000000,"26932 axlUSDC"),
"0xb17e03e2467167b020f4fbe2b6f4c0f1dada09e82105f283ad3c4003a9d43469":("polygon","0x03b54a6e9a984069379fae1a4fc4dbae93b3bccd",5*10**18,"5 wstETH"),
"0xe113177dc8a9943c2c920d042b024eea18589da9c710e795d26a811d1c2a29a5":("polygon","0x7ceb23fd6bc0add59e62ac25578270cff1b9f619",8*10**18,"8 WETH"),
"0xed42e9b9f44b080c0b4a8b895a08fca3be3e47866d97b263cbdf85c46dfa5e8a":("polygon","0xd7bb095a60d7666d4a6f236423b47ddd6ae6cfa7",92*10**18,"92 axl-wstETH"),
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 start=time.perf_counter();c=connect(a.db)
 c.executescript("""CREATE TABLE IF NOT EXISTS scope_decision(row TEXT PRIMARY KEY REFERENCES incident(row),payload TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS economic_role_revision(id TEXT PRIMARY KEY,row TEXT NOT NULL,chain TEXT NOT NULL,hash TEXT NOT NULL,payload TEXT NOT NULL);""")
 decisions=[];reviews=[]
 for row,(name,year,source,reason) in SCOPE.items():
  r=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert r and r["name"]==name and r["year"]==year
  v=json.loads(r["payload"]);assert v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"] and int(v["catalog_loss_usd"])>=10000000
  assert v["annual_inclusion"] in {"pending","include_final"}
  z={"row":row,"name":name,"year":year,"source":source,"basis":reason,"decision":"include_final","scope":"inclusion threshold and identity only; loss normalization, route coverage, catalog date correction and global catalog closure remain separate","prior_payload":v.copy()}
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT OR IGNORE INTO scope_decision VALUES(?,?)",(row,encode(z)));decisions.append(z)
 for h,(ch,asset,expected,label) in RECOVERY.items():
  t=c.execute("SELECT * FROM tx WHERE row='992' AND chain=? AND hash=?",(ch,h)).fetchone();assert t and t["status"]=="source_role_only"
  data,status,refs=evm_receipt(c,ch,h);assert status=="verified";r,ts=data;assert int(r["status"],16)==1
  d=decode_evm(ch,r);assert d["operation"]=="direct_erc20_transfer" and len(d["transfers"])==1
  e=d["transfers"][0];assert e["asset"]==asset and e["to"]=="0x8180a5ca4e3b94045e05a9313777955f7518d757"
  assert ts>int(datetime(2023,11,22,22,54,9,tzinfo=timezone.utc).timestamp())+259200
  z={"row":"992","chain":ch,"hash":h,"source":SOURCE,"reported_amount":label,"expected_raw":str(expected),"observed":e,"timestamp":ts,"receipt_refs":refs,"status":"recovery_outside_72h" if int(e["raw"])==expected else "hold:source_amount_discrepancy"}
  if int(e["raw"])==expected:
   v=json.loads(t["payload"]);z["prior_payload"]=v.copy();v["status"]="reviewed_separate_role";v["reviewed_roles"]=sorted(set(v.get("reviewed_roles",[])+["recovery_outside_72h"]))
   v.setdefault("additional_review",[]).append({k:x for k,x in z.items() if k!="prior_payload"})
   c.execute("UPDATE tx SET status=?,payload=? WHERE row='992' AND chain=? AND hash=?",(v["status"],encode(v),ch,h))
  c.execute("INSERT OR IGNORE INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode(["992",ch,h,"recovery_v1"])), "992",ch,h,encode(z)));reviews.append(z)
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 summary={"scope_decisions":len(decisions),"recovery_reviews":dict(Counter(x["status"] for x in reviews)),"total_transactions":c.execute("SELECT count(*) FROM tx").fetchone()[0],"seconds":round(time.perf_counter()-start,3)}
 dump(a.out/"scope-decisions.json",decisions);dump(a.out/"recovery-role-review.json",reviews);dump(a.out/"scope-role-summary.json",summary);print("SCOPE_ROLE "+encode(summary));c.close()
if __name__=="__main__":main()
