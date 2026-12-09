"""Resolve evidence-backed scope holds without overwriting the original catalog.
The rationale preserves distinctions between nominal issuance and actual extraction.
"""
import argparse,json
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
ROWS=[
("1027","Humanity",21000000,"https://www.humanity.org/hincidentupdate","https://www.theblock.co/news/ecosystems/2026-06-08-humanity-protocol-exploit-404053","Quantstamp June 11 report confirms both existing wallet debits and unauthorized issuance; known combined ETH proceeds exceed USD 21m. Do not assign the combined proceeds exclusively to existing-token theft; aggregate nominal H valuation not used. Tag issuance-assisted extraction for sensitivity."),
("989","Wagyu (XMR1)",13510000,"https://bitquery.io/investigations/xmr1-hyperliquid-hack","https://www.quantstamp.com/blog","Bitquery reports USD 13.51m in buyer payments following unauthorized deployer-account transfers; these are gross realized sales, not independently verified Monero reserve loss or final buyer net loss. Tag for sensitivity analysis; not market capitalization or nominal issuance."),
("1001","BtcTurk",48000000,"https://panews.io/articles/40eb0210-262d-452a-ab3f-75b63d94b95e","https://therecord.media/turkish-crypto-exchange-warns-cyber-incident","Independent traced hot-wallet outflows and operator confirmation of security incident; distinct August 14 2025 episode. Source amount approximate and not operator-admitted final loss."),
("1289","StableMagnet",27000000,"https://www.halborn.com/blog/post/explained-the-stablemagnet-rugpull-june-2021","https://rekt.news/stablemagnet-rekt","Halborn independently documents actual unauthorized pool/user debits via malicious contract backdoor; prior strict review includes this incident. Insider technical theft is distinguished from generic voluntary exit scams; tag for sensitivity analysis. Subsequent returns separate.")
]
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 old=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 ds=[]
 for row,name,amount,src,other,basis in ROWS:
  r=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert r and r["name"]==name
  v=json.loads(r["payload"]);assert v["annual_inclusion"]=="pending" and v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"]
  z={"row":row,"name":name,"year":r["year"],"source":src,"corroboration":other,"source_threshold_estimate_usd":amount,"basis":basis,"decision":"include_final","scope":"identity and threshold only; loss normalization and sensitivity analysis open","prior_payload":v.copy()}
  h=c.execute("SELECT payload FROM scope_hold WHERE row=?",(row,)).fetchone()
  if h:
   z["prior_hold"]=json.loads(h[0]);c.execute("UPDATE scope_hold SET payload=? WHERE row=?",(encode({**z["prior_hold"],"resolution":"source_reviewed_threshold_inclusion","resolution_source":src}),row))
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));ds.append(z)
 assert old==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(ds),"total_scope":c.execute("SELECT count(*) FROM scope_decision").fetchone()[0]}
 dump(a.out/"scope-batch9.json",ds);print("SCOPE9 "+encode(info));c.close()
if __name__=="__main__":main()
