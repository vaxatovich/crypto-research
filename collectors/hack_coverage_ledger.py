"""Consolidate pinned historical evidence; keep inclusion independent of observability."""
import csv,json
from pathlib import Path
from collections import Counter,defaultdict
from collectors.hack_seed_inventory import build,read_csv,COHORT,R

OUT=Path("output/hack-coverage")
GOOD={"confirmed_successful_receipt","confirmed_transaction"}
def read(path):return json.loads(Path(path).read_text())
def key(t):
    chain=str(t.get("chain") or t.get("chain_id") or "").lower()
    h=t.get("transaction_id") or t.get("hash") or ""
    return chain,h.lower() if h.startswith("0x") else h
def main():
    cohort=read_csv(COHORT)
    rows={str(r["snapshot_row"]):{"year":int(r["year"]),"row":str(r["snapshot_row"]),"name":r["name"],"chains":r["chains"],"inclusion":r["strict_review"],"catalog_loss_usd":r["catalog_loss_usd"],"source":r["broad_source"],"candidate_identifiers":False,"validated_tx_records":{},"sources":[],"reported_role_exclusions":[],"route_status":"unknown","first_movement_status":"unknown","first_movement_seconds":None,"exact_first_movement_eligible":False,"incident_t80_eligible":False,"tool_observations":[],"branch_windows":[],"missing_reason":[]} for r in cohort}
    def mark(k,source):
        r=rows[str(k)];r["candidate_identifiers"]=True
        if source not in r["sources"]:r["sources"].append(source)
    def tx(k,t,source):
        if t.get("verification") not in GOOD and source!="batch_receipts":return
        r=rows[str(k)];a,b=key(t)
        if not b:return
        # unify numeric EVM chain IDs and common chain aliases
        a={"1":"ethereum","56":"bsc","137":"polygon","42161":"arbitrum","10":"optimism","8453":"base","250":"fantom","43114":"avalanche","81457":"blast","25":"cronos","5000":"mantle","eth":"ethereum","bnb":"bsc","sol":"solana","btc":"bitcoin"}.get(a,a)
        r["validated_tx_records"][a+":"+b]={**t,"chain":a,"source_run":source}
        mark(k,source)
    for r in build()["incidents"]:
        if r["status"]!="missing":mark(r["row"],"seed_inventory")
    for f in Path("input/batch").rglob("status-*.json"):
        d=read(f)
        for t in d.get("validated_receipts",[]):tx(d["row"],t,"batch_receipts")
    residual=read("input/residual/result.json")
    direct=read("input/direct/direct-source-result.json")
    qc=read("input/qc/qc.json")
    v2=read("input/v2/result.json")
    for d in residual["incidents"]:
        k=d["row"]
        if d.get("candidates") or (d.get("manual_lead") or {}).get("addresses"):mark(k,"residual")
        for t in d.get("validation",[]):tx(k,t,"residual")
    for collection,source in ((direct["incidents"],"direct"),(v2["entries"],"source_v2")):
        for d in collection:
            k=d["row"];mark(k,source)
            for t in d.get("validation",[]):
                tx(k,t,source)
                role=t.get("reported_role","")
                if any(w in role.lower() for w in ("preparation","test","issuance","authority change","attribution open")):
                    rows[k]["reported_role_exclusions"].append({"transaction":t.get("transaction_id"),"role":role,"source":source})
    for k,c in qc["new_candidates"].items():
        if c:mark(k,"incremental_qc")
    for d in qc["results"]:tx(d["row"],d["result"],"incremental_qc")
    # Existing manually reviewed evidence, not receipt count, controls route metrics.
    ledger=read_csv(R/"final-audit/first-movement-ledger.csv")
    for e in ledger:
        k=e["row"]
        if k not in rows:continue
        r=rows[k];status=e["timing_status"]
        r["first_movement_status"]=status
        r["first_movement_seconds"]=int(e["observed_seconds_from_reported_anchor"]) if e["observed_seconds_from_reported_anchor"] else None
        r["first_movement_anchor_scope"]=e["anchor_scope"]
        if status!="unknown":
            r["route_status"]="partial_route"
            r["route_evidence_source"]=e["evidence_source"]
        # Existing data explicitly do not establish incident-wide first movement.
        r["exact_first_movement_eligible"]=e["exact_first_incident_wide"]=="verified"
    for e in read_csv(R/"final-audit/early-evidence.csv"):
        if e["row"] not in rows:continue
        r=rows[e["row"]]
        if e["time_basis"]!="within_withdrawal_transaction":
            r["route_status"]="partial_route"
        r["tool_observations"].append({"destination":e["destination"],"time_basis":e["time_basis"],"source":e["source"],"seconds":e["seconds"] or None,"scope":"observed_branch_or_event"})
    for e in read_csv(R/"final-audit/additional-route-evidence.csv"):
        if e["row"] not in rows:continue
        r=rows[e["row"]]
        basis=e["time_basis"]
        # Preserve source-reported evidence, and keep issuance-relative observations
        # separate from movements measured from an economically attributed theft.
        scope="issuance_relative_not_withdrawal" if basis=="documented_from_unauthorized_issuance" else "observed_branch_or_event" if basis=="observed_after_withdrawal" else "source_reported_after_withdrawal"
        r["tool_observations"].append({"destination":e["destination"],"time_basis":basis,"source":e["source"],"seconds":e["seconds"] or None,"scope":scope})
        if scope=="observed_branch_or_event":
            r["route_status"]="partial_route"
        elif scope=="source_reported_after_withdrawal":
            r.setdefault("source_reported_route",True)
    for e in read_csv(R/"final-audit/verified-token-branches.csv"):
        if e["row"] not in rows:continue
        r=rows[e["row"]];r["route_status"]="partial_route"
        r["branch_windows"].append({"branch":e["branch"],"source":e["source"],"first_out_seconds":e["first_out_seconds_from_receipt"] or None,"branch_t80_seconds":e["time_to_80pct_seconds_on_single_funded_address"] or None,"right_censor_seconds":e["right_censor_seconds"] or None})
    # Registry provides independently documented withdrawal anchors; not every
    # successful receipt represents theft. Do not promote address-only candidates.
    for c in cohort:
        r=rows[c["snapshot_row"]]
        r["registry_anchor_present"]=bool(c.get("verified_withdrawal_anchor"))
        if r["route_status"]=="unknown" and r["registry_anchor_present"]:r["route_status"]="initial_debit_only"
        if not r["candidate_identifiers"]:r["missing_reason"].append("no_extracted_identifier")
        if not r["validated_tx_records"]:r["missing_reason"].append("no_independently_validated_receipt_in_batch")
        if r["route_status"]=="unknown":r["missing_reason"].append("no_attributed_route_observation_in_current_ledger")
        if not r["exact_first_movement_eligible"]:r["missing_reason"].append("incident_wide_first_movement_unestablished")
        if r["route_status"]=="partial_route":r["missing_reason"].append("incomplete_incident_scope")
        r["validated_transaction_count"]=len(r["validated_tx_records"])
        r["validated_tx_records"]=list(r["validated_tx_records"].values())
    def summarize(rr):
        return {"included":len(rr),"identifiers":sum(r["candidate_identifiers"] for r in rr),"with_validated_tx":sum(r["validated_transaction_count"]>0 for r in rr),"validated_tx_records":sum(r["validated_transaction_count"] for r in rr),"route_status":dict(Counter(r["route_status"] for r in rr)),"exact_first_movement_n":sum(r["exact_first_movement_eligible"] for r in rr),"incident_t80_n":sum(r["incident_t80_eligible"] for r in rr),"branch_t80_n":sum(bool(b["branch_t80_seconds"]) for r in rr for b in r["branch_windows"]),"branch_windows":sum(len(r["branch_windows"]) for r in rr),"source_reported_route_n":sum(bool(r.get("source_reported_route")) for r in rr),"issuance_relative_observation_n":sum(any(t["scope"]=="issuance_relative_not_withdrawal" for t in r["tool_observations"]) for r in rr)}
    rr=list(rows.values());summary=summarize(rr);by_year={y:summarize([r for r in rr if r["year"]==y]) for y in sorted({r["year"] for r in rr})}
    assert len(rr)==145 and all(r["inclusion"]=="include" for r in rr)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"coverage.json").write_text(json.dumps({"summary":summary,"by_year":by_year,"incidents":rr},ensure_ascii=False,indent=2))
    fields=["year","row","name","chains","inclusion","catalog_loss_usd","candidate_identifiers","validated_transaction_count","route_status","first_movement_status","first_movement_seconds","exact_first_movement_eligible","incident_t80_eligible","missing_reason"]
    with (OUT/"coverage.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader()
        for r in rr:w.writerow({**r,"missing_reason":"|".join(r["missing_reason"])})
    print(json.dumps({"summary":summary,"by_year":by_year},indent=2))
    print("MISSING "+json.dumps([{"row":r["row"],"name":r["name"],"year":r["year"]} for r in rr if not r["candidate_identifiers"]],ensure_ascii=False))
if __name__=="__main__":main()
