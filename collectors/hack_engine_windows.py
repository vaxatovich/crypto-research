"""Parallel historical ERC20 window acquisition from reviewed debit components.

Each lot is a selected transaction event, not an incident total. The source
ledger is immutable. Historical balances and complete scoped log pages are
required; failed/limited windows are retained explicitly.
"""
import argparse,json,time,csv
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,identity,TRANSFER
from collectors.hack_engine_metrics import first_exit_bounds,timed
from onchain.rpc import CachedRPC

CONFIG={
 "bsc":(56,3,2000,["https://bsc-rpc.publicnode.com","https://bsc.drpc.org","https://gateway.tenderly.co/public/bnb"],["https://gateway.tenderly.co/public/bnb","https://bsc-rpc.publicnode.com","https://bsc.drpc.org"]),
 "ethereum":(1,12,4000,["https://gateway.tenderly.co/public/mainnet","https://ethereum-rpc.publicnode.com","https://eth.drpc.org"],["https://gateway.tenderly.co/public/mainnet","https://eth.drpc.org","https://ethereum-rpc.publicnode.com"]),
 "base":(8453,2,2000,["https://gateway.tenderly.co/public/base","https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"],["https://gateway.tenderly.co/public/base","https://base-rpc.publicnode.com","https://base.drpc.org"])}
