"""Resolve two scope holds and quantify remaining threshold uncertainty.
No change to source-ledger roles, loss amounts or dates."""
import argparse,json
from decimal import Decimal
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
ROWS=[
("1313","Grinex","https://www.trmlabs.com/ko/resources/blog/sanctioned-russian-exchange-grinex-and-kyrgyzstani-exchange-tokenspot-hit-in-usd-15-million-theft","https://www.chainalysis.com/blog/sanctioned-grinex-exchange-suspends-operations/","https://www.theblock.co/news/markets/2026-04-16-russia-linked-grinex-exchange-suspends-operations-15-million-hack-hostile-states-397814",13100000,"Operator $13.1m estimate corroborated by independent traced withdrawals. TRM aggregate includes a small separate TokenSpot incident; do not add TokenSpot or claim attribution to a state actor. Elliptic dates outflow April 15; April 16 is disclosure."),
("200","COLDCARD","https://blog.coinkite.com/coldcard-postmortem-published/","https://www.trmlabs.com/resources/blog/the-largest-hardware-wallet-exploit-of-2026-inside-the-usd-116-million-coldcard-hack","https://bitquery.io/investigations/coldcard-wallet-hack",116000000,"Confirmed common product vulnerability and independently estimated losses across four waves. Group as product-level incident for threshold coverage; no inference of single attacker or instantaneous loss. Exclude aggregate event from single-anchor speed metrics; sensitivity analysis for noncustodial hardware wallet scope.")]
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 old=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")];ds=[]
 for row,name,src,other,third,amount,basis in ROWS:
  r=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert r and r["name"]==name
  v=json.loads(r["payload"]);assert v["annual_inclusion"]=="pending" and v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"]
  h=c.execute("SELECT payload FROM scope_hold WHERE row=?",(row,)).fetchone();assert h
  prior=json.loads(h[0])
  z={"row":row,"name":name,"year":r["year"],"source":src,"corroboration":other,"additional_source":third,"source_threshold_estimate_usd":amount,"basis":basis,"decision":"include_final","scope":"threshold and identity only; normalized loss open","prior_payload":v.copy(),"prior_hold":prior}
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));ds.append(z)
  c.execute("UPDATE scope_hold SET payload=? WHERE row=?",(encode({**prior,"resolution":"source_reviewed_threshold_inclusion","resolution_source":src}),row))
 q=Decimal("515206545.426856");threshold=Decimal(10000000)/q
 hs=[
 {"row":"1349","name":"Wanchain","decision":"hold","quantity_night":str(q),"threshold_price_usd":str(threshold),"low_price_usd":"0.0175","high_price_usd":"0.0195","low_value_usd":str(q*Decimal("0.0175")),"high_value_usd":str(q*Decimal("0.0195")),"source":"https://medium.com/%40wanchain_org/cardano-bnb-chain-bridge-incident-post-mortem-353e465276e7","valuation_source":"https://softstack.io/blog/july-2026-protocol-recap","reason":"Reported attack-time price interval straddles threshold; not a verified independent pre-event trade series. No arbitrary price selection."},
 {"row":"7","name":"PlayDapp","decision":"hold","source":"https://playdapp.medium.com/playdapp-post-mortem-on-the-hacking-incident-361b4ddfb5a1","corroboration":"https://www.elliptic.co/insights/crypto-gaming-platform-playdapp-suffers-290-million-breach/","reason":"Nominal unauthorized minted token valuation does not demonstrate >= USD 10m in existing asset theft or realized extraction. No verified realized amount in reviewed sources."}]
 for z in hs:
  r=c.execute("SELECT * FROM incident WHERE row=?",(z["row"],)).fetchone();assert r and r["name"]==z["name"] and json.loads(r["payload"])["annual_inclusion"]=="pending"
  h=c.execute("SELECT payload FROM scope_hold WHERE row=?",(z["row"],)).fetchone()
  if h:z["prior_hold"]=json.loads(h[0])
  c.execute("INSERT OR REPLACE INTO scope_hold VALUES(?,?)",(z["row"],encode(z)))
 assert old==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(ds),"total_scope":c.execute("SELECT count(*) FROM scope_decision").fetchone()[0],"remaining_holds":len(hs)}
 dump(a.out/"scope-batch10.json",ds);dump(a.out/"scope-batch10-holds.json",hs);print("SCOPE10 "+encode(info));c.close()
if __name__=="__main__":main()
