"""Finite research closeout tracker; separate from observable coverage v1.

Automatic completion only for explicitly resolved scope, verified identifier
and classified known-role bundles. Other stages require explicit review.
"""
import argparse,csv,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump

STAGES=("scope","identifiers","roles","windows","metrics","routes","qc","annual")
CLOSED={"closed_supported","closed_limited","not_applicable"}
ROLE_OK={"reviewed_movement","branch_movement_bound_verified","reviewed_separate_role","reviewed_nonmovement"}
COHORT=145
def units(c):
    inc={r["row"]:dict(r) for r in c.execute("SELECT * FROM incident")}
    assert len(inc)==COHORT,"fixed working cohort changed"
    tx=defaultdict(list)
    for r in c.execute("SELECT row,chain,hash,status FROM tx"):tx[r["row"]].append(dict(r))
    verified=defaultdict(set)
    for r in c.execute("SELECT row,chain,hash FROM task WHERE stage='decode_receipt' AND state='verified'"):
        verified[r["row"]].add((r["chain"],r["hash"]))
    outside=defaultdict(set)
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_time_scope'").fetchone():
        for r in c.execute("SELECT row,chain,hash FROM research_time_scope WHERE status='definitely_after_72h'"):
            outside[r["row"]].add((r["chain"],r["hash"]))
    archived=defaultdict(set)
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='archived_identifier_evidence'").fetchone():
        for r in c.execute("SELECT row,chain,hash FROM archived_identifier_evidence WHERE status='archive_identifier_verified'"):
            archived[r["row"]].add((r["chain"],r["hash"]))
    linked=defaultdict(set)
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_linked_identifier_evidence'").fetchone():
        for r in c.execute("SELECT row,chain,hash FROM source_linked_identifier_evidence WHERE status='verified_source_linked_identifier'"):
            linked[r["row"]].add((r["chain"],r["hash"]))
    matched={r[0] for r in c.execute("SELECT DISTINCT row FROM metric_regression WHERE status='matched'")}
    window_rows=set(matched);metric_rows=set(matched)
    for table in ("token_window","share_window","utxo_metric"):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():continue
        for r in c.execute("SELECT row,payload FROM "+table+" WHERE status=?",("verified" if table=="utxo_metric" else "reconciled",)):
            p=json.loads(r["payload"])
            if table!="utxo_metric":window_rows.add(r["row"])
            if p.get("metric_eligible") and not any(e.get("kind")=="unwrap_weth" for e in p.get("frontier",[])):metric_rows.add(r["row"])
    out={}
    def put(stage,k,status,reason,evidence,**extra):
        out[(stage,k)]={"stage":stage,"unit":k,"status":status,"reason":reason,"evidence":evidence,**extra}
    for k,r in inc.items():
        p=json.loads(r["payload"]);scope=p.get("annual_inclusion");known=tx[k]
        unresolved=[v for v in known if v["status"] not in ROLE_OK]
        unresolved_relevant=[v for v in unresolved if (v["chain"],v["hash"]) not in outside[k]]
        obs=[v for v in known if (v["chain"],v["hash"]) in verified[k]]
        identified=bool(obs) and not r["identifier_missing"]
        resolved=scope in ("include_final","exclude_final")
        put("scope",k,"closed_supported" if resolved else "open",str(scope),["incident:"+k],name=r["name"],year=r["year"])
        for stage in STAGES[1:6]:
            if scope=="exclude_final":
                put(stage,k,"not_applicable","explicitly excluded by scope decision",["incident:"+k],name=r["name"],year=r["year"])
                continue
            if stage=="identifiers":
                ok=identified or bool(archived[k]) or bool(linked[k]);reason="verified linked registry record" if identified else "source-linked identifier execution corroborated by two providers" if linked[k] else "independently source-linked successful archived identifier; no new canonical receipt" if archived[k] else "identifier verification or documented limitation needed"
            elif stage=="roles":
                ok=identified and bool(known) and not unresolved_relevant and len(obs)==len(known)
                reason="all known verified ledger roles relevant to 72h classified; proven later records archived" if ok else "unclassified relevant or time-unknown records or identifier gap; bounded review required"
            else:
                ok=False
                reason={"windows":"measured branch exists; review remaining branches and scope" if k in window_rows else "no reconciled scoped window in current metric registry","metrics":"measured branch exists; review metric eligibility and missing incident coverage" if k in metric_rows else "no eligible scoped metric in current registry","routes":"final route coverage classification and unknown remainder required"}[stage]
            put(stage,k,"closed_supported" if ok else "open",reason,["incident:"+k]+(["research-time-scope.json"] if stage=="roles" and outside[k] else [])+(["archived-identifier-evidence.json"] if stage=="identifiers" and archived[k] else [])+(["final-identifier-provider-results.json"] if stage=="identifiers" and linked[k] else []),name=r["name"],year=r["year"],known_transactions=len(known),unresolved_transactions=len(unresolved),unresolved_relevant_transactions=len(unresolved_relevant),archive_verified_identifiers=len(archived[k]),source_linked_verified_identifiers=len(linked[k]),verified_transactions=len(obs),window_observed=k in window_rows,metric_observed=k in metric_rows)
    put("qc","study","open","catalog reconciliation, deduplication, revisions, denominators, censoring and bias checks required",[])
    for y in range(2020,2027):put("annual",str(y),"open","reproducible yearly tables, diagram and interpretation required",[])
    return out

