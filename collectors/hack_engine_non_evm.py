"""Non-EVM evidence hydration. Evidence observations only, no attribution changes."""
import argparse, hashlib, json, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from collectors.hack_engine import connect, encode, digest, dump, cached

SOL=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com","https://solana.drpc.org"]
BTC=["https://mempool.space/api","https://blockstream.info/api"]
STELLAR=["https://horizon.stellar.org"]
CARDANO=["https://api.koios.rest/api/v1","https://api.koios.rest/api/v0"]
TRON=["https://api.trongrid.io"]
SUPPORTED={"solana","bitcoin","stellar","cardano","tron","near"}
NEAR=["https://archival-rpc.mainnet.near.org","https://archival-rpc.mainnet.fastnear.com"]
def check(ok,reason):
    if not ok:raise ValueError(reason)
def iso(s):return int(datetime.fromisoformat(s.replace("Z","+00:00")).timestamp())
def expected(t):
    r=t["receipt"]; ts=r.get("timestamp_utc",r.get("timestamp",r.get("created_at")))
    return (int(r.get("slot",r.get("block",r.get("ledger")))),iso(ts) if isinstance(ts,str) and ("T" in ts or "Z" in ts) else int(ts))
def verify_expected(t,n,ts):
    check((n,ts)==expected(t),"historical block/time mismatch")
def h256(x):return hashlib.sha256(hashlib.sha256(x).digest()).digest()
def merkle_root(h,proof):
    x=bytes.fromhex(h)[::-1];pos=int(proof["pos"])
    for sib in proof["merkle"]:
        y=bytes.fromhex(sib)[::-1]
        x=h256(y+x if pos&1 else x+y);pos>>=1
    check(pos==0,"merkle position exceeds depth")
    return x[::-1].hex()
class Client:
    def __init__(self,c,chain):
        self.c=c;self.chain=chain;self.raw=[];self.http=0;self.errors=Counter();self.local={};self.cooldown={};self.next_request={}
    def get(self,method,ident,providers,request,validate=lambda r:None):
        k=(method,ident)
        if k in self.local:
            r,sha=self.local[k];validate(r);return r,sha
        for sha,r in cached(self.c,self.chain,method,ident):
            try:validate(r);self.local[k]=(r,sha);return r,sha
            except Exception:pass
        last=[]
        for base in providers:
            delay=max(0,self.cooldown.get(base,0)-time.monotonic(),self.next_request.get(base,0)-time.monotonic())
            if delay:
                if self.chain!='solana' or delay>45:continue
                time.sleep(delay)
            try:
                url,body=request(base)
                req=Request(url,data=None if body is None else encode(body).encode(),headers={"User-Agent":"historical-research/1.0","Content-Type":"application/json"})
                self.http+=1
                self.next_request[base]=time.monotonic()+(1.4 if self.chain=='solana' else 0.15)
                with urlopen(req,timeout=10) as resp:r=json.load(resp)
                if isinstance(r,dict) and "jsonrpc" in r:
                    check(not r.get("error") and r.get("result") is not None,"RPC result unavailable")
                    r=r["result"]
                validate(r)
                obj={"provider":base,"method":method,"identity":ident,"result":r}
                sha=digest(encode(obj));self.raw.append((method,ident,sha,obj))
                self.local[k]=(r,sha);return r,sha
            except Exception as e:
                code=getattr(e,"code",None)
                if code==429:
                    try:retry=int(e.headers.get('Retry-After') or 12)
                    except (TypeError,ValueError):retry=12
                    self.cooldown[base]=time.monotonic()+min(45,max(12,retry))
                self.errors[base+":"+type(e).__name__+(f":{code}" if code else "")]+=1
                last.append(type(e).__name__+": "+str(e)[:120])
        raise ValueError(method+" unavailable: "+"; ".join(last))
    def sol(self,method,ident,params,validate):
        return self.get(method,ident,SOL,lambda u:(u,{"jsonrpc":"2.0","id":1,"method":method,"params":params}),validate)
    def rest(self,method,ident,providers,path,validate,body=None):
        return self.get(method,ident,providers,lambda u:(u+path,body),validate)
