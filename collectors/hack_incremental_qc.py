"""Incremental QC of historical incident evidence. Read-only public queries.
No live tracing, no ownership inference, no route or timing estimates.
"""
import json,re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urljoin
from collectors.hack_residual_verify import chain,close,fetch,txlink,verify,RPC,CHAINS
from collectors.hack_missing_discovery import get
from collectors.hack_seed_inventory import build
from onchain.rpc import CachedRPC

OUT=Path("output/hack-qc")
EXTRA_RPC={1:"https://gateway.tenderly.co/public/mainnet,https://ethereum-rpc.publicnode.com",56:"https://bsc-dataseed.bnbchain.org,https://bsc-rpc.publicnode.com",137:"https://polygon.drpc.org",42161:"https://arbitrum-one-rpc.publicnode.com",10:"https://optimism.gateway.tenderly.co",8453:"https://base.drpc.org",250:"https://fantom-rpc.publicnode.com",43114:"https://avalanche-c-chain-rpc.publicnode.com",81457:"https://blast-rpc.publicnode.com"}
GOOD={"confirmed_successful_receipt","confirmed_transaction"}
PAGES={"157":["https://thalalabs.medium.com/thala-nov-15-post-mortem-5aea82bb3916"],
       "1155":["https://woox.io/blog/july-24th-security-incident-post-mortem","https://www.theblock.co/news/regulation/2025-07-24-centralized-exchange-woo-x-investigates-contained-incident-resulting-in-estimated-14-million-loss-364188"],
       "26":["https://ff.io/blog/news/ff-is-back","https://www.theblock.co/news/ecosystems/2024-02-18-fixedfloat-appears-to-have-been-exploited-for-26-1-million-in-bitcoin-ether-277959"],
       "961":["https://phemex.com/announcements/phemex-hot-wallet-security-incident-update-and-timeline"],
       "697":["https://bigone.zendesk.com/hc/en-us/articles/48906456010393-Announcement-Regarding-BigONE-Security-Incident-on-16-July-2025"],
       "765":["https://www.bitopro.com/ns/en-US/announcements/1226"],
       "878":["https://swissborg.com/blog/swissborg-security-update-kiln-breach"],
       "707":["https://blockmetric.io/security/incidents/36"],"1056":["https://blockmetric.io/security/incidents/37"]}
