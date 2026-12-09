"""Batch first-pass EVM evidence collection for the pinned strict cohort.

No inferred attacker ownership, no claim of full-route coverage. Run with
python -m collectors.hack_batch --year 2024 --out output/hack-batch
or --inventory-only to build the complete input queue without network calls.
"""
import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from collectors.hack_flows import DEFAULT_RPC, BLOCKSCOUT
from onchain.explorer import BlockscoutExplorer
from onchain.models import Incident
from onchain.rpc import CachedRPC
from onchain.tracer import EVMIncidentTracer, write_results, integer

ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT / "research/02-hack-flows/final-audit/crypto-hacks-strict-subset.csv"
PILOT = ROOT / "examples/2024-ethereum-pilot.json"
# Reviewed explicit row-to-case joins, not fuzzy names. January Radiant pilot
# is NOT the October Radiant V2 incident. Prisma and LI.FI are recorded aliases.
PILOT_ROWS = {"H-137": "533", "H-149": "1122", "H-154": "248",
              "H-144": "7", "H-143": "623", "H-145": "278",
              "H-153": "1360", "H-159": "590"}
# Existing strict CSV anchors have independently documented Ethereum context.
ANCHOR_ROWS = {"1018", "1066", "306", "962", "540", "1204"}

def inventory(cohort=COHORT, pilot=PILOT):
    with Path(cohort).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    examples = {PILOT_ROWS[p["incident_id"]]: p for p in json.loads(Path(pilot).read_text())
                if p["incident_id"] in PILOT_ROWS}
    seen = set()
    result = []
    for row in rows:
        key = row["snapshot_row"]
        if key in seen:
            raise ValueError("duplicate cohort key: " + key)
        seen.add(key)
        item = {"row": key, "name": row["name"], "year": int(row["year"]),
                "date_utc": row["date_utc"], "chains": row["chains"],
                "source": row.get("broad_source", ""), "strict_review": row["strict_review"],
                "seed_status": "missing_verified_seed", "chain_id": None,
                "seed_transactions": [], "seed_addresses": [], "seed_source": ""}
        if key in ANCHOR_ROWS and row.get("verified_withdrawal_anchor"):
            item.update(seed_status="registry_anchor", chain_id=1,
                        seed_transactions=[row["verified_withdrawal_anchor"]],
                        seed_source=str(Path(cohort).name))
        elif key in examples:
            p = examples[key]
            item.update(seed_status="pilot_seed_requires_revalidation",
                        chain_id=p["chain_id"], seed_transactions=p["seed_transactions"],
                        seed_addresses=p.get("seed_addresses", []),
                        seed_source=str(Path(pilot).name))
        result.append(item)
    return result

def run_case(item, out, history_limit):
    import os
    status = {**item, "receipt_count": 0, "history_count": 0,
              "observation_count": 0, "route_status": "not_established", "errors": []}
    if not item["seed_transactions"]:
        return status
    chain = item["chain_id"]
    rpc = CachedRPC(os.getenv(f"EVM_{chain}_RPC_URLS", DEFAULT_RPC.get(chain, "")).split(","),
                    chain, out / "raw" / str(chain), timeout=12)
    anchors = []
    for tx in item["seed_transactions"]:
        try:
            receipt = rpc.receipt(tx)
            if receipt.get("transactionHash", "").lower() != tx.lower():
                raise ValueError("receipt hash mismatch")
            if integer(receipt.get("status", "0x0")) != 1:
                raise ValueError("receipt unsuccessful")
            block = rpc.block(integer(receipt["blockNumber"]))
            if block.get("hash", "").lower() != receipt.get("blockHash", "").lower():
                raise ValueError("receipt block mismatch")
            ts = integer(block["timestamp"])
            anchors.append((tx, ts, integer(receipt["blockNumber"])))
        except Exception as e:
            status["errors"].append({"stage":"receipt", "tx":tx, "error":str(e)})
    status["receipt_count"] = len(anchors)
    if not anchors:
        return status
    start = min(a[1] for a in anchors)
    status["earliest_supplied_receipt_utc"] = datetime.fromtimestamp(start, timezone.utc).isoformat()
    status["anchor_scope"] = "earliest supplied receipt, not necessarily first incident withdrawal"
    hashes = [a[0] for a in anchors]
    if item["seed_addresses"] and chain in BLOCKSCOUT:
        explorer = BlockscoutExplorer(BLOCKSCOUT[chain], rpc, timeout=12, retries=2)
        for address in item["seed_addresses"]:
            try:
                hashes.extend(explorer.transactions(address, start, start+72*3600, min(a[2] for a in anchors)))
            except Exception as e:
                status["errors"].append({"stage":"history", "address":address, "error":str(e)})
    else:
        status["errors"].append({"stage":"history", "error":"no explicit actor address or configured history adapter"})
    hashes = list(dict.fromkeys(hashes))
    status["history_count"] = len(hashes) - len(anchors)
    incident = Incident(incident_id="row-"+item["row"], chain_id=chain, start_timestamp=start,
                        seed_transactions=tuple(hashes), seed_addresses=tuple(item["seed_addresses"]),
                        source_ids=(item["seed_source"],))
    # History is collected above only from explicit addresses, not seed senders.
    observations, edges, manifest = EVMIncidentTracer(rpc, max_transactions=history_limit, workers=2).trace(incident)
    write_results(out, incident, observations, edges, manifest)
    status["observation_count"] = len(observations)
    status["errors"].extend(manifest["failures"])
    status["route_status"] = "supplied_transactions_checked_only"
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
        "fully_reconstructed_routes":0,
        "status_counts":dict(Counter(s["route_status"] for s in statuses))}, indent=2))

if __name__ == "__main__":
    main()
