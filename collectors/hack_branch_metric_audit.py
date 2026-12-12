"""Audit fixed historical token windows and metric eligibility.

No new address discovery. Exact integer accounting, separate branch vs incident
denominators; gross turnover is not stolen value. Saved evidence, not a fresh
network-wide audit. Times are block timestamps, not precise within-block times.
"""
import csv
import json
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime
from collectors.hack_seed_inventory import R, COHORT, read_csv
from collectors.hack_balance_attribution import TOPIC, log, covers, addr, exact
from collectors.hack_priority_queue import key, csv_write, MOVEMENT
from onchain.rpc import CachedRPC

BASE=R/"final-audit"
ROWS={"pickle":"1226","eminence":"736","popsicle_usdc":"1256","popsicle_usdt":"1256","xtoken_snx":"866","xtoken_bnt":"866","wintermute_3crv":"902","ftx_usdt":"1170","poloniex_usdt":"276","orbit_USDT":"430","orbit_DAI":"430","orbit_USDC":"430","orbit_WBTC":"430","wazirx_shib":"533","kelp_first_receiver":"1204","kelp_second_receiver":"1204","kucoin_usdt":"799","harvest_usdc":"319","harvest_usdt":"319","lendf_imbtc":"269","lendf_wbtc":"269","ronin_first_receiver_eth":"1059"}
# Only expressly reviewed, single-credit branches; no automatic promotion
# of every inflow to stolen money. Kelp second receiver is downstream.
ALLOW_SINGLE={"eminence","pickle","popsicle_usdc","popsicle_usdt","xtoken_snx","xtoken_bnt","orbit_USDT","orbit_DAI","orbit_USDC","orbit_WBTC","wazirx_shib","kelp_first_receiver","kelp_second_receiver"}
def read(p):return json.loads(Path(p).read_text())
def timestamp(v):return int(datetime.fromisoformat(v.replace("Z","+00:00")).timestamp())

def events(w):
    a,b=exact(w["first_block"]),exact(w["last_block"])
    wallet=w["address"].lower();token=w["token"].lower()
    ranges=defaultdict(list);ev={};stamps={}
    for p in w["pages"]:
        ts=p["topics"]
        if not ts or ts[0].lower()!=TOPIC:raise ValueError("unexpected event topic")
        if len(ts)>1 and ts[1] and addr(ts[1])==wallet:direction="out"
        elif len(ts)>2 and ts[2] and addr(ts[2])==wallet:direction="in"
        else:raise ValueError("unscoped page")
        lo,hi=exact(p["first"]),exact(p["last"])
        if not isinstance(p.get("logs"),list):raise ValueError("missing log page")
        ranges[direction].append((lo,hi))
        for v in p["logs"]:
            e=log(v,token)
            if not lo<=e[2]<=hi or (e[3] if direction=="out" else e[4])!=wallet:raise ValueError("event outside query scope")
            if e[:2] in ev and ev[e[:2]]!=e:raise ValueError("conflicting log identity")
            ev[e[:2]]=e
            if isinstance(v,dict) and v.get("blockTimestamp") is not None:
                t=exact(v["blockTimestamp"])
                if e[2] in stamps and stamps[e[2]]!=t:raise ValueError("conflicting block timestamp")
                stamps[e[2]]=t
    if not all(covers(ranges[x],a,b) for x in ("in","out")):raise ValueError("page coverage gap")
    return sorted(ev.values(),key=lambda e:(e[2],e[1],e[0])),stamps

