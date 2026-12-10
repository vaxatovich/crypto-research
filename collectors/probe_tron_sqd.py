"""Independent SQD diagnostic for July 12, 2025. Bounded pilot, not a full balance certification."""
import csv,json,random,time,sys
from pathlib import Path
from collections import defaultdict,Counter
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from stablecoin_freezes import topic,dump
OUT=Path("output");OUT.mkdir(exist_ok=True)
ADDR="a614f803b6fd780986a42c78ec9c7f77e6ded13c"
API="https://portal.sqd.dev/datasets/tron-mainnet/finalized-stream"
def norm(x):return x.lower().removeprefix("0x")
def request(q):
 req=Request(API,data=json.dumps(q).encode(),headers={"Content-Type":"application/json","User-Agent":"crypto-research/1.0"})
 with urlopen(req,timeout=60) as f:
  return [json.loads(line) for line in f if line.strip()]
def main():
 files=list(Path("input").rglob("balances_consolidated.csv"))
 assert len(files)==1
 with files[0].open() as f:rows=list(csv.DictReader(f))
 assert len(rows)==9178
 cohort=[r for r in rows if r["freeze_utc"].startswith("2025-07-12")]
 assert len(cohort)==790
 rng=random.Random(7251)
 sample=[]
 for status in ("empty_history_unverified","candidate_ledger_reconciled"):
  rr=sorted((r for r in cohort if r["status"]==status),key=lambda r:r["wallet"])
  sample.extend(rng.sample(rr,6))
 dump(OUT/"sample.json",sample)
 wallets={norm(r["wallet"]):r for r in sample}
 assert len(wallets)==12
 words=["0"*24+w for w in wallets]
 transfer=norm(topic("Transfer(address,address,uint256)"))
 burn=norm(topic("DestroyedBlackFunds(address,uint256)"))
 add=norm(topic("AddedBlackList(address)"))
 # First test a narrow range covering the known freeze events to validate provider schema.
 filters=[{"address":[ADDR],"topic0":[add],"transaction":True}]
 fields={"block":{"number":True,"timestamp":True,"hash":True},"log":{"address":True,"topics":True,"data":True,"transactionIndex":True,"logIndex":True},"transaction":{"hash":True}}
 a,b=min(int(r["block_number"]) for r in sample),max(int(r["block_number"]) for r in sample)
 def scan(lo,hi,filters,label,cap):
  found=[];cursor=lo;started=time.monotonic()
  for i in range(cap):
   if time.monotonic()-started>720:raise TimeoutError(label+" time cap")
   q={"type":"tron","fromBlock":cursor,"toBlock":hi,"logs":filters,"fields":fields}
   try: batch=request(q)
   except HTTPError as e:
    dump(OUT/label/f"error-{i}.json",{"query":q,"status":e.code,"body":e.read(2000).decode(errors="replace")});raise
   dump(OUT/label/f"{i:04}.json",{"query":q,"response":batch})
   if not batch:raise ValueError(label+" no terminal block; coverage not proven")
   heights=[int(v["header"]["number"]) for v in batch]
   if heights!=sorted(set(heights)) or heights[0]<cursor or heights[-1]>hi:raise ValueError("bad block sequence")
   for obj in batch:
    for l in obj.get("logs",[]):
     assert norm(l["address"])==ADDR
     found.append((int(obj["header"]["number"]),l,obj.get("transactions",[])))
   cursor=heights[-1]+1
   print("CHECKPOINT",label,cursor,hi,len(found),flush=True)
   if cursor>hi:return found
  raise ValueError(label+" cap; no complete coverage")
 try:
  hits=scan(a,b,filters,"freeze_control",30)
  matched={}
  for block,l,txs in hits:
   if norm(l["topics"][0])!=add:raise ValueError("unexpected topic")
   words0=[norm(t) for t in l["topics"][1:]]
   data=norm(l.get("data",""))
   words0 += [data[i:i+64] for i in range(0,len(data),64)]
   if len(words0)!=1 or len(words0[0])!=64:raise ValueError("freeze ABI")
   w=words0[0][-40:]
   if w not in wallets:continue
   matches=[t for t in txs if t["transactionIndex"]==l["transactionIndex"]]
   assert len(matches)==1
   assert block==int(wallets[w]["block_number"]) and norm(matches[0]["hash"])==norm(wallets[w]["tx"])
   matched[w]=(block,int(l["transactionIndex"]),int(l["logIndex"]))
  assert len(matched)==12
  dump(OUT/"freeze_control_matches.json",matched)
  # Narrow independent history query: all relevant logs up to the freeze, grouped by address.
  # Burn events are not assumed indexed; use complete existing burn history as separate check.
  filters=[{"address":[ADDR],"topic0":[transfer],"topic1":words,"transaction":True},{"address":[ADDR],"topic0":[transfer],"topic2":words,"transaction":True}]
  hits=scan(0,b,filters,"transfer_history",120)
  changes=defaultdict(list);seen=set()
  for block,l,txs in hits:
   t=[norm(x) for x in l["topics"]]
   assert len(t)==3 and t[0]==transfer and len(norm(l["data"]))==64
   fr,to=t[1][-40:],t[2][-40:];assert fr in wallets or to in wallets
   k=(block,int(l["transactionIndex"]),int(l["logIndex"]))
   assert k not in seen;seen.add(k)
   v=int(norm(l["data"]),16)
   for w in {fr,to}&wallets.keys():
    if k<matched[w]:changes[w].append((k,v*(int(w==to)-int(w==fr))))
  results=[]
  for w,r in wallets.items():
   net=sum(v for _,v in changes[w])
   results.append({"wallet":w,"status":r["status"],"candidate_raw":r["balance_raw"],"transfer_logs_before_freeze":len(changes[w]),"net_transfer_raw":net,"matches_candidate":net==int(r["balance_raw"]),"qualification":"transfer_only; issuer mutations and burns still require separate verification"})
  dump(OUT/"results.json",results);print("SQD_RESULTS",json.dumps(results),flush=True)
 except Exception as e:
  dump(OUT/"failure.json",{"error":str(e)[:500]});print("SQD_FAILURE",str(e)[:500],flush=True);return 1
 return 0
if __name__=="__main__":sys.exit(main())
