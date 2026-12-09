"""Fixed, reproducible progress index for the eight research tasks.
Coverage proxies, not a prediction of remaining effort or claim of completeness.
Missing finalization flags receive zero rather than inferred success.
"""
import argparse,json
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,dump,encode

def report(c):
    cohort=list(c.execute("SELECT * FROM incident"));n=len(cohort);assert n>0
    tx=list(c.execute("SELECT * FROM tx"));nt=len(tx);s=Counter(t["status"] for t in tx)
    historical=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0])
    reg=list(c.execute("SELECT * FROM metric_regression WHERE status='matched'"))
    roots=[json.loads(r["payload"]) for r in c.execute("SELECT * FROM token_window WHERE status='reconciled'")]
    # Include independently reconciled invariant-share positions, not the
    # failed token-denominated representation of the same position.
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='share_window'").fetchone():
        shares=[json.loads(r["payload"]) for r in c.execute("SELECT * FROM share_window WHERE status='reconciled'")]
        assert not {x["id"] for x in roots}&{x["id"] for x in shares}
        roots+=shares
    downstream=[json.loads(r["payload"]) for r in c.execute("SELECT * FROM downstream_window WHERE status='reconciled'")]
    metric_rows={r["row"] for r in reg}|{r["row"] for r in roots if r.get("metric_eligible") and not any(e.get("kind")=="unwrap_weth" for e in r.get("frontier",[]))}
    window_rows={r["row"] for r in reg}|{r["row"] for r in roots}
    # Exact spent-outpoint metrics are measured branches but not full
    # address-history windows. Count incident once, do not inflate stage 3.
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='utxo_metric'").fetchone():
        utxo=[json.loads(r["payload"]) for r in c.execute("SELECT * FROM utxo_metric WHERE status='verified'")]
        metric_rows|={r["row"] for r in utxo if r["metric_eligible"]}
    # Historical reconciled windows not captured by matched regressions are
    # excluded from this conservative incident coverage proxy.
    annual_final=sum(json.loads(r["payload"]).get("annual_inclusion") in {"include_final","exclude_final"} for r in cohort)
    ids=sum(not r["identifier_missing"] for r in cohort)
    roles=s["reviewed_movement"]+s["branch_movement_bound_verified"]+s["reviewed_separate_role"]+s["reviewed_nonmovement"]
    separated=s["reviewed_separate_role"]+s["reviewed_nonmovement"]
    unresolved=s["role_unresolved"]+s["source_role_only"]
    verified=c.execute("SELECT count(*) FROM task WHERE stage='decode_receipt' AND state='verified'").fetchone()[0]
    parts=[
      ("cohort_finalization",annual_final,n,"final inclusion flags in working cohort"),
      ("identifiers",ids,n,"not flagged missing identifier; candidate-only cases excluded"),
      ("window_coverage",len(window_rows),n,"incidents with reconciled measured historical or new root window"),
      ("economic_role_review",roles,nt,"source-ledger classified movement, separate role or nonmovement"),
      ("metrics",len(metric_rows),n,"incident with at least one measured root branch; excludes WETH conversion-only"),
      ("exception_review",separated,separated+unresolved,"separate/nonmovement decisions vs those plus unresolved and source-only roles"),
      ("receipt_quality",verified,nt,"chain-specific verified transaction observations, not final route audit"),
      ("annual_statistics",0,7,"final annual research statistics approved; coverage tables are not final statistics"),
    ]
    stages=[{"task":i+1,"key":k,"numerator":a,"denominator":b,"percent":round(100*a/b,2) if b else 0,"definition":d} for i,(k,a,b,d) in enumerate(parts)]
    index=round(sum(100*a/b if b else 0 for _,a,b,_ in parts)/8,2)
    statuses=Counter(r[0] for r in c.execute("SELECT status FROM swap_settlement"))
    return {"method":"equal_weight_8_coverage_proxies_v1","progress_percent":index,"stages":stages,"cohort":n,"ledger_transactions":nt,"root_reconciled":len(roots),"downstream_reconciled":len(downstream),"root_metric_incidents":len(metric_rows),"pool_settlement_statuses":dict(statuses),"complete_incident_routes":historical["summary"]["complete_tool_classified_routes"],"qualification":"Index tracks observable coverage, not remaining time or true percentage of full research. Denominators are the current working cohort and ledger; coverage can decline when they expand. Final scope, full routes and yearly statistics are still open."}
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    v=report(c);c.execute("CREATE TABLE IF NOT EXISTS progress_snapshot(method TEXT PRIMARY KEY,payload TEXT NOT NULL)");c.execute("INSERT OR REPLACE INTO progress_snapshot VALUES(?,?)",(v["method"],encode(v)));c.commit();dump(a.out/"research-progress.json",v);print("PROGRESS "+encode(v));c.close()
if __name__=="__main__":main()