def check_window(rec,w,prior,anchor,rpc):
    name=rec["branch"];row=ROWS[name]
    x={"row":row,"year":int(rec["year"]),"branch":name,"source":rec["evidence"],"balance_status":"unverified","metric_status":"not_eligible","scope":"single_address_token_not_incident","reason":""}
    try:
        a,b=exact(w["first_block"]),exact(w["last_block"]);wallet=w["address"].lower()
        if "token" not in w:
            # Legacy DAI file has no token key; all actual logs must match the
            # independently saved, explicit asset contract in the balance table.
            if name not in {"pickle","eminence"} or not rec["evidence"].endswith("large-hacks-2020-dai-window.json") or rec["asset"].lower()!="0x6b175474e89094c44da98b954eedeac495271d0f":raise ValueError("missing explicit token contract")
            w={**w,"token":rec["asset"].lower()}
        if (a,b)!=(exact(rec["start_block"]),exact(rec["end_block"])) or wallet!=rec["address"].lower() or w["token"].lower()!=rec["asset"].lower():raise ValueError("window identity mismatch")
        seq,stamps=events(w)
        opening,closing=exact(w["balances"][str(a-1)]),exact(w["balances"][str(b)])
        ins=[e for e in seq if e[4]==wallet and e[3]!=wallet and e[5]>0]
        outs=[e for e in seq if e[3]==wallet and e[4]!=wallet and e[5]>0]
        i,o=sum(e[5] for e in ins),sum(e[5] for e in outs)
        if (opening,i,o,closing)!=tuple(exact(rec[k]) for k in ("opening_raw","incoming_raw","outgoing_raw","closing_raw")) or opening+i-o!=closing:raise ValueError("balance or amount mismatch")
        total=opening
        for e in seq:
            if e[3]==e[4]:continue
            total+=e[5] if e[4]==wallet else -e[5]
            if total<0:raise ValueError("negative running balance")
        if total!=closing:raise ValueError("running balance mismatch")
        x.update(balance_status="saved_window_reconciled",opening_raw=str(opening),incoming_raw=str(i),outgoing_raw=str(o),closing_raw=str(closing),incoming_events=len(ins),outgoing_events=len(outs),catalog_event_count_match=(len(ins)==int(rec["incoming_events"]) and len(outs)==int(rec["outgoing_events"])))
        if name not in ALLOW_SINGLE or (len(ins)!=1 and not (name=="eminence" and len(ins)==3)):
            x["reason"]="no_single_reviewed_credit_or_mixed_turnover";return x
        credit=ins[0];h=credit[0]
        t=prior.get((row,"ethereum",h),{})
        roles=t.get("reviewed_roles",[])
        # A specific, positively reviewed credit is required, not simply zero opening.
        if anchor:
            if anchor["receipt_tx"].lower()!=h or exact(anchor["inflow_raw"])!=credit[5]:raise ValueError("reviewed anchor mismatch")
            if t.get("status") not in MOVEMENT:
                x["reason"]="anchor_role_not_in_verified_ledger";return x
        elif not all("initial_debit" in prior.get((row,"ethereum",e[0]),{}).get("reviewed_roles",[]) and prior.get((row,"ethereum",e[0]),{}).get("status") in MOVEMENT for e in ins):
            x["reason"]="no_reviewed_initial_debit";return x
        if any((e[2],e[1])<(ins[-1][2],ins[-1][1]) for e in outs):
            x["reason"]="outflow_precedes_credit";return x
        # No later incoming credit exists, so distinct original funds leaving
        # the scoped address are bounded by the opening unrelated balance.
        q=sum(e[5] for e in ins);cum=0;thresholds={p:(q*p+99)//100 for p in (1,70,80,90,100)}
        thresholds[1]=1
        possible={};guaranteed={}
        for e in outs:
            cum+=e[5]
            hi=min(q,cum);lo=min(q,max(0,cum-opening))
            for p,v in thresholds.items():
                if hi>=v and p not in possible:possible[p]=e[2]
                if lo>=v and p not in guaranteed:guaranteed[p]=e[2]
        # Anchor and threshold blocks read directly, cache shared across windows.
        def bt(n):
            if n in stamps:return stamps[n],"saved_log_block_timestamp"
            return exact(rpc.block(n)["timestamp"]),"rpc_block_timestamp"
        start,kind=bt(credit[2]);end=exact(w["ends_utc"])
        if anchor and start!=timestamp(anchor["receipt_utc"]):raise ValueError("anchor time mismatch")
        if end<start or end-start>259200:raise ValueError("invalid branch observation window")
        x.update(metric_status="branch_only",reason="",anchor_raw=str(q),anchor_hash=h,anchor_credit_count=len(ins),anchor_hashes="|".join(e[0] for e in ins),anchor_block=credit[2],anchor_timestamp=start,anchor_time_evidence=kind,observed_seconds=end-start,distinct_exit_lower_raw=str(min(q,max(0,o-opening))),distinct_exit_upper_raw=str(min(q,o)))
        for p in thresholds:
            label="first" if p==1 else "t"+str(p)
            pb,gb=possible.get(p),guaranteed.get(p)
            if pb is not None:
                pt,kind=bt(pb)
                if not start<=pt<=end:raise ValueError("possible crossing outside window")
                x[label+"_earliest_seconds"]=pt-start
            if gb is not None:
                gt,kind=bt(gb)
                if not start<=gt<=end:raise ValueError("guaranteed crossing outside window")
                x[label+"_latest_seconds"]=gt-start
            x[label+"_status"]="right_censored" if pb is None else "crossing_not_proven" if gb is None else "same_block" if pb==gb==credit[2] else "block_timestamp_exact" if pb==gb else "interval"
        return x
    except Exception as exc:
        x.update(metric_status="not_eligible",reason=type(exc).__name__+": "+str(exc)[:200])
        return x


# Explicitly sourced exploit-proceeds credits, not automatically victim debits.
# The role is corroborated by incident reports; the exact amount and event
# identity must also match a freshly fetched successful canonical receipt.
REVIEWED_CREDITS = {
    "popsicle_usdc": ("0xcd7dae143a4c0223349c16237ce4cd7696b1638d116a72755231ede872ab70fc", "https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2021-08/Popsicle_exp.sol", "exploit_proceeds"),
    "popsicle_usdt": ("0xcd7dae143a4c0223349c16237ce4cd7696b1638d116a72755231ede872ab70fc", "https://blocksec.com/blog/the-analysis-of-the-popsicle-finance-security-incident", "exploit_proceeds"),
    "xtoken_snx": ("0x7cc7d935d895980cdd905b2a134597fb91004b5d551d6db0fb265e3d9840da22", "https://smartcontractshacking.com/hacks/xtoken-minting-hack-2021", "exploit_proceeds"),
    "xtoken_bnt": ("0x7cc7d935d895980cdd905b2a134597fb91004b5d551d6db0fb265e3d9840da22", "https://www.theblock.co/news/regulation/2021-05-12-defi-protocol-xtoken-exploit-attack-104667", "exploit_proceeds"),
    "ftx_usdt": ("0x885235d062281fe6505a964d9824173dd218f485f735e8d5c5f92e865b251a50", "https://www.elliptic.co/insights/477-million-in-unauthorized-transfers-from-ftx/", "initial_credit"),
}
def reviewed_credit_window(x, rec, w, rpc):
    """Calculate only a zero-opening, independently sourced, isolated lot.
    A later inflow ends isolation; it cannot be included in the denominator.
    Preserve old balance checks and do not promote an incident-wide metric.
    """
    name=rec["branch"]
    h,source,role=REVIEWED_CREDITS[name]
    x.update(review_source=source,reviewed_credit_hash=h,reviewed_credit_role=role)
    if x["balance_status"]!="saved_window_reconciled": return x
    try:
        seq,stamps=events(w)
        wallet=w["address"].lower()
        ins=[e for e in seq if e[4]==wallet and e[3]!=wallet and e[5]>0]
        outs=[e for e in seq if e[3]==wallet and e[4]!=wallet and e[5]>0]
        if not ins or ins[0][0]!=h or exact(x["opening_raw"])!=0:raise ValueError("first credit or opening balance mismatch")
        credit=ins[0];q=credit[5];order=lambda e:(e[2],e[1])
        receipt=rpc.receipt(h)
        block=rpc.block(credit[2])
        if receipt["transactionHash"].lower()!=h or exact(receipt["status"])!=1 or exact(receipt["blockNumber"])!=credit[2] or receipt["blockHash"].lower()!=block["hash"].lower():raise ValueError("canonical receipt mismatch")
        matches=[log(v,w["token"].lower()) for v in receipt["logs"] if v.get("address","").lower()==w["token"].lower() and len(v.get("topics",[]))==3 and v["topics"][0].lower()==TOPIC]
        if matches.count(credit)!=1:raise ValueError("exact credit event missing")
        if [e for e in matches if e[4]==wallet and e[3]!=wallet and e[5]>0]!=[credit]:raise ValueError("additional receipt credits")
        if any(order(e)<order(credit) for e in outs):raise ValueError("outflow before credit")
        isolated=[e for e in outs if len(ins)==1 or order(e)<order(ins[1])]
        if sum(e[5] for e in isolated)!=q:raise ValueError("full isolated lot exit not proven")
        start=exact(block["timestamp"])
        end=exact(w["ends_utc"])
        if end<start or end-start>259200:raise ValueError("invalid observation horizon")
        def bt(n):
            t=exact(rpc.block(n)["timestamp"])
            if n in stamps and stamps[n]!=t:raise ValueError("saved timestamp mismatch")
            if not start<=t<=end:raise ValueError("event timestamp outside window")
            return t
        cum=0;crossings={};thresholds={"first":1,**{"t"+str(p):(q*p+99)//100 for p in (70,80,90,100)}}
        for e in isolated:
            cum+=e[5]
            for label,threshold in thresholds.items():
                if cum>=threshold and label not in crossings:crossings[label]=e
        if set(crossings)!=set(thresholds):raise ValueError("missing threshold")
        fields={}
        for label,e in crossings.items():
            t=bt(e[2])-start
            fields.update({label+"_earliest_seconds":t,label+"_latest_seconds":t,label+"_status":"same_block" if e[2]==credit[2] else "block_timestamp_exact"})
        x.update(fields,metric_status="branch_only",reason="",scope="isolated_exploit_proceeds_lot_not_incident",anchor_raw=str(q),anchor_hash=h,anchor_credit_count=1,anchor_hashes=h,anchor_block=credit[2],anchor_timestamp=start,anchor_time_evidence="canonical_rpc_block",observed_seconds=end-start,distinct_exit_lower_raw=str(q),distinct_exit_upper_raw=str(q),reviewed_credit_log_index=credit[1],reviewed_credit_sender=credit[3],reviewed_credit_receiver=credit[4],isolated_outgoing_events=len(isolated),later_credits_excluded=len(ins)-1)
    except Exception as exc:
        x.update(metric_status="not_eligible",reason=type(exc).__name__+": "+str(exc)[:200])
    return x


def kucoin_lot(x,w,rpc):
    """Two corroborated credits on a downstream address, not total theft.
    An incomplete exit is right-censored, not a missing or zero duration."""
    if x["balance_status"]!="saved_window_reconciled": return x
    source="https://www.chainalysis.com/blog/kucoin-hack-2020-defi-uniswap/"
    expected=["0xed4fbf571edbd1e51066148b29220e14163c69e20be72a1b26cd8bd51685b784","0xc6eb6440d4f2c8b649ee7e647e90ea3a354e0bb300540c95d2464553f6b6cff8"]
    try:
        seq,stamps=events(w);wallet=w["address"].lower()
        ins=[e for e in seq if e[4]==wallet and e[3]!=wallet and e[5]>0]
        outs=[e for e in seq if e[3]==wallet and e[4]!=wallet and e[5]>0]
        if exact(x["opening_raw"])!=0 or [e[0] for e in ins]!=expected or [e[5] for e in ins]!=[1000000,50000000000] or len({e[3] for e in ins})!=1:raise ValueError("unexpected credit set")
        if any((e[2],e[1])<=(ins[-1][2],ins[-1][1]) for e in outs):raise ValueError("interleaved credit and debit")
        stamps={}
        for e in ins+outs:
            receipt=rpc.receipt(e[0]);block=rpc.block(e[2])
            if receipt["transactionHash"].lower()!=e[0] or exact(receipt["status"])!=1 or exact(receipt["blockNumber"])!=e[2] or receipt["blockHash"].lower()!=block["hash"].lower():raise ValueError("canonical receipt mismatch")
            matches=[log(v,w["token"].lower()) for v in receipt["logs"] if v.get("address","").lower()==w["token"].lower() and len(v.get("topics",[]))==3 and v["topics"][0].lower()==TOPIC]
            if matches.count(e)!=1:raise ValueError("receipt event mismatch")
            stamps[e[2]]=exact(block["timestamp"])
        start=stamps[ins[0][2]];end=exact(w["ends_utc"])
        if not 0<=end-start<=259200:raise ValueError("invalid horizon")
        q=sum(e[5] for e in ins);cum=0;crossings={}
        thresholds={"first":1,**{"t"+str(p):(q*p+99)//100 for p in (70,80,90,100)}}
        for e in outs:
            t=stamps[e[2]]-start
            if not 0<=t<=end-start:raise ValueError("event outside horizon")
            cum+=e[5]
            for label,threshold in thresholds.items():
                if cum>=threshold and label not in crossings:crossings[label]=t
        fields={}
        for label in thresholds:
            if label in crossings:
                t=crossings[label]
                fields.update({label+"_earliest_seconds":t,label+"_latest_seconds":t,label+"_status":"block_timestamp_exact"})
            else:fields[label+"_status"]="right_censored"
        x.update(fields,metric_status="branch_only",reason="",scope="downstream_address_token_lot_not_incident",review_source=source,reviewed_credit_role="downstream_transfer",anchor_raw=str(q),anchor_hash=ins[0][0],anchor_credit_count=len(ins),anchor_hashes="|".join(expected),anchor_block=ins[0][2],anchor_timestamp=start,anchor_time_evidence="canonical_rpc_block",observed_seconds=end-start,distinct_exit_lower_raw=str(cum),distinct_exit_upper_raw=str(cum))
    except Exception as exc:
        x.update(metric_status="not_eligible",reason=type(exc).__name__+": "+str(exc)[:200])
    return x

def main():
    out=Path("output/branch-metric-audit");out.mkdir(parents=True,exist_ok=True)
    d=read("input/prior/result.json")
    prior={key(t):t for t in d["transactions"]}
    assert len(prior)==499
    cohort={r["snapshot_row"]:r for r in read_csv(COHORT)}
    recs=read_csv(BASE/"reconciled-72h-balances.csv")
    anchors={r["branch"]:r for r in read_csv(BASE/"verified-token-branches.csv")}
    rpc=CachedRPC(["https://gateway.tenderly.co/public/mainnet","https://ethereum-rpc.publicnode.com","https://eth.drpc.org"],1,out/"raw",timeout=5)
    results=[]
    cache={}
    for rec in recs:
        name=rec["branch"]
        if rec["asset"]=="ETH":
            # Native accounting cannot be proven by ERC20 logs.
            raw=read(R/rec["evidence"])
            m=raw["main"]
            op,i,o,f,c=[exact(rec[k]) for k in ("opening_raw","incoming_raw","outgoing_raw","fee_raw","closing_raw")]
            ok=op+i-o-f==c and (op,i,o,f,c)==tuple(exact(m[k]) for k in ("eth_start_wei","eth_in_wei","eth_out_wei","fees_wei","eth_end_wei")) and exact(m["balance_residual_wei"])==0
            results.append({"row":ROWS[name],"year":int(rec["year"]),"branch":name,"source":rec["evidence"],"balance_status":"saved_native_accounting_reconciled" if ok else "unverified","metric_status":"not_eligible","reason":"native_trace_coverage_and_provenance_not_rechecked","scope":"single_address_native_not_incident"})
            continue
        file=rec["evidence"]
        if file not in cache:cache[file]=read(R/file)
        v=cache[file]
        ws=v if isinstance(v,list) else v.get("windows",[v.get("window")])
        w=next(w for w in ws if w and w["name"]==name)
        x=check_window(rec,w,prior,anchors.get(name),rpc)
        if name in REVIEWED_CREDITS:
            x=reviewed_credit_window(x,rec,w,rpc)
        if name=="kucoin_usdt":
            x=kucoin_lot(x,w,rpc)
        if name=="wintermute_3crv":
            x.update(reason="derived_liquidity_position_not_original_stolen_value",scope="derived_asset_separate_accounting")
        if name in {"lendf_imbtc","lendf_wbtc","harvest_usdc","harvest_usdt"}:
            x.update(reason="recirculating_or_mixed_funds_require_net_source_reconstruction")
        if name=="poloniex_usdt":
            x.update(reason="opening_balance_provenance_missing_left_truncated")
        results.append(x)
    # Separate audit of group arithmetic, not a fresh completeness claim.
    rr=read_csv(BASE/"ronin-eth-group-72h.csv")[0]
    group_ok=exact(rr["opening_wei"])+exact(rr["theft_eth_wei"])+exact(rr["swap_proceeds_wei"])-exact(rr["external_outgoing_wei"])-exact(rr["fees_wei"])==exact(rr["closing_wei"])
    eligible=[r for r in results if r["metric_status"]=="branch_only"]
    summary={"cohort":len(cohort),"transactions":len(prior),"windows_audited":len(results),"balance_status":dict(Counter(r["balance_status"] for r in results)),"branch_metric_windows":len(eligible),"branch_metric_incidents":len({r["row"] for r in eligible}),"branch_t80_status":dict(Counter(r["t80_status"] for r in eligible)),"branch_first_status":dict(Counter(r["first_status"] for r in eligible)),"event_count_discrepancies":sum(r.get("catalog_event_count_match") is False for r in results),"ronin_group_arithmetic_reconciled":group_ok,"complete_tool_classified_routes":0,"incident_wide_metric_eligible":0}
    fields=list(dict.fromkeys(k for r in results for k in r))
    csv_write(out/"branch-metrics.csv",results,fields)
    csv_write(out/"eligible-branch-metrics.csv",eligible,fields)
    report={**d,"branch_metric_audit":{"summary":summary,"windows":results,"ronin_group_arithmetic_only":group_ok}}
    (out/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("AUDIT_SUMMARY "+json.dumps(summary))
    print("WINDOW_STATUS "+json.dumps([{k:r.get(k) for k in ("branch","balance_status","metric_status","reason","t80_status","catalog_event_count_match")} for r in results]))
if __name__=="__main__":main()
