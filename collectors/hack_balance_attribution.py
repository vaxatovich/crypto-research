"""Reconcile saved historical address/token windows against the frozen attribution ledger.

This is an offline evidence quality audit. It does not query current wallet state,
discover new recipients, infer ownership, or calculate incident-wide laundering metrics.
Only documented incident branches, exact integer arithmetic and complete saved windows
are eligible. No USD amounts or totals across different assets/hops are aggregated.
"""
import csv,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_seed_inventory import R,read_csv

OUT=Path("output/hack-balance-audit")
BASE=R/"synthesis-dec07"
AUDIT=R/"final-audit"
TOPIC="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
# These windows are expressly reviewed as incident-related in the named
# historical case dossiers. Only the documented token and address are in scope.
WINDOWS={
"pickle":("1226","large-hacks-2020-routes.md"),
"eminence":("736","large-hacks-2020-routes.md"),
"popsicle_usdc":("1256","large-hacks-2021-followup.md"),
"popsicle_usdt":("1256","large-hacks-2021-followup.md"),
"xtoken_snx":("866","large-hacks-2021-followup.md"),
"xtoken_bnt":("866","large-hacks-2021-followup.md"),
"ftx_usdt":("1170","large-hacks-2022-followup.md"),
"orbit_USDT":("430","large-hacks-2023-scope-review.md"),
"orbit_DAI":("430","large-hacks-2023-scope-review.md"),
"orbit_USDC":("430","large-hacks-2023-scope-review.md"),
"orbit_WBTC":("430","large-hacks-2023-scope-review.md"),
"wazirx_shib":("533","large-hacks-2024-scope-review.md"),
"kelp_first_receiver":("1204","../final-audit/README.md"),
"kelp_second_receiver":("1204","../final-audit/README.md"),
}
FILES=["large-hacks-2020-dai-window.json","large-hacks-2021-token-windows.json",
"large-hacks-2022-token-windows.json","large-hacks-2023-orbit-windows.json",
"large-hacks-2024-wazirx-window.json","../final-audit/final-evidence/final-kelp-windows.json"]
def read(p):return json.loads(Path(p).read_text())
def exact(x):
    if isinstance(x,bool) or not isinstance(x,(str,int)):raise ValueError("non-exact integer")
    return int(x,16) if isinstance(x,str) and x.startswith("0x") else int(x)
def addr(s):return "0x"+s.lower().removeprefix("0x")[-40:]
def log(v,token):
    if isinstance(v,list):
        if len(v)!=6:raise ValueError("unsupported compact log format")
        h,i,b,f,t,a=v
        return (h.lower(),exact(i),exact(b),addr(f),addr(t),exact(a))
    if v.get("removed") or v.get("address","").lower()!=token or len(v.get("topics",[]))!=3 or v["topics"][0].lower()!=TOPIC:
        raise ValueError("unexpected log token/topic")
    return (v["transactionHash"].lower(),exact(v["logIndex"]),exact(v["blockNumber"]),addr(v["topics"][1]),addr(v["topics"][2]),exact(v["data"]))
def covers(ranges,a,b):
    cursor=a
    for x,y in sorted(ranges):
        if x>cursor:return False
        cursor=max(cursor,y+1)
    return cursor>b
