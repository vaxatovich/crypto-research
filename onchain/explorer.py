import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class BlockscoutExplorer:
    """Read-only Blockscout account API adapter for transaction discovery."""

    def __init__(self, base_url: str, rpc, timeout: int = 30, page_size: int = 1000, average_block_seconds: float = 12.0):
        self.base_url = base_url.rstrip("/")
        self.rpc = rpc
        self.timeout = timeout
        self.page_size = page_size
        self.average_block_seconds = average_block_seconds

    def _account(self, action: str, address: str, start_block: int, end_block: int) -> list[dict]:
        query = urlencode({
            "module": "account",
            "action": action,
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "page": 1,
            "offset": self.page_size,
            "sort": "asc",
        })
        request = Request(f"{self.base_url}/api?{query}", headers={"User-Agent": "crypto-research/0.2"})
        with urlopen(request, timeout=self.timeout) as response:
            body = json.load(response)
        if body.get("status") == "0" and body.get("message") == "No transactions found":
            return []
        if body.get("message") != "OK" or not isinstance(body.get("result"), list):
            raise RuntimeError(f"Blockscout {action}: {body.get('message') or 'unexpected response'}")
        if len(body["result"]) >= self.page_size:
            raise RuntimeError(f"Blockscout {action}: page limit reached; narrow the interval")
        return body["result"]

    def transactions(self, address: str, start_timestamp: int, end_timestamp: int, start_block: int | None = None) -> list[str]:
        start_block = start_block if start_block is not None else self.rpc.lower_bound_block(start_timestamp)
        # Query a padded block interval, then enforce the exact timestamp window
        # on returned records. This avoids dozens of historical RPC calls per
        # incident while remaining safe across moderate block-time variance.
        expected = (end_timestamp - start_timestamp) / self.average_block_seconds
        end_block = start_block + int(expected * 1.35) + 100
        address = address.lower()
        hashes: set[str] = set()
        for action in ("txlist", "tokentx"):
            for item in self._account(action, address, start_block, end_block):
                # An address may appear as a receiver or token counterparty. Only
                # outgoing transactions from a verified actor seed are expanded.
                timestamp = int(item.get("timeStamp") or 0)
                if start_timestamp <= timestamp <= end_timestamp and (item.get("from") or "").lower() == address and item.get("hash"):
                    hashes.add(item["hash"].lower())
        return sorted(hashes)