THALA=[("0x81489df372eeaa92a17bdaea53dd0d21c15a0bcd42f2cdc371535289d9f31963","first over-withdrawal per project"),("0xd7f08882e3a84aa32982b44c2306a0b3fa91cb71c058dd59513cbe48336c89af","final exploit transaction per project")]
def ident(t):return (chain(t["chain"]),t["transaction_id"].lower() if t["transaction_id"].startswith("0x") else t["transaction_id"])
def retry(t,day):
    c,h=ident(t);t={**t,"chain":c,"transaction_id":h}
    if c in CHAINS and re.fullmatch(r"[0-9a-fA-F]{64}",h):h="0x"+h;t["transaction_id"]=h
    if c=="aptos" and re.fullmatch(r"0x[0-9a-f]{64}",h):
        errors=[]
        for base in ("https://api.mainnet.aptoslabs.com/v1","https://fullnode.mainnet.aptoslabs.com/v1"):
            try:
                b,_,_=get(base+"/transactions/by_hash/"+h,limit=3000000,timeout=8);r=json.loads(b)
                if r.get("hash","").lower()!=h or not r.get("success"):raise ValueError("identity or success mismatch")
                dt=datetime.fromtimestamp(int(r["timestamp"])/1000000,timezone.utc)
                return {**t,"verification":"confirmed_successful_receipt","timestamp_utc":dt.isoformat(),"date_status":"within_3_days" if close(dt.date().isoformat(),day) else "outside_3_days","version":r["version"],"economic_role":"source_reported_not_independently_reconciled"}
            except Exception as e:errors.append(str(e)[:160])
        return {**t,"verification":"rpc_unavailable_or_mismatch","errors":errors}
    if c in CHAINS and re.fullmatch(r"0x[0-9a-f]{64}",h):
        cid=CHAINS[c]
        endpoints=EXTRA_RPC.get(cid,"")+","+RPC.get(cid,"")
        try:
            rpc=CachedRPC(endpoints.strip(",").split(","),cid,OUT/"raw"/str(cid),timeout=6)
            r=rpc.receipt(h)
            if r.get("transactionHash","").lower()!=h:raise ValueError("receipt identity mismatch")
            b=rpc.block(int(r["blockNumber"],16))
            if b["hash"].lower()!=r["blockHash"].lower():raise ValueError("block identity mismatch")
            if int(r["status"],16)!=1:return {**t,"verification":"failed_on_chain"}
            dt=datetime.fromtimestamp(int(b["timestamp"],16),timezone.utc)
            return {**t,"verification":"confirmed_successful_receipt","timestamp_utc":dt.isoformat(),"date_status":"within_3_days" if close(dt.date().isoformat(),day) else "outside_3_days","economic_role":"unverified","block":int(r["blockNumber"],16)}
        except Exception as e:return {**t,"verification":"rpc_unavailable_or_mismatch","error":str(e)[:250]}
    return verify(t,day)
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    prior=json.loads(Path("input/residual/result.json").read_text())
    direct=json.loads(Path("input/direct/direct-source-result.json").read_text())
    rows={r["row"]:r for r in prior["incidents"]}
    for x in direct["incidents"]:
        r=rows[x["row"]];r["direct_lead"]=x;r["validation"].extend(x["validation"]);r["candidates"].extend(x.get("transactions",[]))
    def has_id(r):return bool(r["candidates"] or (r.get("manual_lead") or {}).get("addresses") or (r.get("direct_lead") or {}).get("addresses"))
    missing={k for k,r in rows.items() if not has_id(r)}
    assert len(missing)==47,len(missing)
    jobs=[];sources=[];new={}
    for k,r in rows.items():
        for t in r["validation"]:
            if t["verification"] not in GOOD:jobs.append((k,t,"retry"))
    # Official project explicitly identifies these historical transactions.
    if "157" in missing:
        new["157"]=[{"chain":"aptos","transaction_id":h,"source":PAGES["157"][0],"reported_role":role} for h,role in THALA]
    for k,urls in PAGES.items():
        if k not in missing or k=="157":continue
        for u in urls:
            p,log=fetch(u);sources.append({"row":k,**log})
            if not p:continue
            for href,label in p.links:
                t=txlink(urljoin(u,href))
                if t:new.setdefault(k,[]).append({**t,"source":u,"reported_role":"source link only"})
    for k,ts in new.items():
        unique={ident(t):t for t in ts};new[k]=list(unique.values())
        for t in new[k]:jobs.append((k,t,"new"))
    def work(j):
        k,t,kind=j
        try:r=retry(t,rows[k]["catalog_date"])
        except Exception as e:r={**t,"verification":"rpc_unavailable_or_mismatch","error":str(e)[:300]}
        return {"row":k,"kind":kind,"result":r}
    with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(work,jobs))
    recovered=[x for x in results if x["kind"]=="retry" and x["result"]["verification"] in GOOD]
    confirmed_new=[x for x in results if x["kind"]=="new" and x["result"]["verification"] in GOOD]
    existing_good={k for k,r in rows.items() if any(t["verification"] in GOOD for t in r["validation"])}
    added_good={x["row"] for x in recovered+confirmed_new}-existing_good
    # Explicit source-role labels, not automated theft claims.
    role_counts=Counter()
    for k,r in rows.items():
        for t in r["validation"]:
            role=t.get("reported_role","")
            if role:
                label="non_withdrawal_or_ambiguous" if re.search(r"preparation|test|issuance|not a full|attribution open",role,re.I) else "reported_role_requires_reconciliation"
                role_counts[label]+=1
    summary={"baseline_missing":len(missing),"retry_attempts":sum(x["kind"]=="retry" for x in results),"retry_recovered":len(recovered),"new_identifier_rows":len(new),"new_candidates":sum(map(len,new.values())),"new_confirmed_transactions":len(confirmed_new),"newly_confirmed_rows":len(added_good),"remaining_without_identifiers":len(missing-set(new)),"retry_status":dict(Counter(x["result"]["verification"] for x in results if x["kind"]=="retry")),"new_status":dict(Counter(x["result"]["verification"] for x in results if x["kind"]=="new")),"reported_role_screen":dict(role_counts),"sources_read":sum(x["status"]=="read" for x in sources)}
    report={"summary":summary,"results":results,"new_candidates":new,"source_fetches":sources,"remaining_rows":[{"row":k,"name":rows[k]["name"],"date":rows[k]["catalog_date"]} for k in sorted(missing-set(new))],"note":"Receipt verification is not theft attribution. No route metrics."}
    (OUT/"qc.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(summary,indent=2));print("REMAINING "+json.dumps(report["remaining_rows"],ensure_ascii=False))
if __name__=="__main__":main()