def audit(w,rec,prior,review,src,branch_anchors):
    name=w["name"];row=WINDOWS[name][0];wallet=w["address"].lower();token=rec["asset"].lower()
    result={"row":row,"window":name,"source":src,"review":review,"status":"unreconciled","reason":"","matched_events":[]}
    try:
        a,b=exact(w["first_block"]),exact(w["last_block"])
        if (a,b)!=(exact(rec["start_block"]),exact(rec["end_block"])):raise ValueError("window boundary mismatch")
        if wallet!=rec["address"].lower() or w.get("token",token).lower()!=token:raise ValueError("window identity mismatch")
        opening=exact(w["balances"][str(a-1)]);closing=exact(w["balances"][str(b)])
        if opening!=exact(rec["opening_raw"]) or closing!=exact(rec["closing_raw"]):raise ValueError("saved boundary mismatch")
        ranges=defaultdict(list);events={}
        for p in w["pages"]:
            if not isinstance(p.get("logs"),list):raise ValueError("missing page data")
            topics=p.get("topics",[])
            if not topics or topics[0].lower()!=TOPIC:raise ValueError("unexpected page filter")
            direction="out" if len(topics)>=2 and topics[1] and addr(topics[1])==wallet else "in" if len(topics)>=3 and topics[2] and addr(topics[2])==wallet else None
            if direction is None:raise ValueError("page not scoped to wallet")
            first,last=exact(p["first"]),exact(p["last"])
            ranges[direction].append((first,last))
            for v in p["logs"]:
                e=log(v,token);k=e[:2]
                if not first<=e[2]<=last or (e[3] if direction=="out" else e[4])!=wallet:raise ValueError("log outside page scope")
                if e[5]<0:raise ValueError("negative log")
                if k in events and events[k]!=e:raise ValueError("conflicting duplicate")
                events[k]=e
        if not all(covers(ranges[d],a,b) for d in ("in","out")):raise ValueError("gap in page coverage")
        seq=sorted(events.values(),key=lambda x:(x[2],x[1],x[0]))
        ins=[e for e in seq if e[4]==wallet and e[3]!=wallet and e[5]>0]
        outs=[e for e in seq if e[3]==wallet and e[4]!=wallet and e[5]>0]
        i=sum(e[5] for e in ins);o=sum(e[5] for e in outs)
        if (i,o)!=(exact(rec["incoming_raw"]),exact(rec["outgoing_raw"])) or opening+i-o!=closing:raise ValueError("log totals do not reconcile to balance")
        result.update(status="reconciled",incoming_events=len(ins),outgoing_events=len(outs))
        # For a reviewed single-funded branch, only the exact anchor in the
        # branch table, or the sole credit in a zero-opening reviewed window,
        # can be tagged. Other incoming balances stay unclassified.
        anchor=branch_anchors.get(name)
        known=set()
        if anchor:
            if sum(e[5] for e in ins if e[0]==anchor["receipt_tx"].lower())!=exact(anchor["inflow_raw"]):
                raise ValueError("branch credit amount does not match reviewed anchor")
            known={anchor["receipt_tx"].lower()}
        elif name=="ftx_usdt":
            known={e[0] for e in ins if e[5]==26169500000000 and prior.get((row,"ethereum",e[0]),{}).get("reviewed_roles",[]).count("initial_debit")}
        elif name=="eminence":
            known={e[0] for e in ins if "initial_debit" in prior.get((row,"ethereum",e[0]),{}).get("reviewed_roles",[])}
        elif opening==0 and len(ins)==1:
            known={ins[0][0]}
        if not known:
            result["reason"]="reconciled_but_no_exact_documented_credit";return result
        # Minimum proven contribution, without assuming FIFO or wallet ownership.
        # Compute each event's lower bound using the maximum possible unknown
        # balance before it. For the next event, the minimum remaining known
        # balance assumes this outgoing could have consumed known funds first.
        # Do not sum overlapping marginal lower bounds as a distinct route total.
        total=opening;minimum=0;staged=[]
        for e in seq:
            h,idx,_,f,t,q=e
            if not q or f==t:continue
            if t==wallet:
                total+=q
                if h in known:minimum+=q
            elif f==wallet:
                if q>total:raise ValueError("negative running balance")
                guaranteed=max(0,q-(total-minimum))
                minimum=max(0,minimum-q);total-=q
                if guaranteed>0:
                    staged.append({"transaction_id":h,"log_index":idx,"scope":"documented_token_branch","proof":"positive_lower_bound_from_reconciled_window","token":token,"sender":f,"recipient":t,"amount_raw":str(q),"block":e[2],"guaranteed_raw":str(guaranteed),"prior_receipt_record":(row,"ethereum",h) in prior,"role":"post_event_transfer","fully_attributable_event":guaranteed==q})
        if total!=closing:raise ValueError("running balance mismatch")
        result["matched_events"]=staged
        result["status"]="reconciled_with_provenance_bound"
        return result
    except (KeyError,ValueError,TypeError,IndexError) as e:
        result.update(status="unreconciled",reason=str(e),matched_events=[]);return result
