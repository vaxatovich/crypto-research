"""Fifth narrow scope batch and pNetwork incident crosswalk; keep historical holds."""
import argparse,json,time
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
SOURCES=json.loads("[[\"215\",\"pNetwork\",2021,12000000,\"https://medium.com/pnetwork/pnetwork-post-mortem-pbtc-on-bsc-exploit-170890c58d5f\",\"https://bitminer.io/ledger/incident/pnetwork-2021-10-04/\",\"2021-09-19\",\"277 BTC collateral stolen; exact description crosswalk confirms catalog date is erroneous, not separate event\"],[\"1201\",\"Curve DEX\",2023,22000000,\"https://llamarisk.com/research/curve-pool-reentrancy-exploit-postmortem\",\"https://alchemixfi.medium.com/curve-exploit-post-mortem-7142e78bc339\",\"2023-07-30\",\"alETH pool alone exceeds threshold; avoid protective withdrawals and flash loan; aggregate loss open\"],[\"1056\",\"BingX\",2024,43000000,\"https://www.theblock.co/news/markets/2024-09-20-crypto-exchange-bingx-faces-an-estimated-43-million-security-exploit-peckshield-317448\",\"https://immunefi.com/blog/research/immunefi-crypto-losses-2024-report/\",\"2024-09-19\",\"reported Sept 20 04:00 UTC+8 corresponds to Sept 19 UTC, exact anchor open\"],[\"1122\",\"PrismaLST\",2024,11000000,\"https://www.llamarisk.com/research/risk-prisma-finance-incident-march-28-2024-post-mortem\",\"https://www.certik.com/blog/prisma-finance-incident-analysis\",\"2024-03-28\",\"collateral outflows from trove owners; copycats distinct\"],[\"248\",\"UwU Lend\",2024,19300000,\"https://www.coindesk.com/business/2024/06/10/defi-protocol-uwu-lend-suffers-193m-expolit-arkham\",\"https://www.theblock.co/news/regulation/2024-06-13-uwu-lend-second-hack-this-week-299901\",\"2024-06-10\",\"first incident, June 13 separate below threshold\"],[\"623\",\"Hedgey\",2024,44600000,\"https://immunefi.com/blog/research/immunefi-crypto-losses-2024-report/\",\"https://www.certik.com/blog/hedgey-finance-incident-analysis\",\"2024-04-19\",\"reported valuation includes BONUS on Arbitrum; liquid realizable amount not established\"],[\"707\",\"Indodax\",2024,20000000,\"https://www.theblock.co/news/business/2024-09-10-indodax-15-million-loss-exploits-peckshield-315744\",\"https://www.coindesk.com/markets/2024/09/11/indonesian-crypto-exchange-indodax-hacked-for-22m-pauses-activity-before-bigger-hit\",\"2024-09-10\",\"approximate lower reported threshold; chain totals open\"]]")
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 decisions=[]
 for row,name,year,amount,url,other,date,basis in SOURCES:
  r=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert r and r["name"]==name and r["year"]==year
  v=json.loads(r["payload"]);assert v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"] and v["annual_inclusion"]=="pending" and amount>=10000000
  z={"row":row,"name":name,"year":year,"source":url,"corroboration":other,"source_threshold_estimate_usd":amount,"source_event_date":date,"catalog_date":v["date_utc"],"catalog_loss_usd":v["catalog_loss_usd"],"basis":basis,"decision":"include_final","scope":"identity and threshold only; original fields retained","prior_payload":v.copy()}
  if row=="215":
   assert "277" in v["broad_reason"];hold=c.execute("SELECT payload FROM scope_hold WHERE row=?",(row,)).fetchone();assert hold
   z["resolved_hold"]=json.loads(hold[0])
   c.execute("UPDATE scope_hold SET payload=? WHERE row=?",(encode({**z["resolved_hold"],"resolution":"identity_crosswalk_confirmed","source":url,"canonical_event_date":date}),row))
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));decisions.append(z)
 assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(decisions),"total_scope":c.execute("SELECT count(*) FROM scope_decision").fetchone()[0],"resolved_hold":"pNetwork"}
 dump(a.out/"scope-batch5.json",decisions);print("SCOPE5 "+encode(info));c.close()
if __name__=="__main__":main()
