"""Bound the research queue to the first 72h, without changing evidence roles."""
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,dump
HORIZON=72*3600
ANCHOR_ROLES={"initial_debit","initial_extraction_swap"}
MOVEMENT={"reviewed_movement","branch_movement_bound_verified"}
UNRESOLVED={"role_unresolved","source_role_only"}
MULTIWAVE={"200","435"}
def classify(ts,anchor):
    if type(ts) is not int or anchor is None:return "time_unresolved"
    if ts>anchor+HORIZON:return "definitely_after_72h"
    if ts<anchor:return "before_observed_anchor_unresolved"
    return "within_anchor_upper_bound_not_proven"
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    assert classify(259201,0)=="definitely_after_72h"
    assert classify(259200,0)=="within_anchor_upper_bound_not_proven"
    assert classify(-1,0)=="before_observed_anchor_unresolved"
    assert classify(100,None)=="time_unresolved"
    a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    old=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    inc={str(r["row"]):r for r in c.execute("SELECT * FROM incident")}
    rows=[];anchors=defaultdict(list)
    for t in c.execute("SELECT * FROM tx ORDER BY row,chain,hash"):
        row=str(t["row"]);v=json.loads(t["payload"])
        obs=c.execute("SELECT o.payload FROM observation o JOIN task q ON q.id=o.task_id WHERE q.row=? AND q.chain=? AND q.hash=? AND q.stage='decode_receipt' AND q.state='verified'",(row,t["chain"],t["hash"])).fetchone()
        o=json.loads(obs[0]) if obs else {};ts=o.get("timestamp")
        if type(ts) is not int or ts<=0:ts=None
        roles=set(v.get("reviewed_roles") or [])
        z={"row":row,"chain":t["chain"],"hash":t["hash"],"role_status":t["status"],"timestamp":ts,"reviewed_roles":sorted(roles)}
        rows.append(z)
        if ts is not None and row not in MULTIWAVE and json.loads(inc[row]["payload"]).get("annual_inclusion")=="include_final" and t["status"] in MOVEMENT and roles&ANCHOR_ROLES:
            anchors[row].append(z)
    earliest={row:min(xs,key=lambda x:x["timestamp"]) for row,xs in anchors.items()}
    c.execute("CREATE TABLE IF NOT EXISTS research_time_scope(row TEXT,chain TEXT,hash TEXT,status TEXT,payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash))")
    c.execute("DELETE FROM research_time_scope")
    remaining=[];excluded=[];summary=defaultdict(Counter)
    for z in rows:
        row=z["row"];anchor=earliest.get(row);ts=anchor["timestamp"] if anchor else None
        status=classify(z["timestamp"],ts)
        z.update(time_scope=status,anchor_upper_bound=ts,anchor_hash=anchor["hash"] if anchor else None,cutoff_upper_bound=ts+HORIZON if ts is not None else None)
        if status=="definitely_after_72h":
            z["reason"]="Timestamp exceeds earliest confirmed debit plus 72h; no inference about economic role or later destination."
        elif status=="within_anchor_upper_bound_not_proven":
            z["reason"]="Candidate interval only; exact incident onset and positive tool attribution still require evidence."
        else:z["reason"]="No proven inclusion or exclusion on time alone."
        c.execute("INSERT INTO research_time_scope VALUES(?,?,?,?,?)",(row,z["chain"],z["hash"],status,encode(z)))
        summary[row][status]+=1
        if z["role_status"] in UNRESOLVED:
            (excluded if status=="definitely_after_72h" else remaining).append(z)
    assert len(rows)==len(old)
    assert old==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    stats={"incident_count":len(inc),"tx_screened":len(rows),"anchor_upper_bound_incidents":len(earliest),"time_statuses":dict(Counter(z["time_scope"] for z in rows)),"unresolved_total":len(remaining)+len(excluded),"unresolved_outside_window":len(excluded),"unresolved_relevant_or_time_unknown":len(remaining),"affected_incidents_remaining":len({z["row"] for z in remaining}),"original_economic_roles_unchanged":True,"rpc_requests":0}
    dump(a.out/"research-time-scope.json",rows);dump(a.out/"72h-role-queue.json",remaining);dump(a.out/"72h-role-excluded.json",excluded);dump(a.out/"72h-case-coverage.json",[{"row":r,"name":v["name"],"year":v["year"],"counts":dict(summary[r])} for r,v in inc.items()]);dump(a.out/"72h-scope-summary.json",stats)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    print("TIME_SCOPE "+encode(stats));c.close()
if __name__=="__main__":main()
