"""Incremental historical-evidence queue and fixed-source verifier.

A stable (catalog row, chain, transaction id) key separates observations from
economic attribution. Existing successful receipts are not fetched again merely
because a workflow is rerun. New public-source identifiers enter a distinct
candidate ledger. Disputed incident scope cannot be resolved by receipt status.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from collectors.hack_seed_inventory import R, COHORT, read_csv
from collectors.hack_balance_attribution import TOPIC
from onchain.rpc import CachedRPC

EVM = {"ethereum", "bsc", "polygon", "arbitrum", "optimism", "base", "avalanche", "fantom", "blast", "cronos", "mantle", "kaia"}
MOVEMENT = {"reviewed_movement", "branch_movement_bound_verified"}
CLOSED = MOVEMENT | {"reviewed_separate_role", "reviewed_nonmovement"}
ETH = ["https://gateway.tenderly.co/public/mainnet", "https://ethereum-rpc.publicnode.com", "https://eth.drpc.org"]
SOL = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com", "https://rpc.ankr.com/solana"]

def key(t):
    chain = t["chain"].lower()
    h = str(t.get("transaction_id") or t["hash"])
    if chain in EVM:
        h = "0x" + h.lower().removeprefix("0x")
    elif chain in {"bitcoin", "tron", "stellar", "cardano"}:
        h = h.lower().removeprefix("0x")
    return (str(t["row"]), chain, h)

def read(p):
    return json.loads(Path(p).read_text())

def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def csv_write(p, data, fields):
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(data)

def classify_queue(t):
    """Diagnostic, not a new economic role."""
    receipt = t.get("receipt") or {}
    evidence = t.get("evidence") or []
    extra = t.get("additional_review") or []
    text = json.dumps([evidence, extra, receipt.get("reported_role"), t.get("all_evidence_roles")], ensure_ascii=False).lower()
    if "escrow_debit_recipient_role_open" in text:
        return "recipient_role_unresolved", 2
    if any(word in text for word in ("provenance", "source_linked", "source_reported_native")):
        return "asset_provenance_or_native_trace", 1
    if any(word in text for word in ("preparation", "candidate_unresolved", "reported_nonwithdrawal", "copycat", "arbitrage")):
        return "economic_role_conflict_or_candidate", 1
    if evidence or extra:
        return "new_case_specific_evidence_required", 1
    if receipt.get("source") or receipt.get("reported_role"):
        return "source_link_requires_event_reconciliation", 1
    return "no_case_specific_role_evidence", 3

def make_queue(rows, cohort):
    out = []
    for t in rows.values():
        if t["status"] not in {"role_unresolved", "source_role_only", "conflicting_review"}:
            continue
        reason, priority = classify_queue(t)
        out.append({"row":str(t["row"]), "year":t["year"], "name":cohort[str(t["row"])]["name"],
                    "chain":t["chain"], "transaction_id":t["transaction_id"], "status":t["status"],
                    "reason":reason, "priority":priority})
    return sorted(out, key=lambda t:(t["priority"], t["year"], int(t["row"]), t["chain"], t["transaction_id"]))

def new_jobs(rows, seeds):
    # No repeated fetch of existing receipt-ledger keys. Cross-incident
    # collisions are held before querying. Source candidates deduplicate by key.
    unique = {}
    held = []
    owner = defaultdict(set)
    for k in rows:
        owner[k[1:]].add(k[0])
    for t in seeds:
        k = key(t)
        if k in rows:
            continue
        if owner[k[1:]] - {k[0]}:
            held.append({"row":k[0], "chain":k[1], "transaction_id":k[2], "reason":"cross_incident_collision"})
            continue
        if k in unique:
            if unique[k] != t:
                held.append({"row":k[0], "chain":k[1], "transaction_id":k[2], "reason":"conflicting_seed_metadata"})
                unique[k] = None
            continue
        unique[k] = t
    return [v for v in unique.values() if v], held

def rpc_json(endpoint, method, params):
    request = Request(endpoint, data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),
                      headers={"Content-Type":"application/json","User-Agent":"historical-research/1.0"})
    with urlopen(request, timeout=10) as response:
        obj=json.load(response)
    if obj.get("error") or obj.get("result") is None:
        raise ValueError(str(obj.get("error") or "null result")[:200])
    return obj["result"]

def verify_eth(s, out):
    _,_,h = key(s)
    rpc=CachedRPC(ETH,1,out/"raw"/"ethereum",timeout=8)
    r=rpc.receipt(h)
    block=int(r["blockNumber"],16)
    b=rpc.block(block)
    if r["transactionHash"].lower()!=h or int(r["status"],16)!=1 or b["hash"].lower()!=r["blockHash"].lower():
        raise ValueError("receipt or block mismatch")
    ts=int(b["timestamp"],16)
    day=datetime.fromtimestamp(ts,timezone.utc).date().isoformat()
    if day!=s["expected_date"]:
        raise ValueError("unexpected UTC date "+day)
    transfers=[]
    for x in r["logs"]:
        if len(x["topics"])!=3 or x["topics"][0].lower()!=TOPIC or x.get("removed"):
            continue
        amount=int(x["data"],16)
        if amount>0:
            transfers.append({"token":x["address"].lower(),"from":"0x"+x["topics"][1][-40:].lower(),
                              "to":"0x"+x["topics"][2][-40:].lower(),"amount_raw":str(amount),"log_index":int(x["logIndex"],16)})
    # Verify exactly the reported transfer quantity, not a wallet balance or
    # dollar valuation. The common token and totals are checked across the batch.
    if "expected_tokens" in s:
        q=int(s["expected_tokens"])
        matches=[x for x in transfers if q>0 and int(x["amount_raw"])==q*10**18]
        if len(matches)!=1:
            raise ValueError("reported amount not uniquely present in receipt")
        event=matches[0]
    else:
        event=None
    return {"status":"verified","block":block,"timestamp":ts,"event":event,"transfer_events":len(transfers)}

def verify_solana(s,out):
    _,_,h=key(s)
    errors=[]
    for endpoint in SOL:
        try:
            r=rpc_json(endpoint,"getTransaction",[h,{"encoding":"jsonParsed","maxSupportedTransactionVersion":0,"commitment":"finalized"}])
            tx=r["transaction"];meta=r["meta"]
            if h not in tx["signatures"] or meta["err"] is not None:
                raise ValueError("signature or execution mismatch")
            ts=r["blockTime"]
            # Report date in Korea can be previous UTC date.
            if datetime.fromtimestamp(ts,timezone.utc).date().isoformat() not in s["expected_dates"]:
                raise ValueError("date mismatch")
            def balances(which):
                result=defaultdict(int)
                for t in meta.get(which) or []:
                    owner=t.get("owner")
                    if owner:
                        result[(owner,t["mint"])]+=int(t["uiTokenAmount"]["amount"])
                return result
            pre,post=balances("preTokenBalances"),balances("postTokenBalances")
            sender,receiver=s["expected_sender"],s["expected_receiver"]
            mints={m for a,m in set(pre)|set(post)}
            token_matches=[]
            for mint in sorted(mints):
                delta_s=post[(sender,mint)]-pre[(sender,mint)]
                delta_r=post[(receiver,mint)]-pre[(receiver,mint)]
                if delta_s<0 and delta_r>0:
                    token_matches.append({"mint":mint,"source_debit_raw":str(-delta_s),"recipient_credit_raw":str(delta_r)})
            native=None
            accounts=[a.get("pubkey") if isinstance(a,dict) else a for a in tx["message"]["accountKeys"]]
            if sender in accounts and receiver in accounts:
                si,ri=accounts.index(sender),accounts.index(receiver)
                a=int(meta["postBalances"][si])-int(meta["preBalances"][si])
                b=int(meta["postBalances"][ri])-int(meta["preBalances"][ri])
                if a<0 and b>0:
                    native={"source_net_debit_lamports":str(-a),"recipient_net_credit_lamports":str(b)}
            # Balance deltas corroborate an observed movement, not ownership
            # of a wallet or proof that the whole delta is stolen property.
            p=out/"raw"/"solana"/(h+".json")
            write(p,{"provider":endpoint,"result":r})
            return {"status":"verified","slot":r["slot"],"timestamp":ts,"provider":endpoint,
                    "directional_balance_match":bool(token_matches or native),"token_balance_matches":token_matches,"native_balance_match":native}
        except Exception as exc:
            errors.append(type(exc).__name__+": "+str(exc)[:150])
    return {"status":"unresolved","errors":errors}

def verify(s,out):
    try:
        if s["chain"]=="ethereum":return verify_eth(s,out)
        if s["chain"]=="solana":return verify_solana(s,out)
        return {"status":"adapter_pending"}
    except Exception as exc:
        return {"status":"unresolved","error":type(exc).__name__+": "+str(exc)[:200]}

def self_test():
    a={"row":"1","chain":"ethereum","transaction_id":"0xAB"}
    b={"row":"1","chain":"ethereum","transaction_id":"ab"}
    assert key(a)==key(b)
    assert key({"row":"1","chain":"solana","transaction_id":"Ab"})!=key({"row":"1","chain":"solana","transaction_id":"ab"})
    assert new_jobs({key(a):a},[b])[0]==[]
    c={**a,"row":"2"}
    assert new_jobs({key(a):a},[c])[1][0]["reason"]=="cross_incident_collision"
    assert len(new_jobs({},[a,a])[0])==1
    assert not new_jobs({},[a,{**a,"source":"conflict"}])[0]
    assert classify_queue({"receipt":{},"status":"role_unresolved"})[0]=="no_case_specific_role_evidence"
    print("7 self-tests passed")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--prior",type=Path)
    ap.add_argument("--seeds",type=Path)
    ap.add_argument("--out",type=Path,default=Path("output/priority-queue"))
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    if args.self_test:
        self_test()
        if not args.prior:return
    assert args.prior and args.seeds
    prior=read(args.prior)
    seeds=read(args.seeds)
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    cohort={r["snapshot_row"]:r for r in read_csv(COHORT)}
    rows={key(t):t for t in prior["transactions"]}
    assert len(rows)==len(prior["transactions"])
    assert all(k[0] in cohort for k in rows)
    missing=set(prior["remaining_rows"])
    no_candidate=set(prior["remaining_without_any_candidate"])
    initial_queue=make_queue(rows,cohort)
    jobs,held=new_jobs(rows,seeds["transactions"])
    results=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(lambda s:verify(s,out),jobs))
    changes=Counter()
    verified_by_row=defaultdict(list)
    for s,c in zip(jobs,results):
        if c["status"]!="verified":continue
        k=key(s)
        verified_by_row[k[0]].append((s,c))
        missing.discard(k[0])
        rr=cohort[k[0]]
        # Explicitly keep disputed case scope and source-only economic roles
        # separate from verified incident movements.
        status="source_role_only"
        role="scope_disputed_observed_transfer" if k[0]=="305" else "source_reported_debit_role_open"
        rows[k]={"row":k[0],"year":int(rr["year"]),"name":rr["name"],"chain":k[1],"transaction_id":k[2],
                 "status":status,"reviewed_roles":[role],"receipt":c,
                 "additional_review":[{"role":role,"source":s["source"],"reported_role":s["reported_role"]}]}
        changes["new_verified_records"]+=1
    source_rows={str(s["row"]) for s in seeds["transactions"]}
    no_candidate.difference_update(source_rows)
    # Verify the total across the eight reported UPCX operations only if all
    # receipt event amounts and token identity match. No double-counted loss.
    up=verified_by_row["305"]
    upcx={"scope":"disputed incident inclusion; repeated stages are not additive loss","complete_receipt_set":len(up)==8}
    if len(up)==8:
        tokens={c["event"]["token"] for s,c in up}
        totals=Counter()
        for s,c in up:totals[s["stage"]]+=int(c["event"]["amount_raw"])
        upcx.update(common_token=len(tokens)==1,stage_totals_raw={k:str(v) for k,v in totals.items()},
                    equal_stage_totals=len(set(totals.values()))==1)
    queue=make_queue(rows,cohort)
    counts=Counter(t["status"] for t in rows.values())
    queue_counts=Counter(t["reason"] for t in queue)
    # Separate incident-level coverage from transaction-level record counts.
    byrow=defaultdict(list)
    for t in rows.values():byrow[str(t["row"])].append(t)
    incident_coverage=[]
    for row,r in cohort.items():
        tx=byrow[row]
        incident_coverage.append({"row":row,"year":int(r["year"]),"name":r["name"],
            "records":len(tx),"movement_records":sum(t["status"] in MOVEMENT for t in tx),
            "role_unresolved":sum(t["status"]=="role_unresolved" for t in tx),
            "source_role_only":sum(t["status"]=="source_role_only" for t in tx),
            "candidate_present":row not in no_candidate,"prior_missing_identifier":row in missing})
    annual=[]
    for year in sorted({r["year"] for r in incident_coverage}):
        rr=[r for r in incident_coverage if r["year"]==year]
        annual.append({"year":year,"cohort":len(rr),"candidate_coverage":sum(r["candidate_present"] for r in rr),
                       "receipt_coverage":sum(r["records"]>0 for r in rr),"movement_incidents":sum(r["movement_records"]>0 for r in rr),
                       "unresolved_records":sum(r["role_unresolved"] for r in rr)})
    summary={"cohort":len(cohort),"transactions":len(rows),"statuses":dict(counts),"changes":dict(changes),
             "movement_records":sum(counts[x] for x in MOVEMENT),"movement_incidents":len({k[0] for k,t in rows.items() if t["status"] in MOVEMENT}),
             "previous_unresolved_queue":len(initial_queue),"new_review_queue":len(queue),"queue_reasons":dict(queue_counts),
             "new_source_checks":dict(Counter(c["status"] for c in results)),"source_rows_with_verified_records":len(verified_by_row),
             "solana_directional_checks":sum(bool(c.get("directional_balance_match")) for s,c in verified_by_row["1242"]),
             "missing_identifiers":len(missing),"missing_candidates":len(no_candidate),
             "skipped_existing_or_duplicate":len(seeds["transactions"])-len(jobs)-len(held),"collisions_held":len(held),
             "complete_tool_classified_routes":0}
    report={**prior,"summary":summary,"transactions":list(rows.values()),"remaining_rows":sorted(missing),
            "remaining_without_any_candidate":sorted(no_candidate),
            "source_candidates":prior.get("source_candidates",[])+seeds["transactions"],
            "new_source_checks":[{**s,"check":c} for s,c in zip(jobs,results)],
            "scope_review":seeds["scope_review"],"upcx_reconciliation":upcx,"queue":queue,"annual_coverage":annual,
            "input_sha256":hashlib.sha256(args.prior.read_bytes()).hexdigest()}
    write(out/"result.json",report)
    csv_write(out/"priority-queue.csv",queue,["priority","reason","row","year","name","chain","transaction_id","status"])
    csv_write(out/"incident-coverage.csv",incident_coverage,["row","year","name","records","movement_records","role_unresolved","source_role_only","candidate_present","prior_missing_identifier"])
    csv_write(out/"annual-coverage.csv",annual,["year","cohort","candidate_coverage","receipt_coverage","movement_incidents","unresolved_records"])
    csv_write(out/"transactions.csv",[{**t,"reviewed_roles":"|".join(t.get("reviewed_roles",[]))} for t in rows.values()],["row","year","name","chain","transaction_id","status","reviewed_roles"])
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    print("UPCX "+json.dumps(upcx))
    print("ANNUAL "+json.dumps(annual))
    print("TOP_UNRESOLVED "+json.dumps(Counter((t["row"]+":"+t["name"]) for t in queue).most_common(12),ensure_ascii=False))

if __name__=="__main__":
    main()
