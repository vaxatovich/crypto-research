import csv
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from .models import Incident, Observation
from .protocols import ProtocolRegistry


def integer(value) -> int:
    return int(value, 16) if isinstance(value, str) else int(value)


def flatten_calls(call: dict):
    yield call
    for child in call.get("calls") or []:
        yield from flatten_calls(child)


class EVMIncidentTracer:
    """Evidence-first EVM transaction tracer.

    It never infers that an arbitrary recipient is controlled by the attacker.
    Expansion beyond seed transactions is supplied by a separate address-history
    adapter or by additional verified seed transactions.
    """

    def __init__(self, rpc, registry: ProtocolRegistry | None = None, history=None, max_transactions: int = 500, use_debug_traces: bool = False, workers: int = 4):
        self.rpc = rpc
        self.registry = registry or ProtocolRegistry()
        self.history = history
        self.max_transactions = max_transactions
        self.use_debug_traces = use_debug_traces
        self.workers = max(1, workers)

    def _process_transaction(self, incident: Incident, tx_hash: str):
        transaction = self.rpc.transaction(tx_hash)
        receipt = self.rpc.receipt(tx_hash)
        block_number = integer(receipt["blockNumber"])
        block = self.rpc.block(block_number)
        timestamp = integer(block["timestamp"])
        if not incident.start_timestamp <= timestamp <= incident.end_timestamp:
            return [], [], {"transaction_hash": tx_hash, "reason": "outside_horizon", "timestamp": timestamp}
        edges = [{
            "incident_id": incident.incident_id,
            "chain_id": incident.chain_id,
            "transaction_hash": tx_hash,
            "block_number": block_number,
            "timestamp": timestamp,
            "from": transaction.get("from", "").lower(),
            "to": (transaction.get("to") or "").lower() or None,
            "asset": "native",
            "amount_raw": integer(transaction.get("value", "0x0")),
            "edge_type": "transaction",
        }]
        observations = self._classify_receipt(incident, tx_hash, receipt, block_number, timestamp)
        trace = self.rpc.call_trace(tx_hash) if self.use_debug_traces else None
        if trace:
            observations.extend(self._classify_trace(incident, tx_hash, trace, block_number, timestamp))
            for call in flatten_calls(trace):
                edges.append({
                    "incident_id": incident.incident_id,
                    "chain_id": incident.chain_id,
                    "transaction_hash": tx_hash,
                    "block_number": block_number,
                    "timestamp": timestamp,
                    "from": (call.get("from") or "").lower() or None,
                    "to": (call.get("to") or "").lower() or None,
                    "asset": "native",
                    "amount_raw": integer(call.get("value", "0x0")),
                    "edge_type": "internal_call",
                })
        return observations, edges, None

    def trace(self, incident: Incident) -> tuple[list[Observation], list[dict], dict]:
        observations: list[Observation] = []
        edges: list[dict] = []
        failures: list[dict] = []
        tx_hashes = list(incident.seed_transactions)
        discovered_addresses = set(incident.seed_addresses)
        seed_blocks: list[int] = []
        if self.history:
            # A seed transaction's sender is direct evidence of the initiating
            # address; receivers are not assumed to be attacker-controlled.
            for tx_hash in incident.seed_transactions:
                try:
                    discovered_addresses.add(self.rpc.transaction(tx_hash)["from"].lower())
                    seed_blocks.append(integer(self.rpc.receipt(tx_hash)["blockNumber"]))
                except Exception as exc:
                    failures.append({"transaction_hash": tx_hash, "reason": "seed_sender_unavailable", "message": str(exc)})
            for address in sorted(discovered_addresses):
                try:
                    tx_hashes.extend(self.history.transactions(address, incident.start_timestamp, incident.end_timestamp, min(seed_blocks) if seed_blocks else None))
                except Exception as exc:
                    failures.append({"address": address, "reason": "address_history_failed", "message": str(exc)})
        tx_hashes = list(dict.fromkeys(tx_hashes))
        if len(tx_hashes) > self.max_transactions:
            failures.append({"reason": "transaction_limit", "discovered": len(tx_hashes), "limit": self.max_transactions})
            tx_hashes = tx_hashes[: self.max_transactions]
        def process(tx_hash):
            try:
                return self._process_transaction(incident, tx_hash)
            except Exception as exc:
                return [], [], {"transaction_hash": tx_hash, "reason": type(exc).__name__, "message": str(exc)}

        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            for found, found_edges, failure in executor.map(process, tx_hashes):
                observations.extend(found)
                edges.extend(found_edges)
                if failure:
                    failures.append(failure)
        unique = {}
        for item in observations:
            key = (item.transaction_hash, item.category, item.service, item.evidence_type, item.contract, item.selector_or_topic)
            unique[key] = item
        manifest = {
            "incident_id": incident.incident_id,
            "chain_id": incident.chain_id,
            "seed_transaction_count": len(incident.seed_transactions),
            "verified_actor_address_count": len(discovered_addresses),
            "discovered_transaction_count": len(tx_hashes),
            "processed_transaction_count": len({edge["transaction_hash"] for edge in edges}),
            "workers": self.workers,
            "observation_count": len(unique),
            "edge_count": len(edges),
            "failures": failures,
            "status": "complete_for_supplied_transactions" if not failures else "partial",
            "limitations": [
                "Only verified seed transactions are processed in this stage.",
                "Recipient ownership is not inferred from transfers.",
                "Address labels require explicit provenance outside direct event rules.",
                "Internal calls are included only when debug tracing is explicitly enabled.",
            ],
        }
        return list(unique.values()), edges, manifest

    def _classify_receipt(self, incident, tx_hash, receipt, block_number, timestamp):
        found = []
        for log in receipt.get("logs") or []:
            address = (log.get("address") or "").lower()
            label = self.registry.classify_address(address)
            if label:
                category, service, confidence = label
                found.append(Observation(incident.incident_id, incident.chain_id, tx_hash, block_number, timestamp, category, service, "address_label", address, None, confidence))
            rule = self.registry.classify_log(log)
            if rule:
                found.append(Observation(incident.incident_id, incident.chain_id, tx_hash, block_number, timestamp, rule.category, rule.service, "event_topic", address, rule.fingerprint))
        return found

    def _classify_trace(self, incident, tx_hash, trace, block_number, timestamp):
        found = []
        for call in flatten_calls(trace):
            address = (call.get("to") or "").lower() or None
            label = self.registry.classify_address(address)
            if label:
                category, service, confidence = label
                found.append(Observation(incident.incident_id, incident.chain_id, tx_hash, block_number, timestamp, category, service, "trace_address_label", address, None, confidence))
            rule = self.registry.classify_call(call)
            if rule:
                found.append(Observation(incident.incident_id, incident.chain_id, tx_hash, block_number, timestamp, rule.category, rule.service, "call_selector", address, rule.fingerprint))
        return found


def write_results(output_dir: str | Path, incident: Incident, observations, edges, manifest) -> None:
    output = Path(output_dir) / incident.incident_id
    output.mkdir(parents=True, exist_ok=True)
    with (output / "flow_edges.jsonl").open("w") as handle:
        for edge in edges:
            handle.write(json.dumps(edge, ensure_ascii=False) + "\n")
    fields = list(asdict(observations[0])) if observations else list(Observation.__dataclass_fields__)
    with (output / "classifications.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in observations:
            row = item.as_dict()
            row["metadata"] = json.dumps(row["metadata"], ensure_ascii=False)
            writer.writerow(row)
    temporary = output / "manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    temporary.replace(output / "manifest.json")