def main():
    d=read("input/attribution/attribution.json")
    coverage=read("input/coverage/coverage.json")
    v3=read("input/v3/result.json")
    txs=d["transactions"]
    prior={(str(t["row"]),t["chain"],t["transaction_id"].lower() if t["chain"]!="solana" else t["transaction_id"]):t for t in txs}
    assert len(prior)==len(txs)==396
    missing={str(r["row"]) for r in d["missing_identifiers"]}
    for r in v3["entries"]:
        assert r["row"] in missing
        missing.remove(r["row"])
        for t in r.get("validation",[]):
            if t.get("verification") not in ("confirmed_successful_receipt","confirmed_transaction") or t.get("existing_incident_rows"):continue
            k=(r["row"],t["chain"],t["transaction_id"].lower() if t["chain"]!="solana" else t["transaction_id"])
            if k not in prior:
                prior[k]={"row":r["row"],"year":next(x["year"] for x in coverage["incidents"] if x["row"]==r["row"]),"name":r["name"],"chain":t["chain"],"transaction_id":t["transaction_id"],"status":"role_unresolved","reviewed_roles":[],"all_evidence_roles":[],"evidence":[],"receipt":t}
    assert len(prior)==397
    ledger={r["branch"]:r for r in read_csv(AUDIT/"reconciled-72h-balances.csv")}
    anchors={r["branch"]:r for r in read_csv(AUDIT/"verified-token-branches.csv")}
    audits=[]
    for f in FILES:
        d2=read(BASE/f)
        ws=d2 if isinstance(d2,list) else d2.get("windows",[])
        for w in ws:
            name=w["name"]
            if name not in WINDOWS:continue
            audits.append(audit(w,ledger[name],prior,WINDOWS[name][1],f,anchors))
    upgrades=set();outside=set();matches=set()
    for a in audits:
        if a["status"]!="reconciled_with_provenance_bound":continue
        for e in a["matched_events"]:
            k=(a["row"],"ethereum",e["transaction_id"])
            if k not in prior:outside.add(k);continue
            matches.add(k)
            t=prior[k]
            if t["status"]=="role_unresolved":
                # Returns are not relabelled as adversarial transfers.
                # An outgoing transfer proves movement only, not purpose.
                t["status"]="branch_movement_bound_verified"
                t["reviewed_roles"]=["post_event_transfer"]
                upgrades.add(k)
            t.setdefault("balance_audit",[]).append({"window":a["window"],"source":a["source"],"log_index":e["log_index"],"proof":e["proof"],"fully_attributable_event":e["fully_attributable_event"]})
    counts=Counter(t["status"] for t in prior.values())
    total={"records":len(prior),"missing_identifiers":len(missing),"window_status":dict(Counter(a["status"] for a in audits)),"windows_audited":len(audits),"matched_existing_receipts":len(matches),"new_role_attributions":len(upgrades),"new_attributed_incidents":len({k[0] for k in upgrades}),"additional_saved_log_transactions_not_in_receipt_ledger":len(outside),"statuses":dict(counts)}
    assert sum(counts.values())==len(prior)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"result.json").write_text(json.dumps({"summary":total,"windows":audits,"transactions":list(prior.values()),"missing_identifiers":sorted(missing),"note":"A positive contribution proves movement of some documented branch assets, not destination ownership, purpose, full transaction value, or full incident coverage."},ensure_ascii=False,indent=2))
    print(json.dumps(total,indent=2))
    print("WINDOWS "+json.dumps([{k:a[k] for k in ("window","status","reason")} for a in audits]))
if __name__=="__main__":main()