def solana(client,t,h):
    slot,ts=expected(t)
    def valid(r):
        check(r["slot"]==slot and r["blockTime"]==ts and r["transaction"]["signatures"][0]==h and r["meta"] is not None,"signature/slot/time mismatch")
    r,s=client.sol("getTransaction",h,[h,{"encoding":"jsonParsed","maxSupportedTransactionVersion":0,"commitment":"finalized"}],valid)
    def vb(b):
        check(b["blockTime"]==ts and h in b["signatures"],"finalized block membership mismatch")
    b,bs=client.get("getBlockSignatures",str(slot),SOL,lambda u:(u,{"jsonrpc":"2.0","id":1,"method":"getBlock","params":[slot,{"commitment":"finalized","transactionDetails":"signatures","rewards":False,"maxSupportedTransactionVersion":0}]}),vb)
    meta=r["meta"];keys=[a["pubkey"] if isinstance(a,dict) else a for a in r["transaction"]["message"]["accountKeys"]]
    pre,post=meta["preBalances"],meta["postBalances"]
    check(len(keys)==len(pre)==len(post),"account/native balance length mismatch")
    native=[{"account":k,"delta_lamports":str(b-a)} for k,a,b in zip(keys,pre,post) if a!=b]
    def token_balances(which):
        z={}
        for a in meta.get(which) or []:
            idx=a["accountIndex"];check(0<=idx<len(keys),"invalid token index")
            k=(keys[idx],a["mint"]);check(k not in z,"duplicate token balance")
            z[k]=(int(a["uiTokenAmount"]["amount"]),a.get("owner"),a["uiTokenAmount"]["decimals"])
        return z
    before,after=token_balances("preTokenBalances"),token_balances("postTokenBalances")
    deltas=[]
    for k in sorted(set(before)|set(after)):
        x,y=before.get(k),after.get(k)
        if x and y:check(x[2]==y[2],"decimal mismatch")
        q=(y[0] if y else 0)-(x[0] if x else 0)
        if q:deltas.append({"account":k[0],"mint":k[1],"delta_raw":str(q),"owner_before":x[1] if x else None,"owner_after":y[1] if y else None,"decimals":(x or y)[2]})
    instructions=r["transaction"]["message"]["instructions"]
    inner=[j for i in meta.get("innerInstructions") or [] for j in i["instructions"]]
    return {"status":"verified","execution_success":meta["err"] is None,"timestamp":ts,"slot":slot,"block_hash":b["blockhash"],"operation":"solana_balance_deltas","fee_lamports":str(meta["fee"]),"native_deltas":native,"token_deltas":deltas,"program_ids":sorted({i["programId"] for i in instructions+inner if "programId" in i}),"evidence_sha256":[s,bs],"scope":"account deltas, not pairwise transfers or ownership"}
