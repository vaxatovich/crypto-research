"""Batch receipt validation for the normalized strict cohort.

No inferred attacker ownership, no claim of full-route coverage. Run with
python -m collectors.hack_batch --year 2024 --out output/hack-batch
or --inventory-only to build the complete input queue without network calls.
"""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from collectors.hack_flows import DEFAULT_RPC
from onchain.rpc import CachedRPC
from onchain.tracer import integer

from collectors.hack_seed_inventory import build as build_seed_inventory, RANK, SUPPORTED

def inventory():
    normalized = build_seed_inventory()
    result = []
    for case in normalized["incidents"]:
        groups = {}
        for tx in case["transactions"]:
            if tx["chain_id"] in SUPPORTED and RANK[tx["grade"]] >= 1:
                groups.setdefault(tx["chain_id"], []).append(tx)
        result.append({**case, "seed_status":case["status"],
                       "chain_groups": [{"chain_id":chain,"transactions":txs}
                                        for chain,txs in sorted(groups.items())]})
    return result

def run_case(item, out, history_limit):
    """Receipt-only batch validation; no inference of the first theft or route."""
    import os
    status = {**item, "receipt_count":0,"history_count":0,"observation_count":0,
              "route_status":"not_established","errors":[],"validated_receipts":[]}
    for group in item["chain_groups"]:
        chain = group["chain_id"]
        rpc = CachedRPC(os.getenv(f"EVM_{chain}_RPC_URLS",DEFAULT_RPC.get(chain,"")).split(","),
                        chain,out/"raw"/str(chain),timeout=12)
        for tx in group["transactions"]:
            h=tx["hash"]
            try:
                receipt=rpc.receipt(h)
                if receipt.get("transactionHash","").lower()!=h.lower():
                    raise ValueError("receipt hash mismatch")
                if integer(receipt.get("status","0x0"))!=1:
                    raise ValueError("receipt unsuccessful")
                block=rpc.block(integer(receipt["blockNumber"]))
                if block.get("hash","").lower()!=receipt.get("blockHash","").lower():
                    raise ValueError("receipt block mismatch")
                ts=integer(block["timestamp"])
                status["validated_receipts"].append({"chain_id":chain,"hash":h,
                    "timestamp_utc":datetime.fromtimestamp(ts,timezone.utc).isoformat(),
                    "grade":tx["grade"],"economic_role":"requires_separate_attribution"})
            except Exception as e:
                status["errors"].append({"stage":"receipt","chain_id":chain,"tx":h,"error":str(e)})
    status["receipt_count"]=len(status["validated_receipts"])
    if status["receipt_count"]:
        status["route_status"]="receipts_checked_route_not_established"
    return status

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int)
    parser.add_argument("--out", type=Path, default=Path("output/hack-batch"))
    parser.add_argument("--inventory-only", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--max-transactions", type=int, default=500)
    args = parser.parse_args()
    rows = inventory()
    rows = [r for r in rows if not args.year or r["year"] == args.year]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "inventory.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    print(json.dumps({"cohort_rows":len(rows), "seed_status":dict(Counter(r["seed_status"] for r in rows))}))
    if args.inventory_only:
        return
    def worker(row):
        try:
            return run_case(row, args.out, args.max_transactions)
        except Exception as e:
            return {**row, "receipt_count":0,"history_count":0,"observation_count":0,
                    "route_status":"not_established","errors":[{"stage":"case","error":str(e)}]}
    # Independent checkpoint per case, including missing seeds and errors.
    # Existing raw RPC cache is reused; retrying one case does not erase others.
    with ThreadPoolExecutor(max_workers=max(1,args.workers)) as executor:
        for status in executor.map(worker, rows):
            p = args.out / ("status-"+status["row"]+".json")
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(status, ensure_ascii=False, indent=2))
            tmp.replace(p)
            print(json.dumps({"row":status["row"],"receipt_count":status["receipt_count"],
                              "route_status":status["route_status"],"errors":len(status["errors"])}), flush=True)
    statuses = [json.loads((args.out/("status-"+r["row"]+".json")).read_text()) for r in rows]
    (args.out/"summary.json").write_text(json.dumps({"cohort_rows":len(rows),
        "rows_with_receipts":sum(s["receipt_count"]>0 for s in statuses),
        "rows_with_history":sum(s["history_count"]>0 for s in statuses),
        "receipts_validated":sum(s["receipt_count"] for s in statuses),
        "fully_reconstructed_routes":0,
        "status_counts":dict(Counter(s["route_status"] for s in statuses))}, indent=2))

if __name__ == "__main__":
    main()
