"""Independent monthly end-of-day totalSupply anchors; not circulating supply."""
import json, urllib.request, urllib.error, datetime, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

UTC=datetime.timezone.utc
CHAINS={
 "ethereum": (["https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://rpc.flashbots.net","https://mainnet.gateway.tenderly.co","https://1rpc.io/eth"], {"USDT":"0xdAC17F958D2ee523a2206206994597C13D831ec7","USDC":"0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"}),
 "tron": (["https://tron-evm-rpc.publicnode.com","https://api.trongrid.io/jsonrpc"], {"USDT":"0xa614f803B6FD780986A42c78Ec9c7f77e6DeD13C"})
}
def rpc(url,method,params):
    req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers={"Content-Type":"application/json","User-Agent":"stablecoin-research/1"})
    for attempt in range(3):
        time.sleep(0.6)
        try:
            with urllib.request.urlopen(req,timeout=12) as res: obj=json.load(res)
            break
        except urllib.error.HTTPError as e:
            if e.code!=429 or attempt==2: raise
            time.sleep(30*(attempt+1))
    if obj.get("error") or obj.get("result") is None: raise ValueError(str(obj)[:500])
    return obj["result"]
def block_at(url,ts):
    lo,hi=0,int(rpc(url,"eth_blockNumber",[]),16)
    while lo<hi:
        mid=(lo+hi+1)//2
        b=rpc(url,"eth_getBlockByNumber",[hex(mid),False])
        if int(b["timestamp"],16)<=ts: lo=mid
        else: hi=mid-1
    b=rpc(url,"eth_getBlockByNumber",[hex(lo),False])
    nxt=rpc(url,"eth_getBlockByNumber",[hex(lo+1),False])
    if not int(b["timestamp"],16)<=ts<int(nxt["timestamp"],16): raise ValueError("invalid boundary")
    return lo,b["hash"]
def anchor(day):
    urls=["https://eth.drpc.org","https://mainnet.gateway.tenderly.co"]
    tokens=CHAINS["ethereum"][1]
    ts=int(datetime.datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())+86399
    out={"chain":"ethereum","date":day,"observations":[]}
    try:
        block,h=block_at(urls[1],ts)
    except Exception as e:
        out["boundary_error"]=str(e)
        return out
    for url in urls:
        try:
            if int(rpc(url,"eth_chainId",[]),16)!=1: raise ValueError("wrong chain")
            b=rpc(url,"eth_getBlockByNumber",[hex(block),False])
            nxt=rpc(url,"eth_getBlockByNumber",[hex(block+1),False])
            t,nt=int(b["timestamp"],16),int(nxt["timestamp"],16)
            if b["hash"]!=h or not t<=ts<nt: raise ValueError("boundary disagreement")
            for token,address in tokens.items():
                try:
                    raw=rpc(url,"eth_call",[{"to":address,"data":"0x18160ddd"},hex(block)])
                    if not isinstance(raw,str) or len(raw)!=66: raise ValueError("invalid uint256")
                    out["observations"].append({"endpoint":url,"token":token,"block":block,"block_hash":h,"timestamp":t,"next_timestamp":nt,"raw":raw,"total_supply_atomic":str(int(raw,16)),"status":"candidate"})
                except Exception as e: out["observations"].append({"endpoint":url,"token":token,"status":"unavailable","error":str(e)})
        except Exception as e: out["observations"].append({"endpoint":url,"status":"unavailable","error":str(e)})
    return out
if __name__=="__main__":
    import calendar
    skip={"2020-01-31","2022-12-31","2025-06-30","2025-07-31","2026-10-31"}
    days=[f"{y:04d}-{m:02d}-{calendar.monthrange(y,m)[1]:02d}" for y in range(2020,2027) for m in range(1,13) if (y,m)<=(2026,10)]
    # Prior audited batches cover 2020-02 through 2025-12, plus five pinned dates.
    # Collect remaining nine 2026 anchors only; sequential execution within workflow timeout.
    days=[d for d in days if d not in skip and "2026-01-31"<=d<="2026-09-30"]
    p=Path("output/supply-independent");p.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=1) as ex:
        for day,row in zip(days,ex.map(anchor,days)):
            (p/f"{day}.json").write_text(json.dumps(row,indent=2))
    print("Monthly anchors complete; not daily circulating supply.")