def bitcoin(client,t,h):
    n,ts=expected(t)
    def vt(r):
        st=r["status"];check(r["txid"]==h and st["confirmed"] is True and (st["block_height"],st["block_time"])==(n,ts),"transaction identity/time mismatch")
    r,s=client.rest("btc_transaction",h,BTC,"/tx/"+h,vt)
    bh=r["status"]["block_hash"]
    def vb(b):check((b["id"],b["height"],b["timestamp"])==(bh,n,ts),"block identity mismatch")
    b,bs=client.rest("btc_block",bh,BTC,"/block/"+bh,vb)
    def vp(proof):check(proof["block_height"]==n and merkle_root(h,proof)==b["merkle_root"],"merkle proof mismatch")
    proof,ps=client.rest("btc_merkle_proof",h,BTC,"/tx/"+h+"/merkle-proof",vp)
    inputs=[]
    for v in r["vin"]:
        check(not v.get("is_coinbase") and v.get("prevout") is not None,"missing ordinary prevout")
        p=v["prevout"];inputs.append({"txid":v["txid"],"vout":v["vout"],"scriptpubkey":p["scriptpubkey"],"address":p.get("scriptpubkey_address"),"satoshis":str(p["value"])})
    outputs=[{"vout":i,"scriptpubkey":v["scriptpubkey"],"address":v.get("scriptpubkey_address"),"satoshis":str(v["value"])} for i,v in enumerate(r["vout"])]
    check(sum(int(v["satoshis"]) for v in inputs)-sum(int(v["satoshis"]) for v in outputs)==r["fee"],"UTXO conservation mismatch")
    return {"status":"verified","execution_success":True,"timestamp":ts,"block":n,"block_hash":bh,"operation":"bitcoin_utxo_transaction","inputs":inputs,"outputs":outputs,"fee_satoshis":str(r["fee"]),"evidence_sha256":[s,bs,ps],"scope":"merkle inclusion and UTXO conservation; no change or ownership inference"}
def stellar(client,t,h):
    n,ts=expected(t)
    def vt(r):check(r["hash"]==h and r["ledger"]==n and iso(r["created_at"])==ts,"transaction identity/time mismatch")
    r,s=client.rest("stellar_transaction",h,STELLAR,"/transactions/"+h,vt)
    def vb(b):check(b["sequence"]==n and iso(b["closed_at"])==ts,"ledger identity mismatch")
    b,bs=client.rest("stellar_ledger",str(n),STELLAR,"/ledgers/"+str(n),vb)
    ops=[];refs=[s,bs];cursor="";expected_count=int(r["operation_count"])
    while len(ops)<expected_count:
        def vo(v):check(isinstance(v["_embedded"]["records"],list),"operation page missing")
        a,sh=client.rest("stellar_operations",h+":"+cursor,STELLAR,"/transactions/"+h+"/operations?limit=200&include_failed=true&order=asc"+("&cursor="+cursor if cursor else ""),vo)
        refs.append(sh);page=a["_embedded"]["records"];check(page,"incomplete operation pages")
        check(all(o["transaction_hash"]==h for o in page),"operation identity mismatch")
        ops+=page;new=str(page[-1]["paging_token"]);check(new!=cursor,"cursor loop");cursor=new
    check(len(ops)==expected_count and len({o["id"] for o in ops})==expected_count,"operation count mismatch")
    return {"status":"verified","execution_success":r["successful"],"timestamp":ts,"ledger":n,"operation":"stellar_operations","operation_types":dict(Counter(o["type"] for o in ops)),"evidence_sha256":refs,"scope":"outer operations; Soroban internal movements require event/meta decoding"}
def cardano(client,t,h):
    n,ts=expected(t)
    def vt(v):
        check(isinstance(v,list) and len(v)==1,"transaction response missing")
        r=v[0];check(r["tx_hash"]==h and int(r["block_height"])==n and int(r["tx_timestamp"])==ts,"transaction identity/time mismatch")
    v,s=client.rest("cardano_tx_info",h,CARDANO,"/tx_info",vt,{"_tx_hashes":[h],"_inputs":True,"_metadata":False,"_assets":True,"_withdrawals":True})
    r=v[0];bh=r["block_hash"]
    def vb(v):
        check(len(v)==1 and v[0]["hash"]==bh and int(v[0]["block_height"])==n,"block identity mismatch")
    b,bs=client.rest("cardano_block_info",bh,CARDANO,"/block_info",vb,{"_block_hashes":[bh]})
    check(isinstance(r.get("inputs"),list) and isinstance(r.get("outputs"),list),"UTXO fields missing")
    return {"status":"verified","execution_success":None,"timestamp":ts,"block":n,"block_hash":bh,"operation":"cardano_utxo_observation","inputs":r["inputs"],"outputs":r["outputs"],"evidence_sha256":[s,bs],"scope":"indexed transaction and block; script outcome and multiasset conservation not yet verified"}
