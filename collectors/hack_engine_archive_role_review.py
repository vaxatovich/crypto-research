"""Review the three previously recovered archived exploit identifiers and
diagnose the remaining role backlog, without following any downstream route.

Exact source-linked execution and archived net changes are distinct from
complete theft amount or post-theft tool use. No inferred destination ownership.
"""
import argparse,json,re
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
from datetime import datetime,timezone
from collectors.hack_engine import connect,encode,digest,dump,TRANSFER
from collectors.hack_priority_queue import classify_queue,EVM
from collectors.hack_seed_inventory import R

BSC="synthesis-dec07/large-hacks-2021-evidence-bsc.json"
SUI="synthesis-dec07/2024-2025-case-receipts.json"
SOURCES={
"86":{"source":"https://medium.com/%40sharkteam/sharkteam-top-10-smart-contract-security-threats-of-contract-upgrade-vulnerability-b2f74ba4d3cd","corroboration":"https://www.theblock.co/news/defi/2021-04-28-binance-smart-chain-defi-uranium-finance-exploited-lost-50-million-103076","match":"exact transaction identifier linked to April 28 incident"},
"730":{"source":"https://crypto.training/hacks/2021-05-spartan/","corroboration":"https://peckshield.medium.com/the-spartan-incident-root-cause-analysis-a0324cb4b42a","match":"exact identifier; independent PeckShield report corroborates incident timestamp"},
"1382":{"source":"https://slowmist.medium.com/slowmist-analysis-of-the-230-million-cetus-hack-ee569af040f2","corroboration":"https://www.elliptic.co/insights/cetus-protocol-hacked-for-more-than-200-million/","match":"exact digest and account attribution; independent incident chronology corroborates date"}
}
ENDPOINTS={"bsc":["https://bsc-rpc.publicnode.com","https://bsc-dataseed.bnbchain.org"],"sui":["https://fullnode.mainnet.sui.io:443","https://sui-rpc.publicnode.com"]}
def rpc(url,method,params):
    req=Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers={"Content-Type":"application/json","User-Agent":"historical-research/1.0"})
    with urlopen(req,timeout=8) as r:res=json.load(r)
    if res.get("error") or res.get("result") is None:raise ValueError(str(res.get("error") or "missing result")[:120])
    return res["result"]
def table(c,name):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+name))
def net_erc20(es,who):
    sums=Counter()
    for e in es:
        sums[e["token"].lower()]+=int(e["raw"])*((e["to"].lower()==who)-(e["from"].lower()==who))
    return {k:str(v) for k,v in sorted(sums.items()) if v}
def positive_owner_changes(es,owner):
    sums=Counter()
    for e in es:
        if e["owner"]["address"]==owner:sums[e["coinType"]["repr"]]+=int(e["amount"])
    return {k:str(v) for k,v in sorted(sums.items()) if v}
def get_archive(c):
    b=json.loads((R/BSC).read_text());assert b["chain_id"]==56
    f=json.loads((R/SUI).read_text());idx=f["sui_graphql_index"]["result"]["data"]["transactions"]["nodes"]
    results=[]
    for r in table(c,"archived_identifier_evidence"):
        row=r["row"]
        if row not in SOURCES:continue
        h=r["hash"];ch=r["chain"]
        if ch=="bsc":
            t=next(t for t in b["transactions"] if t["tx"].lower()==h)
            assert t["status"]==1 and len({e["index"] for e in t["transfers"]})==len(t["transfers"])
            owner=(t["recipient"] if row=="86" else t["sender"]).lower()
            changes=net_erc20(t["transfers"],owner);assert any(int(v)>0 for v in changes.values())
            timestamp=int(datetime.fromisoformat(t["timestamp"]).timestamp())
            x={"row":row,"chain":ch,"hash":h,"owner":owner,"timestamp":timestamp,"block_hash":t["block_hash"].lower(),"block":t["block"],"archived_net_changes":changes,"archive":BSC,"archive_sha256":digest((R/BSC).read_bytes()),"transfer_events":len(t["transfers"])}
        else:
            e=next(n["effects"] for n in idx if n["digest"]==h);assert e["status"]=="SUCCESS"
            ds=next(n["data"]["transaction"] for n in f["sui_first_transaction_details"] if n["data"]["transaction"]["digest"]==h)
            owner=f["sui"]["address"];changes=positive_owner_changes(ds["effects"]["balanceChanges"]["nodes"],owner);assert any(int(v)>0 for v in changes.values())
            timestamp=int(datetime.fromisoformat(e["timestamp"].replace("Z","+00:00")).timestamp())
            x={"row":row,"chain":ch,"hash":h,"owner":owner,"timestamp":timestamp,"checkpoint":e["checkpoint"]["sequenceNumber"],"archive":SUI,"archive_sha256":digest((R/SUI).read_bytes()),"archived_net_changes":changes}
        x.update(SOURCES[row]);results.append(x)
    assert len(results)==3
    return results
