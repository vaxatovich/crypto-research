"""Target 18 unresolved TRON duplicate, ledger and freeze-boundary cases.
Complete solidified freeze-block receipts resolve local ordering. Transfer-index
completeness outside these blocks is still an assumption. No historical zero
accepted solely from an empty index and zero current-state anchor."""
import csv,json,random,sys,time
from collections import Counter,defaultdict
from pathlib import Path
from reconstruct_tron_balances import call,address,norm,dump,verify,TOKEN,HEX,stamp,TOPICS
from mass_tron_balances import head,constant,events,START,CUTOFF
from tron_bounded_mass_repair import transfer_history
from stablecoin_freezes import topic
OUT=Path("output");OUT.mkdir(exist_ok=True)
TRANSFER=norm(topic("Transfer(address,address,uint256)"))
BURN=TOPICS["DestroyedBlackFunds(address,uint256)"]
FREEZE=TOPICS["AddedBlackList(address)"]
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def words(l):
 data=norm(l.get("data",""));assert len(data)%64==0
 return [norm(t) for t in l["topics"][1:]]+[data[i:i+64] for i in range(0,len(data),64)]
def log_events(rec,w):
 out=[]
 for i,l in enumerate(rec.get("log",[])):
  if address(l["address"])!=HEX:continue
  sig=norm(l["topics"][0])
  if sig not in (TRANSFER,BURN,FREEZE):continue
  v=words(l)
  if sig==TRANSFER:
   assert len(v)==3 and v[0][:24]==v[1][:24]=="0"*24
   fr,to=v[0][-40:],v[1][-40:];val=int(v[2],16)
   if w in (fr,to):out.append((i,"transfer",val*(int(to==w)-int(fr==w)),(fr,to,val)))
  elif sig==BURN:
   assert len(v)==2 and v[0][:24]=="0"*24
   if v[0][-40:]==w:out.append((i,"burn",int(v[1],16),None))
  else:
   assert len(v)==1 and v[0][:24]=="0"*24
   if v[0][-40:]==w:out.append((i,"freeze",0,None))
 if out:
  assert rec.get("receipt",{}).get("result")=="SUCCESS" and rec.get("result")!="FAILED"
 return out
def full_block(b,t,w,folder):
 block=call("/walletsolidity/getblockbynum",body={"num":b})
 rr=call("/walletsolidity/gettransactioninfobyblocknum",body={"num":b})
 dump(folder/"freeze_block.json",block);dump(folder/"freeze_block_receipts.json",rr)
 hdr=block["block_header"]["raw_data"];assert int(hdr["number"])==b and int(hdr["timestamp"])==t
 ids=[norm(x["txID"]) for x in block.get("transactions",[])]
 assert len(ids)==len(set(ids)) and isinstance(rr,list)
 by={norm(x["id"]):x for x in rr};assert len(by)==len(rr) and set(by)==set(ids),"incomplete block receipts"
 out=[]
 for txi,tx in enumerate(ids):
  rec=by[tx];assert int(rec["blockNumber"])==b and int(rec["blockTimeStamp"])==t
  out += [(txi,i,tx,kind,val,pattern) for i,kind,val,pattern in log_events(rec,w)]
 return out
def snapshot(origin,w,folder):
 def h(name):
  j=call("/walletsolidity/getnowblock",body={});dump(folder/name,j)
  a=j["block_header"]["raw_data"];return int(a["number"]),int(a["timestamp"])
 a=h("snapshot_before.json")
 q={"owner_address":"41"+origin,"contract_address":"41"+HEX,"function_selector":"balanceOf(address)","parameter":"0"*24+w,"visible":False}
 j=call("/walletsolidity/triggerconstantcontract",body=q);dump(folder/"snapshot_balance.json",{"query":q,"response":j})
 v=j.get("constant_result",[]);assert j.get("result",{}).get("result") is True and len(v)==1 and len(v[0])==64
 b=h("snapshot_after.json");assert a[0]<=b[0] and a[1]<=b[1] and b[1]-a[1]<=60000
 return int(v[0],16),a,b
def reverse(running,kind,val):
 if kind=="burn":
  if running!=0:raise ValueError("reverse burn anchor mismatch")
  running=val
 elif kind=="transfer":running-=val
 if running<0:raise ValueError("negative reverse ledger")
 return running
