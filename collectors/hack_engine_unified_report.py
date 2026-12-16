"""Single-pass research inventory, QA and draft annual coverage.
No network access, no route expansion, no automatic terminal decisions.
Derived coverage is distinct from case-wide conclusions and closeout.
"""
import argparse,csv,json,time
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,encode,dump,digest
from collectors.hack_engine_closeout import STAGES,CLOSED,ROLE_OK

def read_rows(c,table,where=""):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+table+(" WHERE "+where if where else "")))
def csvout(path,rows):
    assert rows
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();c=connect(a.db,True)
    incidents={str(r["row"]):r for r in read_rows(c,"incident")};assert len(incidents)==145
    close=json.loads((a.out/"closeout-ledger.json").read_text());units={(v["stage"],str(v["unit"])):v for v in close}
    assert len(units)==6*145+8 and all((s,k) in units for k in incidents for s in STAGES[:6])
    tx=defaultdict(list);observed=defaultdict(set);arch=defaultdict(int);linked=defaultdict(int);candidates=defaultdict(int);outside=defaultdict(set)
    for r in read_rows(c,"tx"):tx[r["row"]].append(r)
    for r in read_rows(c,"task","stage='decode_receipt' AND state='verified'"):observed[r["row"]].add((r["chain"],r["hash"]))
    candidate_identity=defaultdict(Counter)
    # Candidate rows may retain valuable source/role evidence even when the
    # transaction identifier is already in the verified execution ledger.
    # Do not delete, promote, or treat a matching identifier as a verified role.
    for r in read_rows(c,"candidate"):
        k=r["row"];candidates[k]+=1
        v=json.loads(r["payload"])
        h=v.get("hash",v.get("transaction_id"))
        if h and (v.get("chain"),h) in observed[k]:
            cat="identity_already_in_verified_ledger"
        elif h:
            cat="unmatched_transaction_identifier"
        else:
            cat="non_transaction_candidate"
        candidate_identity[k][cat]+=1
    assert sum(sum(v.values()) for v in candidate_identity.values())==sum(candidates.values())
    for r in read_rows(c,"archived_identifier_evidence","status='archive_identifier_verified'"):arch[r["row"]]+=1
    for r in read_rows(c,"source_linked_identifier_evidence","status='verified_source_linked_identifier'"):linked[r["row"]]+=1
    for r in read_rows(c,"research_time_scope","status='definitely_after_72h'"):outside[r["row"]].add((r["chain"],r["hash"]))
    evidence=defaultdict(Counter);metric_status=defaultdict(Counter);checks=Counter();failures=[]
    for table,status in [("metric_regression","matched"),("token_window","reconciled"),("share_window","reconciled"),("utxo_metric","verified"),("downstream_window","reconciled")]:
        for r in read_rows(c,table):
            k=str(r["row"]);assert k in incidents
            v=json.loads(r["payload"]);evidence[k][table+"_"+r["status"]]+=1
            if r["status"]!=status:continue
            if table=="downstream_window":continue
            eligible=table=="metric_regression" or (v.get("metric_eligible") and not any(e.get("kind")=="unwrap_weth" for e in v.get("frontier",[])))
            if not eligible:continue
            evidence[k]["eligible_metric_records"]+=1
            m=v if table=="utxo_metric" else v.get("metric",{});cross=m.get("crossings",{}) if isinstance(m,dict) else {}
            for label in ("first","t70","t80","t90","t100"):
                z=cross.get(label,{})
                if not z:metric_status[k][label+"_not_in_standard_schema"]+=1;continue
                st=z.get("status","unknown")
                lo=z.get("earliest_seconds");hi=z.get("latest_seconds")
                if (lo is not None and not 0<=lo<=259200) or (hi is not None and not 0<=hi<=259200) or (lo is not None and hi is not None and lo>hi):
                    failures.append({"row":k,"check":"invalid_branch_time_bound","table":table,"label":label});continue
                if st in ("block_timestamp_exact","same_block") and (lo is None or lo!=hi):
                    failures.append({"row":k,"check":"invalid_exact_time","table":table,"label":label});continue
                if st=="interval" and (lo is None or hi is None or lo>=hi):
                    failures.append({"row":k,"check":"invalid_interval_time","table":table,"label":label});continue
                if st=="right_censored" and (lo is not None or hi is not None):
                    failures.append({"row":k,"check":"censoring_encoded_as_exact_time","table":table,"label":label});continue
                metric_status[k][label+"_"+st]+=1
                checks["branch_time_bounds_checked"]+=1
    # Tool observations from paired settlement are only local branch evidence.
    # They do not establish incident-onset timing or absence of other tools.
    for r in read_rows(c,"swap_settlement","status='pool_input_output_matched'"):
        v=json.loads(r["payload"]);k=str(v["row"]);assert k in incidents
        evidence[k]["paired_swap_settlements"]+=1
    details=[];attempt_queue=[]
    for k,r in sorted(incidents.items(),key=lambda x:(x[1]["year"],int(x[0]))):
        scope=json.loads(r["payload"]).get("annual_inclusion")
        known=tx[k];unresolved=[t for t in known if t["status"] not in ROLE_OK and (t["chain"],t["hash"]) not in outside[k]]
        win=evidence[k]["metric_regression_matched"]+evidence[k]["token_window_reconciled"]+evidence[k]["share_window_reconciled"]
        row={"row":k,"year":r["year"],"name":r["name"],"scope":scope,
            "scope_closeout":units["scope",k]["status"],"identifier_closeout":units["identifiers",k]["status"],
            "canonical_verified_records":len(observed[k]),"archive_verified_identifiers":arch[k],"source_linked_verified_identifiers":linked[k],
            "candidate_records":candidates[k],
            "candidate_identity_already_verified":candidate_identity[k]["identity_already_in_verified_ledger"],
            "candidate_unmatched_transaction_identifiers":candidate_identity[k]["unmatched_transaction_identifier"],
            "candidate_non_transaction_records":candidate_identity[k]["non_transaction_candidate"],
            "candidate_identity_qualification":"Exact same incident/chain/identifier execution match only. Role and original asset attribution remain independently reviewed.",
            "ledger_records":len(known),"unresolved_relevant_roles":len(unresolved),
            "definitely_outside_window":len(outside[k]),"roles_closeout":units["roles",k]["status"],
            "window_observed":bool(win),"metric_observed":bool(evidence[k]["eligible_metric_records"]),
            "local_pool_settlement_observed":bool(evidence[k]["paired_swap_settlements"]),
            "window_closeout":units["windows",k]["status"],"metric_closeout":units["metrics",k]["status"],
            "route_closeout":units["routes",k]["status"],"incident_wide_timing":"not_established_by_branch_inventory",
            "tool_absence":"unknown","evidence_counts":dict(evidence[k]),"branch_metric_status_counts":dict(metric_status[k])}
        # Only report coverage, no unverified timing or tool claims.
        assert len(observed[k])<=len(known)
        # Explicit exclusions have no measurement obligation; historical
        # observations remain visible, but must not be compared to N/A units.
        for stage,field in (("windows","window_observed"),("metrics","metric_observed")):
            unit=units[stage,k]
            if unit["status"]=="not_applicable":
                assert scope=="exclude_final"
                continue
            if row[field]!=unit[field]:failures.append({"row":k,"check":field+"_coverage_mismatch"})
        details.append(row)
        for s in STAGES[1:6]:
            u=units[s,k]
            if u["status"] in CLOSED:continue
            attempt_queue.append({"stage":s,"row":k,"year":r["year"],"name":r["name"],"attempts_remaining":u["attempts_remaining"],"reason":u["reason"],"evidence_counts":dict(evidence[k]),"dependencies":{"identifier":units["identifiers",k]["status"],"role":units["roles",k]["status"]}})
    years=[]
    for year in range(2020,2027):
        rr=[r for r in details if r["year"]==year];primary=[r for r in rr if r["scope"]=="include_final"];n=len(primary)
        y={"year":year,"working_cases":len(rr),"primary_included":n,"scope_pending":sum(r["scope"]=="pending" for r in rr),"explicit_exclusion":sum(r["scope"]=="exclude_final" for r in rr),
        "identifier_supported":sum(r["identifier_closeout"]=="closed_supported" for r in primary),"identifier_limited":sum(r["identifier_closeout"]=="closed_limited" for r in primary),"identifier_open":sum(r["identifier_closeout"]=="open" for r in primary),
        "canonical_verified_records":sum(r["canonical_verified_records"] for r in primary),"archive_verified_identifiers":sum(r["archive_verified_identifiers"] for r in primary),"source_linked_verified_identifiers":sum(r["source_linked_verified_identifiers"] for r in primary),
        "role_supported":sum(r["roles_closeout"]=="closed_supported" for r in primary),"unresolved_relevant_roles":sum(r["unresolved_relevant_roles"] for r in primary),
        "cases_with_scoped_windows":sum(r["window_observed"] for r in primary),"cases_with_scoped_metrics":sum(r["metric_observed"] for r in primary),"cases_with_local_paired_swap":sum(r["local_pool_settlement_observed"] for r in primary),
        "incident_wide_timing_not_established_in_inventory":n,"comparative_trend_status":"not_approved"}
        assert n==y["identifier_supported"]+y["identifier_limited"]+y["identifier_open"]
        years.append(y)
    assert sum(y["working_cases"] for y in years)==145
    assert sum(y["canonical_verified_records"] for y in years)<=sum(len(v) for v in observed.values())
    integrity=c.execute("PRAGMA integrity_check").fetchone()[0];fk=list(c.execute("PRAGMA foreign_key_check"));assert integrity=="ok" and not fk
    collisions=c.execute("SELECT count(*) FROM (SELECT chain,hash FROM tx GROUP BY chain,hash HAVING count(DISTINCT row)>1)").fetchone()[0]
    pending=[{"row":r["row"],"name":r["name"],"year":r["year"],"reason":units["identifiers",r["row"]]["reason"],"remaining_attempts":units["identifiers",r["row"]]["attempts_remaining"],"archive_identifiers":r["archive_verified_identifiers"],"candidate_records":r["candidate_records"]} for r in details if r["identifier_closeout"]=="open"]
    dump(a.out/"unified-case-inventory.json",details);dump(a.out/"unified-work-queue.json",attempt_queue);dump(a.out/"final-identifier-queue.json",pending)
    csvout(a.out/"annual-coverage-draft.csv",years);dump(a.out/"annual-coverage-draft.json",years)
    quality={"integrity":integrity,"foreign_key_violations":len(fk),"cross_incident_transaction_collisions":collisions,"coverage_checks":dict(checks),"issues":failures,"catalog_completeness":"not_checked_by_this_pass","manual_source_claims":"not independently reverified by this pass","final_qa_approved":False}
    dump(a.out/"unified-qa-draft.json",quality)
    stats={"incidents":len(details),"years":len(years),"open_identifier_cases":len(pending),"cases_with_scoped_windows":sum(r["window_observed"] for r in details),"cases_with_scoped_metrics":sum(r["metric_observed"] for r in details),"cases_with_local_paired_swaps":sum(r["local_pool_settlement_observed"] for r in details),"primary_included":sum(y["primary_included"] for y in years),"qa_issues":len(failures),"cross_incident_collisions":collisions,"rpc_requests":0,"seconds":round(time.perf_counter()-start,3),"new_terminal_decisions":0,
        "candidate_identity_partition":dict(sum(candidate_identity.values(),Counter())),
        "candidate_cases_with_identity_match":sum(v["identity_already_in_verified_ledger"]>0 for v in candidate_identity.values()),
        "candidate_cases_with_unmatched_or_other_records":sum(v["unmatched_transaction_identifier"]+v["non_transaction_candidate"]>0 for v in candidate_identity.values())}
    dump(a.out/"unified-summary.json",stats);print("UNIFIED "+encode(stats));print("ANNUAL_COVERAGE "+encode(years));print("IDENTIFIER_QUEUE "+encode(pending));print("DRAFT_QA "+encode(quality));c.close()
if __name__=="__main__":main()
