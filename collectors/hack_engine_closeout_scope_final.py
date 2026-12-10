"""Final bounded Wanchain scope decision and explicit identifier reconciliation.

Threshold assessment only; no new incident, no normalized loss or route claims.
"""
import argparse,json
from decimal import Decimal
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import units

ROW="1349"
Q=Decimal("515206545.426856")
SOURCES=[
 {"source":"https://chartexchange.com/symbol/crypto-nightusdt/historical?exchange=binance","market":"Binance NIGHT/USDT","date":"2026-07-19","open":"0.0277","high":"0.0277","low":"0.0264","close":"0.0268","qualification":"published daily OHLC, USDT quote; not raw exchange replay"},
 {"source":"https://coinpaprika.com/vi/coin/night-midnight2?historyRange=all","market":"CoinPaprika USD aggregate","date":"2026-07-19","open":"0.027642","high":"0.027677","low":"0.026416","close":"0.026721","qualification":"published historical daily row from search index; full historical row unavailable in current page rendering"},
 {"source":"https://cryptonewsbytes.com/midnight-got-hacked-through-a-bridge-it-did-not-build-hoskinson-says-that-is-exactly-the-point/","market":"secondary event report","date":"2026-07-20","pre_event_approx":"0.027","qualification":"approximate price before 14:46 UTC, not independent raw trade replay"},
 {"source":"https://www.midnight.foundation/news/update-on-the-wanchain-cardano-bnb-bridge-incident","qualification":"foundation confirms theft via third-party Wanchain bridge"},
 {"source":"https://medium.com/%40wanchain_org/cardano-bnb-chain-bridge-incident-post-mortem-353e465276e7","qualification":"operator confirms 515m NIGHT withdrawal"}
]
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 c=connect(a.db);r=c.execute("SELECT * FROM incident WHERE row=?",(ROW,)).fetchone()
 assert r and r["name"]=="Wanchain"
 v=json.loads(r["payload"]);assert v["annual_inclusion"]=="pending"
 prior=json.loads(c.execute("SELECT payload FROM scope_hold WHERE row=?",(ROW,)).fetchone()[0])
 records=list(c.execute("SELECT chain,hash,status,payload FROM tx WHERE row=? AND chain='cardano'",(ROW,)))
 assert len([x for x in records if x["status"]=="reviewed_movement"])>=4
 # Use the last completed pre-event daily USD close as a documented
 # threshold proxy, not a newly asserted exact-time valuation. Check
 # the prior-day low and separately quoted approximate pre-event price.
 threshold=Decimal(10000000)/Q
 price=Decimal("0.026721");low=Decimal("0.026416")
 assert Q*low>10000000 and Q*Decimal("0.0264")>10000000
 z={"row":ROW,"name":"Wanchain","year":2026,"decision":"include_final","source":SOURCES[4]["source"],"corroboration":SOURCES[3]["source"],"valuation_sources":SOURCES[:3],"quantity_night":str(Q),"threshold_price_usd":str(threshold),"source_threshold_estimate_usd":str(Q*price),"reference_price_usd":str(price),"reference_date":"2026-07-19","prior_day_low_value_usd":str(Q*low),"basis":"Existing assets stolen, not minted. Both independently published pre-event reference series exceed threshold even at prior-day low. Secondary event report agrees approximately. Prior reported post-selloff/event-time range straddles threshold; preserve as sensitivity. Exact minute price and realized proceeds not established. This is threshold inclusion only using last completed pre-event day proxy; do not use as final normalized USD loss.","attempted_raw_api":"Binance 1m endpoint inaccessible through browser; no raw minute data claimed","prior_hold":prior,"prior_payload":v.copy()}
 v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),ROW));c.execute("INSERT INTO scope_decision VALUES(?,?)",(ROW,encode(z)));c.execute("UPDATE scope_hold SET payload=? WHERE row=?",(encode({**prior,"resolution":"pre_event_reference_threshold_inclusion","resolution_source":SOURCES[0]["source"]}),ROW))
 method="independent_pre_event_market_history"
 attempt={"method":method,"source":SOURCES[0]["source"],"result":z["basis"]+" Exact raw minute query unavailable."}
 c.execute("INSERT INTO closeout_attempt VALUES(?,?,?,?)",("scope",ROW,method,encode(attempt)))
 assert c.execute("SELECT count(*) FROM closeout_attempt WHERE stage='scope' AND unit=?",(ROW,)).fetchone()[0]==3
 # Whole outstanding identifier queue: distinguish flag vs actual evidence.
 rows=[]
 for k,u in units(c).items():
  if k[0]!="identifiers" or u["status"]!="open":continue
  row=k[1];inc=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone()
  cs=[{"kind":x["kind"],"payload":json.loads(x["payload"])} for x in c.execute("SELECT kind,payload FROM candidate WHERE row=?",(row,))]
  ts=[dict(x) for x in c.execute("SELECT chain,hash,status FROM tx WHERE row=?",(row,))]
  hist=[json.loads(x[0]) for x in c.execute("SELECT payload FROM closeout_attempt WHERE stage='identifiers' AND unit=?",(row,))]
  reason="flagged_missing" if inc["identifier_missing"] else "flag_clear_but_no_verified_registry_record"
  rows.append({**u,"reason_code":reason,"candidate_count":len(cs),"candidates":cs,"known_records":ts,"attempts":hist,"attempts_remaining":3-len(hist)})
 dump(a.out/"identifier-reconciliation.json",rows);dump(a.out/"wanchain-final-scope.json",z)
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 print("SCOPE_FINAL "+encode({k:z[k] for k in ("row","decision","quantity_night","source_threshold_estimate_usd","prior_day_low_value_usd")}))
 print("IDENTIFIER_GAPS "+encode({"count":len(rows),"reasons":dict(Counter(x["reason_code"] for x in rows)),"rows":[{k:x[k] for k in ("unit","name","year","reason_code","candidate_count","attempts_remaining")} for x in rows]}))
 c.close()
if __name__=="__main__":main()