def validate(d):
    assert d["stage"] in STAGES and d["status"] in CLOSED
    assert isinstance(d.get("reason"),str) and d["reason"].strip()
    assert isinstance(d.get("evidence"),list) and d["evidence"] and all(isinstance(x,str) and x.strip() for x in d["evidence"])
    assert isinstance(d.get("impact"),str) and d["impact"].strip()
    attempts=d.get("attempts",[])
    assert isinstance(attempts,list) and len(attempts)<=3
    for a in attempts:
        assert all(isinstance(a.get(k),str) and a[k].strip() for k in ("method","source","result"))
    assert len({a["method"] for a in attempts})==len(attempts)
    if d["status"]=="closed_limited":
        assert len(attempts)==3 or (isinstance(d.get("structural_blocker"),str) and d["structural_blocker"].strip() and len(attempts)>=1)
    # Explicit exclusion is the only automatic N/A. Never manually use
    # N/A to conceal unknown observations.
    assert d["status"]!="not_applicable","N/A derives only from final exclusion"
    if d["stage"] in ("scope","identifiers","roles"):
        assert d["status"]=="closed_limited","supported states must derive from source ledger"
    return d

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--decisions",type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    u=units(c)
    c.execute("CREATE TABLE IF NOT EXISTS closeout_review(stage TEXT,unit TEXT,payload TEXT NOT NULL,PRIMARY KEY(stage,unit))")
    c.execute("CREATE TABLE IF NOT EXISTS closeout_attempt(stage TEXT,unit TEXT,method TEXT,payload TEXT NOT NULL,PRIMARY KEY(stage,unit,method))")
    def record_attempt(stage,unit,a):
        k=(stage,str(unit));assert k in u
        assert all(isinstance(a.get(x),str) and a[x].strip() for x in ("method","source","result"))
        ident=(*k,a["method"]);v={x:a[x] for x in ("method","source","result")}
        prior=c.execute("SELECT payload FROM closeout_attempt WHERE stage=? AND unit=? AND method=?",ident).fetchone()
        assert not prior or json.loads(prior[0])==v,"attempt record is immutable"
        c.execute("INSERT OR IGNORE INTO closeout_attempt VALUES(?,?,?,?)",(*ident,encode(v)))
        assert c.execute("SELECT count(*) FROM closeout_attempt WHERE stage=? AND unit=?",k).fetchone()[0]<=3,"attempt budget exhausted"
    if a.decisions:
        data=json.loads(a.decisions.read_text())
        for d in data.get("attempt_log",[]):record_attempt(d["stage"],d["unit"],d)
        seen=set()
        for d in data.get("decisions",[]):
            validate(d);k=(d["stage"],str(d["unit"]))
            assert k in u and k not in seen
            seen.add(k)
            for attempt in d.get("attempts",[]):record_attempt(*k,attempt)
            assert u[k]["status"]=="open","do not overwrite supported or excluded unit"
            prior=c.execute("SELECT payload FROM closeout_review WHERE stage=? AND unit=?",k).fetchone()
            assert not prior or json.loads(prior[0])==d,"reopening or replacing requires explicit revision"
            c.execute("INSERT OR IGNORE INTO closeout_review VALUES(?,?,?)",(*k,encode(d)))
    for r in c.execute("SELECT * FROM closeout_review"):
        d=validate(json.loads(r["payload"]));k=(r["stage"],r["unit"]);assert k in u
        if u[k]["status"]=="open":u[k].update(d)
        else:u[k]["prior_closeout_review"]=d
    for k,v in u.items():
        logged=[json.loads(r[0]) for r in c.execute("SELECT payload FROM closeout_attempt WHERE stage=? AND unit=? ORDER BY method",k)]
        v["attempts_logged"]=len(logged);v["attempts_remaining"]=3-len(logged);v["attempt_log"]=logged
        if v["status"]=="open" and len(logged)==3:v["reason"]+="; attempt budget exhausted: terminal review required, no additional retrieval"
    # A final analytics or QA declaration must not bypass prior stages.
    for stage in ("qc","annual"):
        preceding=STAGES[:STAGES.index(stage)]
        if any(v["status"] not in CLOSED for v in u.values() if v["stage"] in preceding):
            for v in u.values():
                if v["stage"]==stage and v["status"] in CLOSED:
                    v["status"]="open";v["reason"]="prior stages not terminal; review held"
    stages=[]
    for stage in STAGES:
        ss=[v for v in u.values() if v["stage"]==stage]
        counts=Counter(v["status"] for v in ss);n=len(ss);k=sum(counts[s] for s in CLOSED)
        assert n==(COHORT if stage in STAGES[:6] else 1 if stage=="qc" else 7)
        stages.append({"stage":stage,"closed":k,"total":n,"percent":round(k/n*100,2),"statuses":dict(counts)})
    result={"method":"fixed_eight_task_closeout_v2","completion_percent":round(sum(s["closed"]/s["total"] for s in stages)*100/8,2),"stages":stages,"working_cohort":COHORT,"qualification":"Separate from evidence coverage v1. Closure with documented limitations never imputes missing data."}
    rows=list(u.values());queue=[v for v in rows if v["status"] not in CLOSED]
    dump(a.out/"closeout-progress.json",result);dump(a.out/"closeout-ledger.json",rows);dump(a.out/"closeout-queue.json",queue)
    with (a.out/"closeout-queue.csv").open("w",newline="",encoding="utf-8") as f:
        keys=["stage","unit","name","year","status","reason","known_transactions","unresolved_transactions","unresolved_relevant_transactions","verified_transactions","window_observed","metric_observed","attempts_logged","attempts_remaining"]
        w=csv.DictWriter(f,fieldnames=keys,extrasaction="ignore");w.writeheader();w.writerows(queue)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    print("CLOSEOUT "+encode(result));c.close()
if __name__=="__main__":main()
