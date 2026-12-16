import json
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class BlockscoutExplorer:
    """Read-only Blockscout account API adapter for transaction discovery."""

    def __init__(self, base_url: str, rpc, timeout: int = 30, page_size: int = 1000, average_block_seconds: float = 12.0, retries: int = 4):
        self.base_url = base_url.rstrip("/")
        self.rpc = rpc
        self.timeout = timeout
        self.page_size = page_size
        self.average_block_seconds = average_block_seconds
        self.retries = retries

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
        for attempt in range(self.retries + 1):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    body = json.load(response)
                break
            except HTTPError as exc:
                if exc.code != 429 or attempt == self.retries:
                    raise
                retry_after = exc.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after else 1.5 * (2 ** attempt))
        if body.get("status") == "0" and isinstance(body.get("result"), str) and body["result"].lower().startswith("no"):
            return []
        if body.get("message") != "OK" or not isinstance(body.get("result"), list):
            raise RuntimeError(f"Blockscout {action}: {body.get('message') or 'unexpected response'}")
        if len(body["result"]) >= self.page_size:
            raise RuntimeError(f"Blockscout {action}: page limit reached; narrow the interval")
        return body["result"]

    def _v2_transactions(self, address: str, start_timestamp: int, end_timestamp: int) -> list[str]:
        """Use Blockscout's current API, which has a separate rate limit."""
        endpoint = f"{self.base_url}/api/v2/addresses/{address}/transactions"
        # Ask Blockscout for outgoing transactions only. Without this filter an
        # attacker address may receive years of spam transfers, forcing needless
        # pagination before the incident window is reached.
        params: dict = {"filter": "from"}
        hashes: dict[str, int] = {}
        for _ in range(100):
            query = f"?{urlencode(params)}" if params else ""
            request = Request(endpoint + query, headers={"User-Agent": "crypto-research/0.2"})
            for attempt in range(self.retries + 1):
                try:
                    with urlopen(request, timeout=self.timeout) as response:
                        body = json.load(response)
                    break
                except HTTPError as exc:
                    if exc.code != 429 or attempt == self.retries:
                        raise
                    retry_after = exc.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 1.5 * (2 ** attempt))
            items = body.get("items")
            if not isinstance(items, list):
                raise RuntimeError("Blockscout v2 transactions: unexpected response")
            reached_start = False
            for item in items:
                timestamp = int(datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")).timestamp())
                if timestamp < start_timestamp:
                    reached_start = True
                    continue
                sender = ((item.get("from") or {}).get("hash") or "").lower()
                if timestamp <= end_timestamp and sender == address and item.get("hash"):
                    hashes[item["hash"].lower()] = timestamp
            params = body.get("next_page_params")
            if reached_start or not params:
                return [tx_hash for tx_hash, _ in sorted(hashes.items(), key=lambda pair: (pair[1], pair[0]))]
            time.sleep(1.0)
        raise RuntimeError("Blockscout v2 transactions: pagination limit reached")

    def transactions(self, address: str, start_timestamp: int, end_timestamp: int, start_block: int | None = None) -> list[str]:
        address = address.lower()
        try:
            return self._v2_transactions(address, start_timestamp, end_timestamp)
        except (HTTPError, RuntimeError, TimeoutError):
            pass
        start_block = start_block if start_block is not None else self.rpc.lower_bound_block(start_timestamp)
        # Query a padded block interval, then enforce the exact timestamp window
        # on returned records. This avoids dozens of historical RPC calls per
        # incident while remaining safe across moderate block-time variance.
        expected = (end_timestamp - start_timestamp) / self.average_block_seconds
        end_block = start_block + int(expected * 1.35) + 100
        hashes: dict[str, int] = {}
        for action in ("txlist", "tokentx"):
            for item in self._account(action, address, start_block, end_block):
                # An address may appear as a receiver or token counterparty. Only
                # outgoing transactions from a verified actor seed are expanded.
                timestamp = int(item.get("timeStamp") or 0)
                if start_timestamp <= timestamp <= end_timestamp and (item.get("from") or "").lower() == address and item.get("hash"):
                    hashes[item["hash"].lower()] = timestamp
        return [tx_hash for tx_hash, _ in sorted(hashes.items(), key=lambda pair: (pair[1], pair[0]))]