# Explicit selected component cases; the event still must match the
# reviewed ledger, canonical receipt and simple transfer constraints.
PILOT={"1018","1289","100","1059","1240","414","416","540","590","370","516","580","1243","337","188","902","1365","1201","588","94","992","1038","1305","426"}
ZERO="0x"+"0"*40
def plan(c):
    grouped=defaultdict(list)
    for t in c.execute("SELECT * FROM tx ORDER BY row,chain,hash"):
        row,ch,h=t["row"],t["chain"],t["hash"]
        if row not in PILOT or ch not in CONFIG or t["status"]!="reviewed_movement":continue
        p=json.loads(t["payload"])
        if "initial_debit" not in p.get("reviewed_roles",[]):continue
        evidence=(p.get("evidence") or [])+(p.get("additional_review") or [])
        if not any(v.get("role") in {"initial_debit","official_initial_exploit"} for v in evidence):continue
        events=list(c.execute("SELECT * FROM graph_event WHERE row=? AND chain=? AND hash=? ORDER BY log_index",(row,ch,h)))
        # Explicit source-reviewed components in complex receipts.
        if row=="1018":
            if h!="0x5a8b2152ec7d5538030b53347ac82e263c58fe7455695543055a2356f3ad4998":continue
            assert len(events)==1 and (events[0]["log_index"],events[0]["asset"],events[0]["src"],events[0]["dst"],events[0]["raw"])==(474,"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","0x250e76987d838a75310c34bf422ea9f1ac4cc906","0xc8a65fadf0e0ddaf421f28feab69bf6e2e589963","96389444229984")
        elif row=="1289":
            if h!="0xf0ba46c8a20e1e75ad382e42c509bf71393e1b3b90326165c747a5d3cc5d967c":continue
            assert [(e["log_index"],e["raw"]) for e in events]==[(212,"8056507109393378705335851"),(213,"7230261657857865128342654"),(214,"7028946529054985512114762")]
            assert {e["asset"] for e in events}=={"0x55d398326f99059ff775485246999027b3197955","0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d","0xe9e7cea3dedca5984780bafc599bd69add087d56"}
            assert all(e["src"]=="0xb89e9365cb5bacfcf4a4b0386dfad45c3b4d3258" and e["dst"]=="0x8bea99d414c9c50beb456c3c971e8936b151cb39" for e in events)
        elif row=="337":
            assert h=="0xd155207261712c35fa3d472ed1e51bfcd816e616dd4f517fa5959836f5b48569"
            assert len(events)==5 and {e["log_index"] for e in events}=={627,629,631,641,643}
            assert all(e["src"]=="0xba12222222228d8ba445958a75a0704d566bf2c8" and e["dst"]=="0xaa760d53541d8390074c61defeaba314675b8e3f" for e in events)
            assert len({e["asset"] for e in events})==5
        elif row=="902":
            assert h=="0xedd31e2a949b7957a786d44b071dbe1bc5abd5c57e269edb9ec2bf1af30e9ec4"
            events=[e for e in events if e["log_index"] in {32,33,34}]
            assert {(e["asset"],e["raw"]) for e in events}=={("0x6b175474e89094c44da98b954eedeac495271d0f","10895735615225072570402951"),("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","61350986336417"),("0xdac17f958d2ee523a2206206994597c13d831ec7","29461553771845")}
            assert all(e["src"]=="0x0248f752802b2cfb4373cc0c3bc3964429385c26" and e["dst"]=="0xe74b28c2eae8679e3ccc3a94d5d0de83ccb84705" for e in events)
        elif row=="1365":
            reviewed={"0xacf84c5944f662a4fcf783806993d713a150994932008e72e4e47a58d6665f7f":(15,"11455666712564"),"0xecb31ff694c0e6c5e5b225c261854c0749ecf5d53c698fcda61f2d8e3db8f9fc":(58,"38060996264534")}
            assert h in reviewed
            i,q=reviewed[h];events=[e for e in events if e["log_index"]==i]
            assert len(events)==1 and (events[0]["asset"],events[0]["src"],events[0]["dst"],events[0]["raw"])==("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","0x9a79f4105a4e1a050ba0b42f25351d394fa7e1dc","0x3ac96134fb0e42a52d33045aee50b89790f05ed0",q)
            evidence=evidence+[{"role":"initial_debit","source":"https://www.certik.com/blog/0xinfini-incident-analysis","scope":"two beneficiary credits, no repeated internal transfers"}]
        elif row=="1201":
            assert h=="0xb676d789bb8b66a08105c844a49c2bcffb400e5c1cfabd4bc30cca4bff3c9801"
            events=[e for e in events if e["log_index"]==28]
            assert len(events)==1 and (events[0]["asset"],events[0]["src"],events[0]["dst"],events[0]["raw"])==("0x0100546f2cd4c9d97f798ffc9755e47865ff7ee6","0xc4c319e2d4d66cca4464c0c2b32c9bd23ebe784e","0x30fb95794a2051abe30a67892b3a1fa73947aee5","4821550464760440887778")
            evidence=evidence+[{"role":"initial_debit","source":"https://alchemixfi.medium.com/curve-exploit-post-mortem-7142e78bc339","scope":"alETH extracted, exclude returned 40000 WETH flash loan and LP issuance"}]
        elif row=="588":
            # The project postmortem identifies the beneficiary. Select only
            # final receipts of net proceeds after the exploit-contract accounting.
            beneficiary="0xba5ed1488be60ba2facc6b66c6d6f0befba22ebe"
            expected={
              "0x44aad3b853866468161735496a5d9cc961ce5aa872924c5d78673076b1cd95aa":("0x277e851587eb5da22b52a10f4788576e68150277",{511,516,517,518,519,520}),
              "0xbde4521c5ac08d0033019993b0e7e1d29b1457e80e7743d318a3c27649ca4417":("0xfbc2e6b188013fc5eacd9944e6b8ced2c467464a",{1030,1031,1036,1037,1038,1039,1040,1041,1042,1043})}
            source,indices=expected[h]
            scoped=[e for e in events if beneficiary in (e["src"],e["dst"])]
            assert {e["log_index"] for e in scoped}==indices
            assert all(e["src"]==source and e["dst"]==beneficiary for e in scoped)
            assert len({e["asset"] for e in scoped})==len(scoped)
            events=scoped
            evidence=evidence+[{"role":"initial_debit","source":"https://ndxfi.medium.com/indexed-attack-post-mortem-b006094f0bdc","corroboration":"https://blocksec.com/blog/the-analysis-of-indexed-finance-security-incident","scope":"final beneficiary token credits, not gross internal movements or flash-loan amounts"}]
        elif row=="94":
            assert h=="0x9f14d093a2349de08f02fc0fb018dadb449351d0cdb7d0738ff69cc6fef5f299"
            wallet="0x8f6a86f3ab015f4d03ddb13abb02710e6d7ab31b"
            expected={275:"452912053033493786925",279:"1796239277284333418370",282:"2142797145",288:"5155863718616852657152992",294:"4125858256772000000000",300:"274939044087758284822"}
            scoped=[e for e in events if wallet in (e["src"],e["dst"])]
            assert {e["log_index"]:e["raw"] for e in scoped}==expected
            assert all(e["dst"]==wallet and e["src"] in {"0x59653e37f8c491c3be36e5dd4d503ca32b5ab2f4","0xf079d7911c13369e7fd85607970036d2883afcfd"} for e in scoped)
            events=scoped
            evidence=evidence+[{"role":"initial_debit","source":"https://medium.com/%40Knownsec_Blockchain_Lab/knownsec-blockchain-lab-i-kill-myself-monox-finance-security-incident-analysis-2dcb4d5ac8f","corroboration":"https://etherscan.io/address/0x8f6a86f3ab015f4d03ddb13abb02710e6d7ab31b","scope":"final selected recipient credits; excludes other outputs and native traces, no incident total"}]
        elif row=="992":
            assert h=="0x396a83df7361519416a6dc960d394e689dd0f158095cbc6a6c387640716f5475"
            wallet="0xc9b826bad20872eb29f9b1d8af4befe8460b50c6"
            expected={218:"32359711420",219:"2548804968791375657",335:"4630690495504823523",336:"192194354498504288901718",454:"287919243156368393",455:"35812011594",567:"2054685392857451919",568:"19184859751108358586988",686:"114641192803512962",687:"9801937450941582"}
            scoped=[e for e in events if wallet in (e["src"],e["dst"])]
            assert {e["log_index"]:e["raw"] for e in scoped}==expected
            assert all(e["dst"]==wallet and e["src"]=="0xaf2acf3d4ab78e4c702256d214a3189a874cdc13" for e in scoped)
            events=scoped
            evidence=evidence+[{"role":"initial_debit","source":"https://blog.kyberswap.com/post-mortem-kyberswap-elastic-exploit/","corroboration":"https://www.certik.com/blog/kyberswap-elastic","receipt_link":"https://etherscan.io/tx/"+h,"scope":"selected net recipient credits from documented exploit contract; first pair explicitly corroborated in postmortem; recipient actor label/ownership and other incident receipts remain open"}]
        elif row=="188":
            assert h=="0x8bf64bd802d039d03c63bf3614afc042f345e158ea0814c74be4b5b14436afb9"
            events=[e for e in events if e["log_index"] in {18,23}]
            assert {(e["asset"],e["raw"]) for e in events}=={("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","1739134492638"),("0x514910771af9ca656af840dff83e8264ecf986ca","43270327539946670956291")}
            assert all(e["dst"]=="0xb624e2b10b84a41687caec94bdd484e48d76b212" for e in events)
        elif len(events)!=1 and not (row in {"416","1243"} and len(events)==2 and len({(e["src"],e["dst"]) for e in events})==1 and len({e["asset"] for e in events})==2):continue
        if not all(e["kind"]=="token_transfer" for e in events):continue
        data,status,refs=evm_receipt(c,ch,h)
        if status!="verified":continue
        r,ts=data
        if int(r["status"],16)!=1:continue
        for e in events:
            a={"hash":h,"index":e["log_index"],"block":int(r["blockNumber"],16),"timestamp":ts,"src":e["src"],"dst":e["dst"],"asset":e["asset"],"raw":e["raw"],"receipt_refs":refs,"role_sources":evidence}
            grouped[(row,ch,e["dst"],e["asset"])].append(a)
    jobs=[]
    for (row,ch,w,asset),anchors in sorted(grouped.items()):
        anchors.sort(key=lambda a:(a["block"],a["index"]))
        # All reviewed anchor events in this address/token are included; no
        # silent truncation of a multi-credit lot.
        if anchors[-1]["timestamp"]-anchors[0]["timestamp"]>259200:continue
        spec={"row":row,"chain":ch,"wallet":w,"asset":asset,"anchors":anchors,"start":anchors[0]["timestamp"],"end":anchors[0]["timestamp"]+259200,"scope":"reviewed token-credit lot; not complete incident or destination ownership"}
        if row in {"1038","1305","426"}:
            spec["scope"]="selected source-linked initial token debit; branch-relative observation only; incident onset unresolved, no incident-wide timing or downstream expansion"
        spec["id"]=digest(encode([row,ch,w,asset,[(a["hash"],a["index"]) for a in anchors]]))
        jobs.append(spec)
    return jobs
