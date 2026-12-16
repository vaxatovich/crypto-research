"""Final bounded identifier check: only already published exact IDs.
Two provider agreement on execution identity/date; no economic role or route search.
"""
import argparse,json
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from collectors.hack_engine import connect,encode,digest,dump
from collectors.hack_seed_inventory import R
CASES=[
("592","fantom","0x19315e5b150d0a83e797203bb9c957ec1fa8a6f404f4f761d970cb29a74a5dd6",["2021-12-18","2021-12-19"],"https://rekt.news/grim-finance-rekt",["https://fantom-rpc.publicnode.com","https://rpc.ftm.tools"]),
("835","ethereum","0xb314ddb55a14f1515a3a2ea46a5cac035197a321d9e09d730bf6443c932857d1",["2022-10-01","2022-10-02"],"https://www.certik.com/blog/transit-swap-incident-report",["https://ethereum-rpc.publicnode.com","https://gateway.tenderly.co/public/mainnet"]),
("959","bsc","0xec317deb2f3efdc1dbf7ed5d3902cdf2c33ae512151646383a8cf8cbcd3d4577",["2022-04-12"],"https://medium.com/elephant-money/reserve-exploit-52fd36ccc7e8",["https://bsc-rpc.publicnode.com","https://bsc-dataseed.binance.org"]),
("157","aptos","0x81489df372eeaa92a17bdaea53dd0d21c15a0bcd42f2cdc371535289d9f31963",["2024-11-15"],"https://thalalabs.medium.com/thala-nov-15-post-mortem-5aea82bb3916",["https://fullnode.mainnet.aptoslabs.com/v1","https://aptos-mainnet.public.blastapi.io/v1"]),
("878","solana","5DCPDEVrnVdM4jHgxYGtuuzvSubg15sSpkBCxexfuApRAfXEmNfokiTyj6bxE52QNGVbPnwm9L3YzcEoMHHEpLV",["2025-09-08","2025-09-09"],"https://swissborg.com/blog/swissborg-security-update-kiln-breach",["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"])]
def query(url,method=None,params=None):
    req=Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode() if method else None,headers={"Content-Type":"application/json","User-Agent":"historical-research/1.0"})
    with urlopen(req,timeout=8) as r:v=json.load(r)
    if method:
        if v.get("error") or v.get("result") is None:raise ValueError("RPC error or missing result: "+str(v.get("error"))[:140])
        return v["result"]
    return v
def provider(case,url):
    row,ch,h,days,src,_=case;z={"row":row,"chain":ch,"provider":url}
    try:
        if ch=="aptos":
            r=query(url+"/transactions/by_hash/"+h)
            assert r["hash"].lower()==h and r["success"] is True
            ts=int(r["timestamp"])//1000000;identity={"hash":h,"timestamp":ts,"version":str(r["version"])}
        elif ch=="solana":
            r=query(url,"getTransaction",[h,{"encoding":"jsonParsed","maxSupportedTransactionVersion":0,"commitment":"finalized"}])
            assert h in r["transaction"]["signatures"] and r["meta"]["err"] is None
            ts=int(r["blockTime"]);identity={"hash":h,"timestamp":ts,"slot":int(r["slot"])}
        else:
            r=query(url,"eth_getTransactionReceipt",[h])
            assert r["transactionHash"].lower()==h and int(r["status"],16)==1
            b=query(url,"eth_getBlockByHash",[r["blockHash"],False])
            assert b["hash"].lower()==r["blockHash"].lower() and int(b["number"],16)==int(r["blockNumber"],16)
            ts=int(b["timestamp"],16);identity={"hash":h,"timestamp":ts,"block":int(b["number"],16),"block_hash":b["hash"].lower()}
        assert datetime.fromtimestamp(ts,timezone.utc).date().isoformat() in days,"unexpected date"
        z.update(status="verified",identity=identity)
    except Exception as exc:z.update(status="not_verified",reason=type(exc).__name__+": "+str(exc)[:200])
    return z
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=connect(a.db);old=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    packets={v["unit"]:v for v in json.loads((R/"batch-input/closeout-identifiers-batch2.json").read_text())["packets"]}
    jobs=[(case,url) for case in CASES for url in case[-1]]
    with ThreadPoolExecutor(max_workers=10) as ex:obs=list(ex.map(lambda q:provider(*q),jobs))
    c.execute("CREATE TABLE IF NOT EXISTS source_linked_identifier_evidence(row TEXT NOT NULL REFERENCES incident(row),chain TEXT NOT NULL,hash TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash))")
    decisions=[];attempt_log=[];results=[]
    for row,ch,h,days,src,urls in CASES:
        vv=[v for v in obs if v["row"]==row];assert len(vv)==2
        ok=len([v for v in vv if v["status"]=="verified"])==2 and vv[0]["identity"]==vv[1]["identity"]
        collision=bool(c.execute("SELECT 1 FROM tx WHERE chain=? AND hash=? AND row!=?",(ch,h,row)).fetchone())
        ok=ok and not collision
        z={"row":row,"chain":ch,"hash":h,"source":src,"provider_results":vv,"status":"verified_source_linked_identifier" if ok else "unconfirmed_identifier","qualification":"Successful execution and date of source-linked transaction only; not an attribution of stolen assets, use of tools, or complete window."}
        results.append(z)
        attempt={"method":"final_exact_identifier_provider_check","source":src+"; "+", ".join(urls),"result":"Both providers agree on execution and identity." if ok else "No matching pair of independently verified executions; exact published candidate retained. See final-identifier-provider-results.json."}
        if ok:
            c.execute("INSERT OR IGNORE INTO source_linked_identifier_evidence VALUES(?,?,?,?,?)",(row,ch,h,z["status"],encode(z)))
            attempt_log.append({"stage":"identifiers","unit":row,**attempt})
        else:
            aa=packets[row]["attempts"]+[attempt]
            decisions.append({"stage":"identifiers","unit":row,"status":"closed_limited","reason":attempt["result"],"impact":"No independently verified identifier credited. Candidate and results remain available; no inference of absent movement.","evidence":[q["source"] for q in aa]+["final-identifier-provider-results.json"],"attempts":aa})
    assert old==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
    dump(a.out/"final-identifier-provider-results.json",results)
    dump(a.out/"final-identifier-provider-decisions.json",{"attempt_log":attempt_log,"decisions":decisions})
    print("FINAL_IDENTIFIERS "+encode({"cases":len(results),"verified":sum(z["status"]=="verified_source_linked_identifier" for z in results),"limited":len(decisions),"provider_checks":dict(Counter(v["status"] for v in obs)),"new_economic_roles":0,"rows":[{"row":z["row"],"status":z["status"],"providers":[v["status"] for v in z["provider_results"]]} for z in results]}))
if __name__=="__main__":main()