def check(x,url):
    h=x["hash"];ch=x["chain"];z={"row":x["row"],"provider":url}
    try:
        if ch=="bsc":
            assert int(rpc(url,"eth_chainId",[]),16)==56
            r=rpc(url,"eth_getTransactionReceipt",[h]);assert r["transactionHash"].lower()==h and int(r["status"],16)==1 and r["blockHash"].lower()==x["block_hash"] and int(r["blockNumber"],16)==x["block"]
            b=rpc(url,"eth_getBlockByHash",[r["blockHash"],False]);assert b["hash"].lower()==x["block_hash"] and int(b["timestamp"],16)==x["timestamp"]
            es=[]
            for l in r["logs"]:
                ts=l.get("topics",[])
                if len(ts)!=3 or ts[0].lower()!=TRANSFER or l.get("removed"):continue
                assert l["transactionHash"].lower()==h and l["blockHash"].lower()==x["block_hash"]
                if not re.fullmatch("0x[0-9a-fA-F]{64}",l["data"]):continue
                es.append({"token":l["address"],"from":"0x"+ts[1][-40:],"to":"0x"+ts[2][-40:],"raw":str(int(l["data"],16))})
            changes=net_erc20(es,x["owner"])
            assert changes==x["archived_net_changes"],"archived net changes differ"
            raw={"receipt":r,"block":b}
        else:
            r=rpc(url,"sui_getTransactionBlock",[h,{"showEffects":True,"showBalanceChanges":True}])
            assert r["digest"]==h and r["effects"]["status"]["status"]=="success" and int(r["checkpoint"])==x["checkpoint"] and int(r["timestampMs"])//1000==x["timestamp"]
            sums=Counter()
            for e in r["balanceChanges"]:
                own=e.get("owner",{})
                if isinstance(own,dict) and own.get("AddressOwner")==x["owner"]:sums[e["coinType"]]+=int(e["amount"])
            # Sui type strings may abbreviate leading zeros on core packages.
            def norm(k):
                a,sep,b=k.partition("::");return "0x"+a.removeprefix("0x").lower().rjust(64,"0")+sep+b
            changes={norm(k):str(v) for k,v in sums.items() if v}
            expected={norm(k):v for k,v in x["archived_net_changes"].items()}
            assert changes==expected,"archived owner balance changes differ"
            raw={"transaction":r}
        z.update(status="matched",raw_sha256=digest(encode(raw)),raw=raw)
    except Exception as e:z.update(status="unverified",reason=type(e).__name__+": "+str(e)[:180])
    return z
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    close={(v["stage"],str(v["unit"])):v for v in json.loads((a.out/"closeout-ledger.json").read_text())}
    ar=get_archive(c);jobs=[(x,url) for x in ar for url in ENDPOINTS[x["chain"]]]
    with ThreadPoolExecutor(max_workers=6) as pool:checks=list(pool.map(lambda q:check(*q),jobs))
    for z in checks:
        if "raw" in z:
            raw=z.pop("raw");dump(a.out/"archive-role-raw"/(z["raw_sha256"]+".json"),raw)
    c.execute("CREATE TABLE IF NOT EXISTS archived_role_evidence(row TEXT NOT NULL REFERENCES incident(row),chain TEXT NOT NULL,hash TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash))")
    reviewed=[];decisions=[]
    for x in ar:
        row=x["row"];cs=[z for z in checks if z["row"]==row];assert len(cs)==2
        count=sum(z["status"]=="matched" for z in cs)
        x.update(provider_checks=cs,status="source_linked_exploit_execution_net_changes_corrob" if count else "source_linked_archived_exploit_execution",role="initial_exploit_component",qualification="Initial incident transaction and net changes of selected participant. Not full economic loss, downstream movement, or use of a post-theft tool. No complete incident start or 72h coverage inferred.")
        c.execute("INSERT OR REPLACE INTO archived_role_evidence VALUES(?,?,?,?,?)",(row,x["chain"],x["hash"],x["status"],encode(x)))
        reviewed.append({k:v for k,v in x.items() if k!="owner"})
        unit=close["roles",row]
        if unit["status"]!="open" or unit["attempts_remaining"]<3:continue
        # The archive role is now characterized, but incomplete source
        # transaction enumeration and no canonical tx-ledger entry prevent a
        # supported closure. Preserve the distinction.
        attempts=[
            {"method":"exact_public_incident_source_review","source":x["source"],"result":x["match"]},
            {"method":"archived_net_change_reconciliation","source":x["archive"],"result":"Recomputed transaction-local selected participant net changes from retained archive, with positive gains and source-linked execution."},
            {"method":"independent_provider_archive_comparison","source":"archive-role-provider-checks.json","result":str(count)+" of 2 providers matched archived transaction and selected participant net changes; no additional roles inferred."}]
        decisions.append({"stage":"roles","unit":row,"status":"closed_limited","reason":"Known archived initial exploit component characterized; exhaustive economic roles of all relevant movements not established.","impact":"Keep archive evidence separate from current canonical ledger and post-theft tool observations; unknown remainder and loss denominator preserved.","evidence":[x["source"],x["archive"],"archive-role-provider-checks.json"],"attempts":attempts})
    time={(r["row"],r["chain"],r["hash"]):r["status"] for r in table(c,"research_time_scope")}
    reasons=defaultdict(Counter);rows=[];obs={(r["row"],r["chain"],r["hash"]):r["state"] for r in table(c,"task") if r["stage"]=="decode_receipt"}
    for t in table(c,"tx"):
        k=(t["row"],t["chain"],t["hash"])
        if t["status"] not in {"role_unresolved","source_role_only","conflicting_review"} or time.get(k)=="definitely_after_72h":continue
        v=json.loads(t["payload"]);reason,_=classify_queue(v);reasons[k[0]][reason]+=1
        rows.append({"row":k[0],"chain":k[1],"hash":k[2],"status":t["status"],"receipt_state":obs.get(k),"source_diagnostic":reason,"existing_evidence_roles":v.get("reviewed_roles",[]),"time_scope":time.get(k,"unknown"),"qualification":"Diagnostic of existing evidence only; not a new role or an additional retrieval attempt."})
    c.commit();assert baseline==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
    dump(a.out/"archive-role-evidence.json",reviewed);dump(a.out/"archive-role-provider-checks.json",checks);dump(a.out/"archive-role-decisions.json",{"decisions":decisions})
    dump(a.out/"remaining-role-diagnostic.json",rows)
    stats={"archive_cases_reviewed":len(reviewed),"provider_checks":dict(Counter(z["status"] for z in checks)),"archive_cases_with_provider_match":sum(any(z["status"]=="matched" for z in x["provider_checks"]) for x in reviewed),"limited_role_decisions":len(decisions),"remaining_transaction_records":len(rows),"remaining_incidents":len(reasons),"remaining_reason_counts":dict(Counter(z["source_diagnostic"] for z in rows)),"new_ledger_transactions":0,"new_post_theft_tool_observations":0}
    dump(a.out/"archive-role-summary.json",stats);print("ARCHIVE_ROLE "+encode(stats));print("ROLE_PRIORITY "+encode([{"row":k,"records":sum(v.values()),"reasons":dict(v)} for k,v in sorted(reasons.items(),key=lambda z:(-sum(z[1].values()),z[0]))][:12]))
if __name__=="__main__":main()
