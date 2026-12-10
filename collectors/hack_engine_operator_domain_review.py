"""Audit previously skipped known operator and government source domains.

Only existing public incident URLs from the audited records, exact domain
matches, and read-only retrieval. Do not use retrieved references to assign
economic roles or to discover new transactions.
"""
import argparse,json,time
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from collectors.hack_engine import connect,encode,dump
import collectors.hack_engine_source_role_reconciliation as src
HOSTS={
"harvest.finance","www.kucoin.com","kucoin.com","ascendex.com",
"gov.optimism.io","www.coinbase.com","coinbase.com","www.fbi.gov","fbi.gov",
"www.poloniex.com","poloniex.com","support.bitrue.com","euler.finance",
"blog.penpiexyz.io","wazirx.com","li.fi","garden.finance","coindcx.com",
"www.cork.tech","cork.tech","chainflip.io","www.bitget.com","bitget.com",
"www.drift.trade","drift.trade","www.binance.com","binance.com",
"insights.deribit.com","www.sbigroup.co.jp","www.reuters.com","reuters.com",
"decrypt.co","cryptobriefing.com","crypto.news","protos.com","www.insurancejournal.com",
"portal.ct.gov","support.bittime.com","news.gala.com"
}
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    out=a.out;data=json.loads((out/"remaining-role-source-audit.json").read_text())
    assert len(data)==163
    c=connect(a.db,True);inc={r["row"]:r["name"] for r in src.table(c,"incident")}
    old=src.PUBLIC_SUFFIXES
    # src.safe_public still rejects private IPs and unapproved redirect hosts.
    src.PUBLIC_SUFFIXES=old+tuple(sorted(HOSTS))
    jobs=defaultdict(list)
    for z in data:
        already={r["url"] for r in z["prior_source_results"]+z["new_source_results"]}
        for u in sorted(set(z["recorded_report_urls"]+z["incident_report_urls"])):
            try:h=(urlsplit(u).hostname or "").lower()
            except ValueError:continue
            if h in HOSTS and u not in already and src.hostkind(u)=="public_report":
                jobs[u].append(z)
    assert len(jobs)<=80
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=10) as ex:rr=list(ex.map(src.fetch,sorted(jobs)))
    matches=[];retrieval=[]
    for q in rr:
        meta={k:v for k,v in q.items() if k!="text"}
        retrieval.append(meta)
        for z in jobs[q["url"]]:
            v={**meta}
            if q["status"]=="retrieved":
                sn=src.locate(q["text"],z["hash"],z["chain"])
                v.update(exact_identifier_match=bool(sn),context=sn,context_tags=sorted({tag for s in sn for tag in src.category(s)}))
            z.setdefault("operator_domain_review",[]).append(v)
    before=Counter(z["source_status"] for z in data);after=Counter()
    for z in data:
        allr=z["prior_source_results"]+z["new_source_results"]+z.get("operator_domain_review",[])
        if any(q.get("exact_identifier_match") for q in allr):
            status="exact_public_reference"
        elif any(q["status"]=="retrieved" for q in allr):
            status="report_retrieved_no_exact_reference"
        elif allr:
            status="recorded_public_sources_unavailable"
        else:status=z["source_status"]
        z["source_status_after_operator_domain_review"]=status;after[status]+=1
        if status=="exact_public_reference" and z["source_status"]!="exact_public_reference":matches.append(z["row"])
    assert sum(after.values())==len(data)
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";c.close()
    dump(out/"remaining-role-operator-source-audit.json",data)
    dump(out/"remaining-role-operator-source-retrieval.json",retrieval)
    stats={"new_operator_or_public_report_urls":len(jobs),"affected_records":sum(bool(z.get("operator_domain_review")) for z in data),"affected_cases":len({z["row"] for z in data if z.get("operator_domain_review")}),"retrievals":dict(Counter(q["status"] for q in rr)),"before":dict(before),"after":dict(after),"additional_exact_references":len(matches),"additional_exact_reference_cases":len(set(matches)),"new_economic_roles":0,"seconds":round(time.perf_counter()-start,3)}
    dump(out/"remaining-role-operator-source-summary.json",stats)
    print("OPERATOR_DOMAIN_REVIEW "+encode(stats))
    print("OPERATOR_SOURCE_CASES "+encode([{"row":k,"name":inc[k],"records":sum(z["row"]==k and bool(z.get("operator_domain_review")) for z in data)} for k in sorted({z["row"] for z in data if z.get("operator_domain_review")})]))
if __name__=="__main__":main()