def main():
 ff=list(Path("input/consolidated").rglob("balances_consolidated.csv"));assert len(ff)==1
 rows=read(ff[0]);assert len(rows)==9178
 hist=defaultdict(list);source={}
 for f in sorted(Path("input/history").rglob("monthly/*.csv")):
  for r in read(f):
   k=(norm(r["transaction_hash"]),int(r["log_index"]))
   if k in source:assert source[k]==r;continue
   source[k]=r;hist[address(r["wallet_hex"])].append(r)
 assert sum(r["event"]=="AddedBlackList(address)" and "2020-01-01"<=r["timestamp_utc"][:10]<"2026-11-01" for r in source.values())==9178
 targets=[r for r in rows if r["error"] in ("ambiguous duplicate transfer","ledger mismatch","negative ledger") or r["status"]=="ambiguous_freeze_boundary"]
 assert len(targets)==18
 controls=random.Random(7251).sample(sorted((r for r in rows if r["status"]=="candidate_ledger_reconciled" and r["year"]=="2026" and int(r["balance_raw"])>0 and int(r["transfer_count"])>2),key=lambda r:r["tx"]),4)
 sample=controls+targets;dump(OUT/"sample.json",sample)
 contract=call("/wallet/getcontract",body={"value":"41"+HEX,"visible":False});dump(OUT/"contract.json",contract)
 origin=address(contract["origin_address"]);h0=head()
 owners={origin,"0"*40,HEX,f'{constant(origin,"owner()"):040x}'}
 for e in events("OwnershipTransferred",START,h0[1],OUT/"ownership"):owners.update(address(e["result"][str(i)]) for i in (0,1))
 assert not events("Deprecate",START,h0[1],OUT/"deprecate") and constant(origin,"deprecated()")==0
 post=defaultdict(list)
 for e in events("DestroyedBlackFunds",CUTOFF,h0[1],OUT/"post_burns"):
  post[address(e["result"]["0"])].append((int(e["block_timestamp"]),int(e["result"]["1"])))
 results=[]
 for r in sample:
  time.sleep(3)
  w=address(r["wallet"]);tx=norm(r["tx"]);idx=int(r["index"]);t=stamp(r["freeze_utc"]);b=int(r["block_number"])
  folder=OUT/"cases"/f"{tx}-{idx}"
  item={"wallet":r["wallet"],"tx":tx,"index":idx,"original_status":r["status"],"original_error":r["error"],"status":"unavailable"}
  try:
   if w in owners:raise ValueError("special wallet")
   a=source[tx,idx];assert address(a["wallet_hex"])==w and stamp(a["timestamp_utc"])==t and int(a["block_number"])==b
   verify(a,folder)
   blocklogs=full_block(b,t,w,folder)
   marker=[(j,i) for j,i,x,k,v,p in blocklogs if x==tx and i==idx and k=="freeze"];assert len(marker)==1
   boundary=sorted((j,i,k,v) for j,i,x,k,v,p in blocklogs if (j,i)>marker[0] and k in ("transfer","burn"))
   known_burns=Counter((norm(x["transaction_hash"]),int(x["log_index"]),int(x["destroyed_units_raw"])) for x in hist[w] if x["event"]=="DestroyedBlackFunds(address,uint256)" and stamp(x["timestamp_utc"])==t)
   assert known_burns==Counter((x,i,v) for j,i,x,k,v,p in blocklogs if k=="burn"),"freeze block burn mismatch"
   anchor,b0,b1=snapshot(origin,w,folder);assert h0[1]<=b0[1]
   item.update(anchor_raw=str(anchor),snapshot_start=b0,snapshot_end=b1,freeze_block_events=len(blocklogs),boundary_events=len(boundary))
   raw,n=transfer_history(w,t,b1[1],folder/"transfer_pages")
   bytx=defaultdict(Counter);times={}
   for x in raw:
    if x.get("type")=="Approval":continue
    assert x.get("type")=="Transfer" and address(x["token_info"]["address"])==HEX
    fr,to=address(x["from"]),address(x["to"]);v=int(x["value"]);ts=int(x["block_timestamp"]);tid=norm(x["transaction_id"])
    assert w in (fr,to) and v>=0 and t<=ts<=b1[1]
    if b0[1]<=ts<=b1[1]:raise ValueError("snapshot boundary transfer")
    assert times.setdefault(tid,ts)==ts
    bytx[tid][fr,to,v]+=1
   boundary_actual=defaultdict(Counter)
   for j,i,x,k,v,p in blocklogs:
    if k=="transfer":boundary_actual[x][p]+=1
   for tid,c in bytx.items():
    if times[tid]==t:assert set(c)<=set(boundary_actual[tid]),"indexed freeze block transfer missing in receipt"
   changes=defaultdict(int);duplicates=0;index_rows=0;receipt_transfers=0;corrected_rows=0
   for tid,c in bytx.items():
    index_rows+=sum(c.values())
    if times[tid]==t:continue
    if any(n>1 for n in c.values()):
     rec=call("/walletsolidity/gettransactioninfobyid",body={"value":tid});dump(folder/"duplicates"/(tid+".json"),rec)
     assert norm(rec["id"])==tid and int(rec["blockTimeStamp"])==times[tid]
     actual=Counter(p for i,k,v,p in log_events(rec,w) if k=="transfer")
     assert set(c)<=set(actual),"indexed duplicate absent from receipt"
     duplicates+=1;receipt_transfers+=sum(actual.values());corrected_rows+=sum(actual.values())-sum(c.values());c=actual
    for (fr,to,v),count in c.items():changes[times[tid]]+=count*v*(int(to==w)-int(fr==w))
   burns=[]
   for x in hist[w]:
    if x["event"]=="DestroyedBlackFunds(address,uint256)" and t<stamp(x["timestamp_utc"])<b0[1]:
     verify(x,folder/"burn_receipts");burns.append((stamp(x["timestamp_utc"]),int(x["destroyed_units_raw"])))
   burns+= [(ts,v) for ts,v in post[w] if t<ts<b0[1]]
   assert not any(b0[1]<=ts<=b1[1] for ts,v in post[w])
   assert len({ts for ts,v in burns})==len(burns) and not any(ts in changes for ts,v in burns),"ambiguous intermediate burn"
   bm=dict(burns);running=anchor
   for ts in sorted(set(changes)|set(bm),reverse=True):running=reverse(running,"burn" if ts in bm else "transfer",bm[ts] if ts in bm else changes[ts])
   for j,i,k,v in reversed(boundary):running=reverse(running,k,v)
   if not index_rows and not boundary and anchor==0 and not burns:raise ValueError("empty zero snapshot is not evidence")
   item.update(status="conditional_receipt_order_candidate",balance_raw=str(running),duplicate_transactions=duplicates,duplicate_receipt_transfers=receipt_transfers,corrected_index_rows=corrected_rows,index_rows=index_rows,transfer_requests=n,control_match=(running==int(r["balance_raw"])) if r in controls else None)
  except Exception as e:item.update(status="unavailable",error=repr(e)[:300])
  if '429' in item.get('error',''):
   time.sleep(60)
  results.append(item);dump(OUT/"results.json",results);print("ORDER_CASE",json.dumps(item),flush=True)
 h1=head();governance=events("OwnershipTransferred",h0[1]+1,h1[1],OUT/"late_ownership")+events("Deprecate",h0[1]+1,h1[1],OUT/"late_deprecation")
 late=events("DestroyedBlackFunds",h0[1]+1,h1[1],OUT/"late_burns")
 for r in results:
  if r["status"]=="conditional_receipt_order_candidate" and (governance or any(address(e["result"]["0"])==address(r["wallet"]) and int(e["block_timestamp"])<=r["snapshot_end"][1] for e in late)):
   r.update(status="unavailable",error="late governance/burn invalidates snapshot")
 dump(OUT/"results.json",results)
 summary={"target_cases":18,"controls":4,"counts":dict(Counter(r["status"] for r in results)),"new_candidates":sum(r["status"]=="conditional_receipt_order_candidate" and r["original_status"]!="candidate_ledger_reconciled" for r in results),"control_matches":sum(r["status"]=="conditional_receipt_order_candidate" and r["control_match"] is True for r in results),"control_mismatches":sum(r["status"]=="conditional_receipt_order_candidate" and r["control_match"] is False for r in results),"exact_independent_history_verified":False}
 dump(OUT/"summary.json",summary);print("ORDER_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
