"""Trace verified EVM seed transactions for crypto-hack incidents."""
import argparse
import json
import os
from pathlib import Path

from onchain.models import Incident
from onchain.explorer import BlockscoutExplorer
from onchain.protocols import ProtocolRegistry
from onchain.rpc import CachedRPC
from onchain.tracer import EVMIncidentTracer, write_results


DEFAULT_RPC = {
    1: "https://cloudflare-eth.com,https://eth.drpc.org,https://ethereum-rpc.publicnode.com",
    56: "https://bsc-rpc.publicnode.com",
    137: "https://polygon-bor-rpc.publicnode.com",
    42161: "https://arb1.arbitrum.io/rpc,https://arbitrum-one-rpc.publicnode.com",
    10: "https://mainnet.optimism.io,https://optimism.gateway.tenderly.co,https://optimism-rpc.publicnode.com",
    8453: "https://base-rpc.publicnode.com",
}

BLOCKSCOUT = {
    1: "https://eth.blockscout.com",
    10: "https://optimism.blockscout.com",
}


def load_json(path):
    return json.loads(Path(path).read_text())


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--incidents", required=True, help="JSON array of incident seed records")
    parser.add_argument("--out", default="output/hack-flows")
    parser.add_argument("--labels", help="optional versioned address-label JSON")
    parser.add_argument("--discover-address-history", action="store_true", help="expand outgoing transactions from verified seed addresses with Blockscout")
    parser.add_argument("--max-transactions", type=int, default=500)
    parser.add_argument("--debug-traces", action="store_true", help="request slow debug_traceTransaction call trees when the provider supports them")
    parser.add_argument("--workers", type=int, default=4, help="parallel RPC workers (default: 4)")
    parser.add_argument("--incident-id", action="append", help="process only selected incident IDs; repeat for several")
    args = parser.parse_args(argv)
    incidents = [Incident.from_dict(value) for value in load_json(args.incidents)]
    if args.incident_id:
        selected = set(args.incident_id)
        incidents = [incident for incident in incidents if incident.incident_id in selected]
        missing = selected - {incident.incident_id for incident in incidents}
        if missing:
            raise ValueError(f"incident IDs not found: {', '.join(sorted(missing))}")
    labels = load_json(args.labels) if args.labels else {}
    failed = False
    for incident in incidents:
        urls = os.getenv(f"EVM_{incident.chain_id}_RPC_URLS", DEFAULT_RPC.get(incident.chain_id, "")).split(",")
        rpc = CachedRPC(urls, incident.chain_id, Path(args.out) / "raw" / str(incident.chain_id))
        history = None
        if args.discover_address_history:
            base = BLOCKSCOUT.get(incident.chain_id)
            if not base:
                raise ValueError(f"no Blockscout endpoint configured for chain {incident.chain_id}")
            history = BlockscoutExplorer(base, rpc)
        observations, edges, manifest = EVMIncidentTracer(rpc, ProtocolRegistry(labels), history, args.max_transactions, args.debug_traces, args.workers).trace(incident)
        write_results(args.out, incident, observations, edges, manifest)
        print(json.dumps(manifest, ensure_ascii=False))
        failed |= manifest["status"] == "partial"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
