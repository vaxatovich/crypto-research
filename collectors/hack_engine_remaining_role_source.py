"""Single batch audit of the remaining open economic-role cases.

Reuse prior exact-reference results, inspect incident-level source references,
and retrieve each new public report at most once. No address expansion, new
transaction search, or automatic economic attribution. A retrieved report is
not an independent verified role merely because it contains an identifier.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,dump
from collectors.hack_engine_closeout import ROLE_OK
from collectors.hack_engine_source_role_reconciliation import urls,hostkind,fetch,locate,category,table

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    start=time.perf_counter();out=a.out;c=connect(a.db,True)
    close={(v["stage"],str(v["unit"])):v for v in json.loads((out/"closeout-ledger.json").read_text())}
    inc={str(r["row"]):r for r in table(c,"incident")}
    openrows={k for k in inc if close["roles",k]["status"]=="open"}
    prior={(v["row"],v["chain"],v["hash"]):v for v in json.loads((out/"source-role-reconciliation.json").read_text())}
    oldlog={r["url"]:r for r in json.loads((out/"source-role-retrieval-log.json").read_text())}
    verified={(r["row"],r["chain"],r["hash"]) for r in table(c,"task") if r["stage"]=="decode_receipt" and r["state"]=="verified"}
    times={(r["row"],r["chain"],r["hash"]):r["status"] for r in table(c,"research_time_scope")}
    jobs=defaultdict(list);items=[];bycase=defaultdict(list)
    for t in table(c,"tx"):
        key=(str(t["row"]),t["chain"],t["hash"]);k=key[0]
        if k not in openrows or t["status"] in ROLE_OK or times.get(key)=="definitely_after_72h":continue
        v=json.loads(t["payload"]);r=json.loads(inc[k]["payload"])
        # All original URLs remain in the record. Limit live retrieval to
        # documented public reports; do not query explorers or follow links.
        own=urls({"receipt":v.get("receipt"),"evidence":v.get("evidence"),"additional_review":v.get("additional_review"),"source":v.get("source")})
        case=urls({s:r.get(s) for s in ("broad_source","catalog_source","supplemental_source","source","sources")})
        old=prior.get(key,{});previous={x["url"]:x for x in old.get("source_results",[])}
        selected=sorted(set(u for u in own+case if hostkind(u)=="public_report"),key=lambda u:(u not in own,u))
        z={"row":k,"chain":key[1],"hash":key[2],"status":t["status"],"receipt_verified":key in verified,"time_scope":times.get(key,"unknown"),
           "prior_source_results":list(previous.values()),"recorded_report_urls":own,"incident_report_urls":case,
           "public_report_urls":selected,"new_source_results":[],"not_fetched":[]}
        # Up to six existing links per record; record overflow, never silently
        # mark unexamined references as failed.
        for u in selected[:6]:
            if u in previous:continue
            # A previous failed retrieval is not repeated. A prior successful
            # retrieval for another record has no preserved full body: reuse
            # only its metadata, never infer an exact match for this record.
            if u in oldlog:
                z["not_fetched"].append({"url":u,"reason":"prior_url_checked_but_no_retained_record_specific_context","prior_status":oldlog[u]["status"]})
                continue
            jobs[u].append(z)
        z["not_fetched"] += [{"url":u,"reason":"bounded_reference_limit"} for u in selected[6:]]
        items.append(z);bycase[k].append(z)
    assert len(openrows)==70,sorted(openrows)
    assert len(items)==163,len(items)
    assert set(bycase)==openrows
    ordered=sorted(jobs)
    # A global cap keeps this bounded. Prioritize links useful to more records.
    selected=sorted(ordered,key=lambda u:(-len(jobs[u]),u))[:100]
    for u in set(ordered)-set(selected):
        for z in jobs[u]:z["not_fetched"].append({"url":u,"reason":"global_bounded_reference_limit"})
    with ThreadPoolExecutor(max_workers=10) as ex:
        retrieved=list(ex.map(fetch,selected))
    for q in retrieved:
        for z in jobs[q["url"]]:
            v={k:x for k,x in q.items() if k!="text"}
            if q["status"]=="retrieved":
                snippets=locate(q["text"],z["hash"],z["chain"])
                v.update(exact_identifier_match=bool(snippets),context=snippets,context_tags=sorted({tag for s in snippets for tag in category(s)}))
            z["new_source_results"].append(v)
    summary=Counter();case_result=[]
    for k in sorted(openrows,key=lambda x:(inc[x]["year"],int(x))):
        counts=Counter()
        for z in bycase[k]:
            rs=z["prior_source_results"]+z["new_source_results"]
            exact=[q for q in rs if q.get("exact_identifier_match")]
            available=[q for q in rs if q["status"]=="retrieved"]
            # No context tags are used as proof of economic role.
            if exact:
                source_status="exact_public_reference"
            elif available:
                source_status="report_retrieved_no_exact_reference"
            elif z["not_fetched"]:
                source_status="reference_not_fully_examined"
            elif rs:
                source_status="recorded_public_sources_unavailable"
            elif z["public_report_urls"]:
                source_status="public_reference_unexamined"
            else:
                source_status="no_eligible_recorded_public_report"
            z["source_status"]=source_status
            z["qualification"]="Economic role remains unconfirmed. A public reference is not an attribution."
            counts[source_status]+=1;summary[source_status]+=1
        records=len(bycase[k])
        case_result.append({"row":k,"year":inc[k]["year"],"name":inc[k]["name"],"records":records,"receipt_verified":sum(z["receipt_verified"] for z in bycase[k]),"source_outcomes":dict(counts),"next_review":"exact_context_review" if counts["exact_public_reference"] else "source_or_provenance_limitation_review"})
    assert sum(summary.values())==len(items)
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
    dump(out/"remaining-role-source-audit.json",items)
    dump(out/"remaining-role-case-source-audit.json",case_result)
    dump(out/"remaining-role-source-retrieval.json",[{k:x for k,x in q.items() if k!="text"} for q in retrieved])
    stats={"open_role_cases":len(openrows),"records_reviewed":len(items),"previous_record_specific_checks_reused":sum(bool(z["prior_source_results"]) for z in items),"new_report_urls_requested":len(selected),"new_report_retrievals":dict(Counter(q["status"] for q in retrieved)),"source_outcomes":dict(summary),"cases_with_exact_references":sum(v["source_outcomes"].get("exact_public_reference",0)>0 for v in case_result),"cases_without_exact_references":sum(v["source_outcomes"].get("exact_public_reference",0)==0 for v in case_result),"new_role_assignments":0,"new_terminal_decisions":0,"seconds":round(time.perf_counter()-start,3)}
    dump(out/"remaining-role-source-summary.json",stats);print("REMAINING_ROLE_SOURCE "+encode(stats))
    print("REMAINING_CASE_COVERAGE "+encode(case_result))
if __name__=="__main__":main()
