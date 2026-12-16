"""Revise a material loss-valuation ambiguity and preserve original evidence.
Public source references concern historical loss valuation only.
"""
import argparse,json
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
ROW="623"
SOURCES=[
 {"url":"https://medium.com/hedgey/hedgey-exploit-post-mortem-784e9860fd8d","published":"2024-04-29","finding":"Operator describes roughly USD 45m as notional, including a large illiquid-token component."},
 {"url":"https://www.certik.com/blog/hedgey-finance-incident-analysis","published":"2024-05-06","finding":"CertiK disputes the widely reported USD 44m estimate because multiplication by the quoted token price ignores liquidity."}]
REASON="The theft itself is established, but the published notional figure is explicitly disputed by an independent security report. An independently comparable valuation meeting the USD 10m threshold is not established. This is scope uncertainty, not a claim that the theft did not occur or that assets had zero value."
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 c=connect(a.db);u={(v["stage"],v["unit"]):v for v in json.loads((o/"closeout-ledger.json").read_text())}
 r=c.execute("SELECT payload FROM incident WHERE row=?",(ROW,)).fetchone();v=json.loads(r[0]);assert v["annual_inclusion"]=="include_final"
 assert all(u[s,ROW]["status"]=="open" and u[s,ROW]["attempts_logged"]==0 for s in ("windows","metrics","routes"))
 assert u["scope",ROW]["attempts_logged"]==0
 revision={"row":ROW,"old_inclusion":"include_final","new_inclusion":"pending","reason":REASON,"sources":SOURCES,"reviewed_on":"2026-12-11","qualification":"Published report text checked in this session; full response bodies not archived. No new chain data or exact USD loss estimate.","prior_payload":v}
 c.execute("CREATE TABLE IF NOT EXISTS publication_scope_revision_v2(row TEXT PRIMARY KEY,payload TEXT NOT NULL)")
 c.execute("INSERT INTO publication_scope_revision_v2 VALUES(?,?)",(ROW,encode(revision)))
 c.execute("UPDATE incident SET payload=? WHERE row=?",(encode({**v,"annual_inclusion":"pending","publication_scope_revision_v2":{k:x for k,x in revision.items() if k!="prior_payload"}}),ROW))
 attempts=[{"method":"operator_notional_loss_report_review","source":SOURCES[0]["url"],"result":SOURCES[0]["finding"]},{"method":"independent_security_valuation_review","source":SOURCES[1]["url"],"result":SOURCES[1]["finding"]},{"method":"comparable_threshold_eligibility_review","source":"hedgey-scope-revision.json; final-audit/closeout-policy.md","result":REASON}]
 decisions=[{"stage":"scope","unit":ROW,"status":"closed_limited","reason":REASON,"impact":"Retain in working registry and sensitivity analysis, omit from strict denominator.","evidence":[x["url"] for x in SOURCES]+["hedgey-scope-revision.json"],"attempts":attempts}]
 for stage,impact in (("windows","No measured initial balance is inferred."),("metrics","No incident-wide timing estimate is inferred."),("routes","Tool states remain unknown, not verified absent.")):
  blocker="Strict eligibility remains uncertain following source and valuation review. No further measurement required for the primary cohort; not a claim that data cannot exist."
  decisions.append({"stage":stage,"unit":ROW,"status":"closed_limited","reason":blocker,"impact":impact,"evidence":["hedgey-scope-revision.json"]+[x["url"] for x in SOURCES],"structural_blocker":blocker,"attempts":[{"method":"scope_eligibility_prerequisite_review","source":"hedgey-scope-revision.json","result":REASON}]})
 assert c.execute("SELECT count(*) FROM incident").fetchone()[0]==145
 assert c.execute("SELECT count(*) FROM tx").fetchone()[0]==537
 assert sum(json.loads(x[0])["annual_inclusion"]=="include_final" for x in c.execute("SELECT payload FROM incident"))==139
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"))
 c.commit();c.close();dump(o/"hedgey-scope-revision.json",revision);dump(o/"hedgey-scope-decisions.json",{"decisions":decisions})
 print("HEDGEY_SCOPE "+encode({"working_rows":145,"primary_before":140,"primary_after":139,"new_scope_hold":1,"new_measurements":0}))
if __name__=="__main__":main()