def tron(client,t,h):
    n,ts=expected(t)
    def vr(r):check(r["id"]==h and r["blockNumber"]==n and r["blockTimeStamp"]//1000==ts,"solidified receipt identity/time mismatch")
    r,s=client.rest("tron_solidified_receipt",h,TRON,"/walletsolidity/gettransactioninfobyid",vr,{"value":h})
    def vt(r):check(r["txID"]==h and isinstance(r["ret"],list),"solidified tx mismatch")
    tx,ss=client.rest("tron_solidified_tx",h,TRON,"/walletsolidity/gettransactionbyid",vt,{"value":h})
    success=all(v.get("contractRet")=="SUCCESS" for v in tx["ret"]) and r.get("result")!="FAILED"
    return {"status":"verified","execution_success":success,"timestamp":ts,"block":n,"operation":"tron_solidified_transaction","logs":r.get("log",[]),"contract_types":[x["type"] for x in tx["raw_data"]["contract"]],"evidence_sha256":[s,ss],"scope":"solidified transaction and receipt; no ownership attribution"}
def near(client,t,h):
    # Signer and receiver independently corroborated by the transaction
    # explorer; prior reviewed source fixes the amount and timestamp.
    proof=t["receipt"];n=int(proof["block"]);ns=int(proof["timestamp_ns"])
    signer="31ac7a2705a0686ff427b1a52d3ffd1fcfaa4b1f3cb3e83a0f767494e724a540"
    receiver="contract.main.burrow.near"
    def req(method,ident,params,validate):
        return client.get("near_"+method,ident,NEAR,lambda u:(u,{"jsonrpc":"2.0","id":1,"method":method,"params":params}),validate)
    def vt(r):
        tx=r["transaction"];o=r["transaction_outcome"]
        check(tx["hash"]==h and o["id"]==h and tx["signer_id"]==signer and tx["receiver_id"]==receiver,"transaction identity mismatch")
        check(len(tx["actions"])==1 and int(tx["actions"][0]["Transfer"]["deposit"])==int(proof["amount_yocto"]),"transfer amount mismatch")
        check(r.get("final_execution_status") in {"FINAL","EXECUTED"} and "SuccessValue" in r["status"],"transaction execution not successful/final")
        check(all("SuccessValue" in x["outcome"]["status"] or "SuccessReceiptId" in x["outcome"]["status"] for x in r["receipts_outcome"]),"receipt execution failure or unknown")
        check(bool(r["receipts_outcome"]),"missing receipt outcomes")
    r,s=req("tx",h,{"tx_hash":h,"sender_account_id":signer,"wait_until":"FINAL"},vt)
    bh=r["transaction_outcome"]["block_hash"]
    def vb(b):
        z=b["header"];check(z["hash"]==bh and int(z["height"])==n and int(z["timestamp_nanosec"])==ns,"block identity/time mismatch")
    b,bs=req("block",bh,{"block_id":bh},vb)
    # Independently check transaction membership in a chunk from the block.
    refs=[s,bs];matched=[]
    for a in b["chunks"]:
        if a.get("height_included")!=n:continue
        if a.get("shard_id")!=10:continue
        ch=a["chunk_hash"]
        def vc(x):
            check(x["header"]["chunk_hash"]==ch and x["header"]["height_included"]==n,"chunk identity mismatch")
            check(any(tx["hash"]==h and tx["signer_id"]==signer and tx["receiver_id"]==receiver for tx in x["transactions"]),"chunk transaction missing")
        chunk,cs=req("chunk",ch,{"chunk_id":ch},vc);refs.append(cs);matched.append(ch)
    check(len(matched)==1,"transaction chunk not independently matched")
    return {"status":"verified","execution_success":True,"timestamp":ns//10**9,"timestamp_ns":str(ns),"block":n,"block_hash":bh,"operation":"near_native_transfer","signer":signer,"receiver":receiver,"amount_yocto":proof["amount_yocto"],"evidence_sha256":refs,"scope":"archival transaction, final successful receipt outcomes and indexed block/chunk inclusion; not independent consensus replay or ownership"}
HANDLERS={"solana":solana,"bitcoin":bitcoin,"stellar":stellar,"cardano":cardano,"tron":tron,"near":near}
def run_chain(chain,tasks,db):
    start=time.perf_counter();c=connect(db,True);client=Client(c,chain);out=[]
    for t in tasks:
        a={k:t[k] for k in ("id","row","chain","hash","stage")}
        try:a.update(HANDLERS[chain](client,json.loads(t["payload"]),t["hash"]))
        except Exception as e:
            if chain=="solana":
                try:a.update(HANDLERS[chain](client,json.loads(t["payload"]),t["hash"]))
                except Exception as e2:a.update(status="non_evm_evidence_incomplete",error=type(e2).__name__+": "+str(e2)[:500])
            else:a.update(status="non_evm_evidence_incomplete",error=type(e).__name__+": "+str(e)[:500])
        out.append(a)
    c.close();return chain,out,client.raw,{"http":client.http,"errors":dict(client.errors),"seconds":round(time.perf_counter()-start,3)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=connect(a.db);baseline=[tuple(r) for r in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    groups=defaultdict(list)
    for t in c.execute("""SELECT q.*,t.payload FROM task q JOIN tx t USING(row,chain,hash)
        WHERE q.stage='decode_receipt' AND q.state IN ('adapter_pending','non_evm_evidence_incomplete') ORDER BY q.chain,q.row,q.hash"""):
        if t["chain"] in SUPPORTED:groups[t["chain"]].append(dict(t))
    c.close()
    with ThreadPoolExecutor(max_workers=5) as pool:
        fs=[pool.submit(run_chain,ch,ts,a.db) for ch,ts in sorted(groups.items())];results=[f.result() for f in fs]
    c=connect(a.db);out=[];stats={};raw_count=0
    for ch,observations,raw,info in results:
        stats[ch]={**info,"statuses":dict(Counter(x["status"] for x in observations))}
        for method,ident,sha,obj in raw:
            c.execute("INSERT OR IGNORE INTO raw_blob VALUES(?,?)",(sha,encode(obj)))
            c.execute("INSERT OR IGNORE INTO raw_call VALUES(?,?,?,?,?)",(ch,method,ident,sha,"engine-non-evm/"+sha));raw_count+=1
        for x in observations:
            old=c.execute("SELECT payload FROM observation WHERE task_id=?",(x["id"],)).fetchone()
            if old:c.execute("INSERT OR IGNORE INTO observation_history VALUES(?,?,?)",(digest(x["id"]+old["payload"]),x["id"],old["payload"]))
            c.execute("INSERT OR REPLACE INTO observation VALUES(?,?,?)",(x["id"],x["status"],encode(x)))
            c.execute("UPDATE task SET state=? WHERE id=?",(x["status"],x["id"]))
            if x["status"]=="verified":
                c.execute("UPDATE task SET state='verified' WHERE row=? AND chain=? AND hash=? AND stage='acquire_or_review_evidence'",(x["row"],x["chain"],x["hash"]))
            out.append(x)
    assert baseline==[tuple(r) for r in c.execute("SELECT row,chain,hash,status,payload FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    summary={"attempted":len(out),"raw_added":raw_count,"chains":stats,"all_decode_states":dict(Counter(r[0] for r in c.execute("SELECT state FROM task WHERE stage='decode_receipt'"))),"economic_promotions":0,"transactions":len(baseline)}
    dump(a.out/"non-evm-observations.json",out);dump(a.out/"non-evm-summary.json",summary);print("NON_EVM "+encode(summary));print("FAILED "+encode([{k:x.get(k) for k in ("chain","row","hash","error")} for x in out if x["status"]!="verified"]));c.close()
if __name__=="__main__":main()
