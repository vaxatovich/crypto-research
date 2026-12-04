import json, pathlib, re, urllib.request, time
ROOT=pathlib.Path("audit-input")
OUT=pathlib.Path("audit-output")
OUT.mkdir(exist_ok=True)
providers={"publicnode":"https://ethereum-rpc.publicnode.com","flashbots":"https://rpc.flashbots.net","drpc":"https://eth.drpc.org","1rpc":"https://1rpc.io/eth"}
def rpc(url,method,params):
    try:
        req=urllib.request.Request(url,json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),{"Content-Type":"application/json","User-Agent":"stablecoin-research/1"})
        with urllib.request.urlopen(req,timeout=25) as f: data=json.load(f)
        return data
    except Exception as e: return {"error":str(e)}
def hashes(obj):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if re.sub(r"[^a-z]","",k.lower()) in ("tx","txid","txhash","transactionhash","transactionid","hash") and isinstance(v,str) and re.fullmatch(r"0x[0-9a-fA-F]{64}",v): yield v.lower()
            elif isinstance(v,(dict,list)): yield from hashes(v)
    elif isinstance(obj,list):
        for v in obj: yield from hashes(v)
sources={}
for p in ROOT.rglob("unresolved.json"):
    data=json.loads(p.read_text())
    for h in hashes(data): sources.setdefault(h,[]).append(str(p))
(OUT/"targets.json").write_text(json.dumps(sources,indent=2))
for h,paths in sorted(sources.items()):
    result={"hash":h,"sources":paths,"providers":{}}
    for name,url in providers.items():
        receipt=rpc(url,"eth_getTransactionReceipt",[h])
        r=receipt.get("result")
        entry={"receipt":receipt}
        if isinstance(r,dict) and r.get("blockHash"):
            entry["block"]=rpc(url,"eth_getBlockByHash",[r["blockHash"],False])
        result["providers"][name]=entry
        time.sleep(.3)
    (OUT/(h+".json")).write_text(json.dumps(result,indent=2))
if len(sources)!=11: raise SystemExit(f"Expected 11 distinct targets; extracted {len(sources)}. Inspect targets and source files.")
