"""Join historical, reviewed economic-role evidence to the pinned receipt ledger.

No automatic attribution from address labels, protocol signatures or proximity.
A transaction can contain several roles; no incident-wide completeness inferred.
"""
import csv,json,re
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_seed_inventory import R,read_csv
OUT=Path("output/hack-attribution")
BASE=R/"synthesis-dec07"
AUDIT=R/"final-audit"
# Exact labels in named receipt files, interpreted using the accompanying
# previously reviewed case report. Candidate/preparatory labels are not proof.
RULES=[
("large-hacks-2020-receipts.json","large-hacks-2020-routes.md",{
"lendf_imbtc_return":("269","return"),"lendf_wbtc_return":("269","return"),
"eminence_debit_1":("736","initial_debit"),"eminence_debit_2":("736","initial_debit"),"eminence_debit_3":("736","initial_debit"),
"eminence_return":("736","return"),"pickle_withdrawal":("1226","initial_debit"),"harvest_return":("319","return"),
"lendf_withdrawal_candidate":("269","candidate_unresolved"),"harvest_initial_candidate":("319","candidate_unresolved"),"harvest_pool_operation":("319","exploit_internal_unresolved")}),
("large-hacks-2021-evidence-eth.json","large-hacks-2021-followup.md",{"furucombo_debit":("188","initial_debit"),"monox_eth":("94","initial_debit")}),
("large-hacks-2021-evidence-bsc.json","large-hacks-2021-followup.md",{"uranium":("86","initial_debit"),"spartan":("730","initial_debit")}),
("large-hacks-2021-evidence-polygon.json","large-hacks-2021-followup.md",{"monox_polygon":("94","initial_debit")}),
("large-hacks-2021-additional-receipts.json","large-hacks-2021-swaps.md",{
"popsicle_usdc":("1256","post_theft_dex"),"popsicle_usdt":("1256","post_theft_dex"),
"xtoken_bnt":("866","post_theft_dex"),"xtoken_snx_first":("866","post_theft_dex"),
"bitmart_in":("1224","initial_debit"),"ascendex_in":("1384","initial_debit"),
"bitmart_out_a":("1224","candidate_unresolved"),"bitmart_out_b":("1224","candidate_unresolved"),"bitmart_out_c":("1224","candidate_unresolved"),
"bitmart_swap":("1224","source_role_unresolved"),"ascendex_swap":("1384","source_role_unresolved")}),
("large-hacks-2022-wintermute-ftx-beanstalk.json","large-hacks-2022-followup.md",{
"wintermute":("902","post_theft_liquidity"),"wintermute_debit_candidate":("902","initial_debit"),
"wintermute_earlier":("902","preparation"),"ftx_1":("1170","initial_debit"),"ftx_2":("1170","initial_debit"),"ftx_usdt_first_out":("1170","post_theft_transfer"),
"beanstalk":("306","exploit_internal_unresolved")}),
("large-hacks-2023-stake-poloniex.json","large-hacks-2023-start.md",{
"stake_1":("100","post_theft_transfer"),"stake_eth_debit":("100","initial_debit"),"stake_usdt_debit":("100","initial_debit"),"poloniex_candidate":("276","candidate_unresolved")}),
("large-hacks-2025-balancer-receipt.json","large-hacks-2025-scope-review.md",{"balancer_ethereum":("337","initial_debit")}),
("large-hacks-recheck-2026-receipts.json","../final-audit/README.md",{"kelp_release":("1204","initial_debit"),"kelp_transfer":("1204","post_theft_transfer"),"kelp_aave":("1204","post_theft_lending")}),
]
CHAIN={1:"ethereum",56:"bsc",137:"polygon",42161:"arbitrum",10:"optimism",8453:"base"}
MOVEMENT={"initial_debit","return","post_theft_transfer","post_theft_dex","post_theft_liquidity","post_theft_lending"}
POST={x for x in MOVEMENT if x.startswith("post_theft") or x=="return"}
def read(p):return json.loads(Path(p).read_text())
def main():
    d=read("input/coverage/coverage.json")
    rows={str(r["row"]):r for r in d["incidents"]}
    evidence=defaultdict(list)
    def add(row,chain,h,role,source,review,details=None):
        if row not in rows or not isinstance(h,str) or not h:return
        x={"role":role,"source":source,"review":review,"details":details or {}}
        k=(row,chain,h.lower() if h.startswith("0x") else h)
        if x not in evidence[k]:evidence[k].append(x)
    for file,review,labels in RULES:
        doc=read(BASE/file)
        for t in doc["transactions"]:
            if t["label"] not in labels or t["status"] not in (1,"0x1","ok"):continue
            row,role=labels[t["label"]]
            add(row,CHAIN[doc["chain_id"]],t["tx"],role,str((BASE/file).relative_to(R)),str((BASE/review).relative_to(R)) if not review.startswith("../") else review,
                {"label":t["label"],"timestamp":t.get("timestamp"),"scope":"documented component of transaction; not every transfer log"})
    # Exact published link from case report, not every 1inch call.
    add("188","ethereum","0x13c037b3e7de8c8dd3fb9486aaf00fef2a1d53cfb3f262e70ad5f9708a27301f","post_theft_dex","synthesis-dec07/large-hacks-2021-initial-receipts.json","synthesis-dec07/large-hacks-2021-followup.md",{"scope":"LINK branch"})
    for e in read_csv(AUDIT/"verified-token-branches.csv"):
        add(e["row"],"ethereum",e["receipt_tx"],"initial_debit" if e["branch"]!="kelp_second_receiver" else "post_theft_transfer","final-audit/verified-token-branches.csv",e["source"],{"branch":e["branch"],"scope":"verified token branch"})
        if e["first_out_tx"]:
            add(e["row"],"ethereum",e["first_out_tx"],"post_theft_transfer","final-audit/verified-token-branches.csv",e["source"],{"branch":e["branch"],"scope":"verified token branch; tool not inferred"})
    for e in read_csv(AUDIT/"linked-route-edges.csv"):
        if e["incident"]=="Kelp":
            add("1204","ethereum",e["tx"],"post_theft_transfer","final-audit/linked-route-edges.csv",e["evidence"],{"scope":"verified linked branch","stage":e["stage"]})
    for e in read_csv(BASE/"nomad-2022-72h-ledger.csv"):
        if e["role"]=="matched_project_receive_event":
            # Escrow debit verified, malicious versus protective recipient open.
            add("1274","ethereum",e["transaction_hash"],"escrow_debit_recipient_role_open","synthesis-dec07/nomad-2022-72h-ledger.csv","synthesis-dec07/2022-review.md",{"scope":"matched project receive event; recipient intent unresolved"})
    d2=read(BASE/"ronin-2022-72h.json")
    for e in d2["swaps"]:
        add("1059","ethereum",e["hash"],"post_theft_dex","synthesis-dec07/ronin-2022-72h.json","synthesis-dec07/2022-review.md",{"scope":"verified USDC branch"})
    doc=read(AUDIT/"final-evidence/final-chainflip-receipt.json")
    for t in doc["transactions"]:
        if t["status"] in (1,"0x1","ok"):add("416","ethereum",t["tx"],"initial_debit","final-audit/final-evidence/final-chainflip-receipt.json","final-audit/README.md",{"scope":"verified USDC and USDT components only"})
    # Preserve previously recorded negative/ambiguous labels; do not promote
    # external claims of a debit to independently attributed movements.
    for row,r in rows.items():
        for t in r["validated_tx_records"]:
            role=t.get("reported_role","")
            h=t.get("transaction_id") or t.get("hash")
            if role:
                status="reported_nonwithdrawal_or_ambiguous" if re.search(r"preparation|test|issuance|authority change|attribution open|not a full",role,re.I) else "reported_role_requires_reconciliation"
                add(row,t["chain"],h,status,t.get("source",""),"prior candidate source label",{"reported_role":role})
    out=[];byrow=defaultdict(list)
    for row,r in rows.items():
        for t in r["validated_tx_records"]:
            h=t.get("transaction_id") or t.get("hash")
            k=(row,t["chain"],h.lower() if h.startswith("0x") else h)
            es=evidence.get(k,[])
            roles=sorted({x["role"] for x in es})
            linked=sorted(set(roles)&MOVEMENT)
            # Distinguish unambiguous exclusions from uncertain source labels.
            status="reviewed_movement" if linked else "reviewed_nonmovement" if "preparation" in roles else "role_unresolved"
            if linked and "preparation" in roles:status="conflicting_review";linked=[]
            item={"row":row,"year":r["year"],"name":r["name"],"chain":t["chain"],"transaction_id":h,"status":status,"reviewed_roles":linked,"all_evidence_roles":roles,"evidence":es,"receipt":t}
            out.append(item);byrow[row].append(item)
    def summary(items):
        c=Counter(t["status"] for t in items)
        reviewed=[t for t in items if t["status"]=="reviewed_movement"]
        return {"validated_records":len(items),"statuses":dict(c),"reviewed_movement_records":len(reviewed),"reviewed_movement_incidents":len({t["row"] for t in reviewed}),"reviewed_post_event_records":sum(bool(set(t["reviewed_roles"])&POST) for t in reviewed),"reviewed_post_event_incidents":len({t["row"] for t in reviewed if set(t["reviewed_roles"])&POST}),"roles":dict(Counter(role for t in reviewed for role in t["reviewed_roles"]))}
    # Do not elevate a prior report label into full incident-level metrics.
    per=[]
    for row,r in rows.items():
        t=byrow[row];s=summary(t)
        per.append({"row":row,"year":r["year"],"name":r["name"],"identifiers":r["candidate_identifiers"],"prior_route_status":r["route_status"],**s,"exact_first_movement_eligible":False,"incident_t80_eligible":False})
    total=summary(out);assert total["validated_records"]==d["summary"]["validated_tx_records"]
    byyear={y:summary([t for t in out if t["year"]==y]) for y in range(2020,2027)}
    OUT.mkdir(parents=True,exist_ok=True)
    result={"summary":total,"by_year":byyear,"incidents":per,"transactions":out,"missing_identifiers":[{"row":r["row"],"name":r["name"],"year":r["year"]} for r in rows.values() if not r["candidate_identifiers"]],"note":"Reviewed economic roles re-use historical evidence, not new independent attribution; records can have several roles; no amounts summed, no complete routes or exact first events inferred."}
    (OUT/"attribution.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    with (OUT/"attribution.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields=["year","row","name","chain","transaction_id","status","reviewed_roles","all_evidence_roles","evidence_sources"]
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader()
        for t in out:w.writerow({**t,"reviewed_roles":"|".join(t["reviewed_roles"]),"all_evidence_roles":"|".join(t["all_evidence_roles"]),"evidence_sources":"|".join(sorted({e["source"] for e in t["evidence"]}))})
    print(json.dumps({"summary":total,"by_year":byyear,"missing_identifiers":len(result["missing_identifiers"])},indent=2))
if __name__=="__main__":main()