WETH="0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
DEPOSIT="0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"
WITHDRAWAL="0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
def parse_log(l,asset,wrapped=False):
    assert l["address"].lower()==asset and not l.get("removed")
    assert len(l["data"])==66
    sig=l["topics"][0].lower()
    kind="token_transfer"
    if sig==TRANSFER and len(l["topics"])==3:
        src,dst=["0x"+v[-40:].lower() for v in l["topics"][1:]]
    elif wrapped and len(l["topics"])==2 and sig in (DEPOSIT,WITHDRAWAL):
        # Canonical WETH9 uses separate events instead of mint/burn
        # Transfer logs for conversion. ZERO is an accounting sentinel,
        # never interpreted as actual destination or destruction.
        addr="0x"+l["topics"][1][-40:].lower()
        src,dst,kind=(ZERO,addr,"wrap_eth") if sig==DEPOSIT else (addr,ZERO,"unwrap_weth")
    else:raise ValueError("unexpected event shape")
    return {"hash":l["transactionHash"].lower(),"index":int(l["logIndex"],16),"block":int(l["blockNumber"],16),"block_hash":l["blockHash"].lower(),"src":src,"dst":dst,"raw":str(int(l["data"],16)),"kind":kind}
def run(spec,db,out):
    t0=time.perf_counter();s={**spec,"status":"incomplete","metric_eligible":False}
    ch=spec["chain"];cid,spacing,width,urls,archives=CONFIG[ch];root=out/"raw"/ch
    c=connect(db,True)
    rpc=CachedRPC(urls,cid,root,timeout=7);archive=CachedRPC(archives,cid,root,timeout=8)
    wallet,asset=spec["wallet"],spec["asset"];topic="0x"+wallet[2:].rjust(64,"0")
    wrapped=ch=="ethereum" and asset==WETH
    directions=["in","out"]+(["wrap","unwrap"] if wrapped else [])
    pages=[];seq=[];blocks={};receipts={}
    for v in c.execute("SELECT DISTINCT b.payload FROM raw_call q JOIN raw_blob b ON b.sha=q.sha WHERE q.chain=? AND q.method='eth_getBlockByNumber'",(ch,)):
        b=json.loads(v["payload"])["result"];n=int(b["number"],16)
        if n in blocks and blocks[n]["hash"]!=b["hash"]:raise ValueError("conflicting block cache")
        blocks[n]=b
    def block(n):
        if n not in blocks:
            # Reuse exact canonical cached blocks, including other lots.
            blocks[n]=rpc.block(n)
        return blocks[n]
    def bt(n):return int(block(n)["timestamp"],16)
    def bound(t,lo,hi):
        assert bt(lo)<t<=bt(hi)
        while lo+1<hi:
            m=(lo+hi)//2
            if bt(m)<t:lo=m
            else:hi=m
        return hi
    try:
        start,end=spec["start"],spec["end"];first_anchor=spec["anchors"][0]["block"]
        left=max(0,first_anchor-1000)
        while bt(left)>=start:
            left=max(0,left-10000)
            if left==0:break
        first=bound(start,left,first_anchor)
        hi=first_anchor+int(259200/spacing*1.6)+1000
        while bt(hi)<=end:hi+=int(259200/spacing)
        last=bound(end+1,first_anchor,hi)-1
        assert bt(first-1)<start<=bt(first) and bt(last)<=end<bt(last+1)
        s.update(first_block=first,last_block=last)
        # No unbounded recursive splitting: each failure can be retried with
        # narrower pages in a later pass without discarding successful data.
        def page(direction,a,b,depth=0):
            topics={"out":[TRANSFER,topic],"in":[TRANSFER,None,topic],"wrap":[DEPOSIT,topic],"unwrap":[WITHDRAWAL,topic]}[direction]
            try:
                logs=rpc.call("eth_getLogs",[{"fromBlock":hex(a),"toBlock":hex(b),"address":asset,"topics":topics}])
                assert isinstance(logs,list) and len(logs)<10000
                pages.append({"direction":direction,"first":a,"last":b,"logs":logs})
            except Exception as e:
                if depth<2 and a<b:
                    m=(a+b)//2;page(direction,a,m,depth+1);page(direction,m+1,b,depth+1)
                else:raise RuntimeError("log page unavailable "+str(e))
        for direction in directions:
            for a in range(first,last+1,width):page(direction,a,min(last,a+width-1))
        ev={}
        for direction in directions:
            cursor=first
            for p in sorted((p for p in pages if p["direction"]==direction),key=lambda p:p["first"]):
                assert p["first"]==cursor;cursor=p["last"]+1
                for l in p["logs"]:
                    e=parse_log(l,asset,wrapped);assert p["first"]<=e["block"]<=p["last"] and e["src" if direction in ("out","unwrap") else "dst"]==wallet
                    assert e["kind"]=={"in":"token_transfer","out":"token_transfer","wrap":"wrap_eth","unwrap":"unwrap_weth"}[direction]
                    k=(e["hash"],e["index"]);assert k not in ev or ev[k]==e;ev[k]=e
            assert cursor==last+1
        seq=sorted(ev.values(),key=lambda e:(e["block"],e["index"]))
        assert len(seq)<=int(spec.get("event_budget",160)),"high-activity lot requires larger verification budget"
        for h in {e["hash"] for e in seq}:
            data,status,refs=evm_receipt(c,ch,h)
            if status=="verified":r,ts=data
            else:r=rpc.receipt(h);ts=bt(int(r["blockNumber"],16))
            assert r["transactionHash"].lower()==h and int(r["status"],16)==1
            b=block(int(r["blockNumber"],16));assert r["blockHash"].lower()==b["hash"].lower()
            actual={}
            for l in r["logs"]:
                if l["address"].lower()!=asset or not l.get("topics"):continue
                sig=l["topics"][0].lower()
                if not (sig==TRANSFER and len(l["topics"])==3 or wrapped and sig in (DEPOSIT,WITHDRAWAL) and len(l["topics"])==2):continue
                e=parse_log(l,asset,wrapped)
                if wallet in (e["src"],e["dst"]):actual[(h,e["index"])]=e
            expected={k:e for k,e in ev.items() if k[0]==h}
            assert actual==expected,"receipt log scope mismatch"
            receipts[h]=r
        anchors={(a["hash"],a["index"]):a for a in spec["anchors"]}
        atomic=bool(spec.get("atomic_net_credit"))
        if atomic:
            assert not wrapped and len(anchors)==1
            a=next(iter(anchors.values()))
            scoped=[e for e in seq if e["hash"]==a["hash"]]
            assert scoped and all(e["block"]==a["block"] for e in scoped)
            assert [(e["index"],e["src"],e["dst"],e["raw"]) for e in scoped]==[tuple(v) for v in a["scoped_events"]]
            net=sum(int(e["raw"])*((e["dst"]==wallet)-(e["src"]==wallet)) for e in scoped)
            assert net==int(a["raw"])>0 and a["index"]==scoped[-1]["index"]
        else:
            for k,a in anchors.items():
                e=ev[k];assert all(e[v]==a[v] for v in ("hash","index","block","src","dst","raw"))
        def balance(n):return int(archive.call("eth_call",[{"to":asset,"data":"0x70a08231"+wallet[2:].rjust(64,"0")},hex(n)]),16)
        op,cl=balance(first-1),balance(last)
        inc=sum(int(e["raw"]) for e in seq if e["dst"]==wallet and e["src"]!=wallet)
        sent=sum(int(e["raw"]) for e in seq if e["src"]==wallet and e["dst"]!=wallet)
        s.update(opening_raw=str(op),incoming_raw=str(inc),outgoing_raw=str(sent),closing_raw=str(cl),balance_residual_raw=str(op+inc-sent-cl))
        assert op+inc-sent==cl,"historical balance residual"
        s.update(balance_reconciled=True,opening_raw=str(op),incoming_raw=str(inc),outgoing_raw=str(sent),closing_raw=str(cl))
        entries=[];frontier=[]
        for e in seq:
            e["timestamp"]=bt(e["block"]);assert start<=e["timestamp"]<=end
            if e["src"]==e["dst"] or int(e["raw"])==0:continue
            delta=int(e["raw"])*(1 if e["dst"]==wallet else -1)
            if atomic and e["hash"]==a["hash"]:
                # The initial transaction is atomic: principal and its repayment
                # do not count as post-credit exits. Keep every physical log.
                if e["index"]==a["index"]:
                    entries.append((e["block"],e["index"],int(a["raw"]),True))
                continue
            entries.append((e["block"],e["index"],delta,(e["hash"],e["index"]) in anchors))
            if delta<0:frontier.append({"hash":e["hash"],"index":e["index"],"recipient":None if e["kind"]=="unwrap_weth" else e["dst"],"kind":e["kind"],"raw":e["raw"],"timestamp":e["timestamp"],"status":"conversion_to_native_eth_trace_open" if e["kind"]=="unwrap_weth" else "observed_exit_provenance_and_destination_open"})
        total=sum(int(a["raw"]) for a in anchors.values())
        if atomic:
            # Reject hidden preexisting position or a second scoped event
            # before the atomic initial credit; all such cases need review.
            assert op==0 and seq[0]["hash"]==a["hash"]
            gross=op
            for e in seq:
                gross+=int(e["raw"])*((e["dst"]==wallet)-(e["src"]==wallet))
                assert gross>=0
            assert gross==cl
        m=first_exit_bounds(entries,op,total);assert int(m["closing_raw"])==cl
        timed(m,bt,start,end-start)
        s.update(status="reconciled",metric_eligible=True,metric=m,anchor_raw=str(total),frontier=frontier,metric_scope="first exit of atomic net token credit, excluding internal churn" if atomic else "first exit from token position; WETH unwrapping is not necessarily exit from address" if wrapped else "first exit from token address balance",wrapped_accounting=wrapped)
    except Exception as e:s["error"]=type(e).__name__+": "+str(e)[:350]
    finally:
        c.close()
        s.update(events=len(seq),pages=len(pages),seconds=round(time.perf_counter()-t0,3))
        dump(out/"windows"/(spec["id"]+".json"),{"window":s,"pages":pages,"events":seq})
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--limit",type=int,default=20);p.add_argument("--workers",type=int,default=3);p.add_argument("--rows",nargs="+");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);start=time.perf_counter();c=connect(a.db)
    baseline=[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    jobs=plan(c)
    c.executescript("""CREATE TABLE IF NOT EXISTS token_window(id TEXT PRIMARY KEY,row TEXT,chain TEXT,status TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS token_window_event(window_id TEXT NOT NULL REFERENCES token_window(id),hash TEXT NOT NULL,log_index INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(window_id,hash,log_index));""")
    completed={x[0] for x in c.execute("SELECT id FROM token_window WHERE status='reconciled'")};c.close()
    # Round-robin incidents before additional lots, so large cases cannot
    # consume the entire budget.
    byrow=defaultdict(list)
    for j in jobs:
        if j["id"] not in completed and (not a.rows or j["row"] in a.rows):byrow[j["row"]].append(j)
    pending=[]
    while any(byrow.values()):
        for row in sorted(byrow):
            if byrow[row]:pending.append(byrow[row].pop(0))
    selected=pending[:a.limit];dump(a.out/"window-plan.json",{"all":jobs,"selected":selected})
    print("WINDOW_PLAN "+encode({"eligible":len(jobs),"selected":len(selected),"incidents":len({j["row"] for j in selected})}),flush=True)
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        results=list(pool.map(lambda s:run(s,a.db,a.out),selected))
    c=connect(a.db)
    for r in results:
        i=r["id"];v=json.loads((a.out/"windows"/(i+".json")).read_text())
        c.execute("DELETE FROM token_window_event WHERE window_id=?",(i,))
        c.execute("INSERT OR REPLACE INTO token_window VALUES(?,?,?,?,?)",(i,r["row"],r["chain"],r["status"],encode(r)))
        for e in v["events"]:c.execute("INSERT INTO token_window_event VALUES(?,?,?,?)",(i,e["hash"],e["index"],encode(e)))
    # Import all successful raw calls, including incomplete windows.
    for f in sorted((a.out/"raw").glob("*/*/*.json")):
        obj=json.loads(f.read_text());ch=f.relative_to(a.out/"raw").parts[0];method=obj["method"]
        payload=encode(obj);sha=digest(payload);ident=identity(method,obj["result"],obj.get("params",[]))
        c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,payload))
        c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"window-engine/"+sha))
    assert baseline==[tuple(x) for x in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    good=[r for r in results if r["status"]=="reconciled"]
    info={"eligible_lots":len(jobs),"attempted":len(results),"statuses":dict(Counter(r["status"] for r in results)),"new_reconciled_windows":len(good),"new_metric_lots":sum(r["metric_eligible"] for r in good),"new_window_incidents":len({r["row"] for r in good}),"events_reconciled":sum(r["events"] for r in good),"observed_exit_events":sum(len(r["frontier"]) for r in good),"new_economic_promotions":0,"seconds":round(time.perf_counter()-start,3)}
    dump(a.out/"window-summary.json",info);dump(a.out/"window-results.json",results)
    print("WINDOW_SUMMARY "+encode(info));print("WINDOW_CASES "+encode([{k:r.get(k) for k in ("row","asset","status","events","error","anchor_raw","metric","seconds")} for r in results]));c.close()
if __name__=="__main__":main()
