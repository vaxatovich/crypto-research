import json
import unittest
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from onchain.explorer import BlockscoutExplorer
from onchain.models import Incident
from onchain.protocols import ProtocolRegistry, signature_hash
from onchain.tracer import EVMIncidentTracer, write_results


TX = "0x" + "1" * 64
TX2 = "0x" + "2" * 64
ADDRESS = "0x" + "a" * 40
ROUTER = "0x" + "b" * 40


class FakeRPC:
    def transaction(self, tx_hash):
        return {"hash": tx_hash, "from": ADDRESS, "to": ROUTER, "value": "0x10"}

    def receipt(self, tx_hash):
        return {
            "blockNumber": "0x64",
            "logs": [{"address": ROUTER, "topics": [signature_hash("Swap(address,uint256,uint256,uint256,uint256,address)")], "data": "0x"}],
        }

    def block(self, number):
        return {"number": hex(number), "timestamp": "0x3e9"}

    def call_trace(self, tx_hash):
        return {"from": ADDRESS, "to": ROUTER, "value": "0x10", "input": "0x", "calls": []}


class FakeHistory:
    def transactions(self, address, start_timestamp, end_timestamp, start_block=None):
        assert address == ADDRESS
        assert start_timestamp < end_timestamp
        assert start_block == 100
        return [TX, TX2]


class HackFlowTests(unittest.TestCase):
    def incident(self):
        return Incident("H-test", 1, 1000, seed_addresses=(ADDRESS,), seed_transactions=(TX,))

    def test_incident_normalizes_and_limits_horizon(self):
        incident = self.incident()
        self.assertEqual(incident.seed_addresses, (ADDRESS,))
        self.assertEqual(incident.end_timestamp, 1000 + 72 * 3600)

    def test_swap_event_is_direct_evidence(self):
        observations, edges, manifest = EVMIncidentTracer(FakeRPC(), use_debug_traces=True).trace(self.incident())
        self.assertEqual(manifest["status"], "complete_for_supplied_transactions")
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].category, "DEX и swap-протоколы")
        self.assertEqual(observations[0].evidence_type, "event_topic")
        self.assertEqual(len(edges), 2)

    def test_address_labels_keep_provenance_class(self):
        registry = ProtocolRegistry({ROUTER: {"category": "Миксеры и приватные протоколы", "service": "Fixture mixer", "confidence": "fixture"}})
        observations, _, _ = EVMIncidentTracer(FakeRPC(), registry).trace(self.incident())
        labelled = [item for item in observations if item.evidence_type == "address_label"]
        self.assertEqual(labelled[0].confidence, "fixture")

    def test_outputs_are_replayable_files(self):
        incident = self.incident()
        observations, edges, manifest = EVMIncidentTracer(FakeRPC()).trace(incident)
        with TemporaryDirectory() as directory:
            write_results(directory, incident, observations, edges, manifest)
            result = json.loads((__import__("pathlib").Path(directory) / incident.incident_id / "manifest.json").read_text())
            self.assertEqual(result["processed_transaction_count"], 1)

    def test_verified_seed_sender_expands_address_history(self):
        observations, edges, manifest = EVMIncidentTracer(FakeRPC(), history=FakeHistory()).trace(self.incident())
        self.assertEqual(manifest["discovered_transaction_count"], 2)
        self.assertEqual(manifest["processed_transaction_count"], 2)
        self.assertEqual({edge["transaction_hash"] for edge in edges}, {TX, TX2})

    def test_invalid_hash_rejected(self):
        with self.assertRaises(ValueError):
            Incident("bad", 1, 1, seed_transactions=("0x12",))

    def test_blockscout_requests_outgoing_only_and_orders_by_time(self):
        newer = "0x" + "3" * 64
        older = "0x" + "4" * 64
        response = {
            "items": [
                {"hash": newer, "timestamp": "2024-03-28T13:00:00Z", "from": {"hash": ADDRESS}},
                {"hash": older, "timestamp": "2024-03-28T12:00:00Z", "from": {"hash": ADDRESS}},
            ],
            "next_page_params": None,
        }
        with patch("onchain.explorer.urlopen", return_value=BytesIO(json.dumps(response).encode())) as request:
            hashes = BlockscoutExplorer("https://example.invalid", FakeRPC())._v2_transactions(ADDRESS, 1711620000, 1711640000)
        self.assertIn("filter=from", request.call_args.args[0].full_url)
        self.assertEqual(hashes, [older, newer])


if __name__ == "__main__":
    unittest.main()
