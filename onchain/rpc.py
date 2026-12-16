import json
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class JSONRPCError(RuntimeError):
    pass


class CachedRPC:
    """Fail-over JSON-RPC client with immutable per-call checkpoints."""

    def __init__(self, urls: list[str], chain_id: int, cache_dir: str | Path, timeout: int = 30):
        self.urls = [url.strip() for url in urls if url.strip()]
        if not self.urls:
            raise ValueError("at least one RPC URL is required")
        self.chain_id = chain_id
        self.cache_dir = Path(cache_dir)
        self.timeout = timeout
        self._validated: set[str] = set()
        self.last_host: str | None = None

    def _path(self, method: str, params: list) -> Path:
        from hashlib import sha256

        payload = json.dumps([method, params], sort_keys=True, separators=(",", ":"))
        return self.cache_dir / method / f"{sha256(payload.encode()).hexdigest()}.json"

    def _send(self, url: str, method: str, params: list):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        request = Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "crypto-research/0.2"})
        with urlopen(request, timeout=self.timeout) as response:
            value = json.load(response)
        if value.get("error") or value.get("result") is None:
            raise JSONRPCError(f"{method}: {value.get('error') or 'null result'}")
        return value["result"]

    def call(self, method: str, params: list, *, cache: bool = True):
        path = self._path(method, params)
        if cache and path.exists():
            return json.loads(path.read_text())["result"]
        failures: list[str] = []
        for url in self.urls:
            host = urlsplit(url).hostname or "unknown"
            try:
                if url not in self._validated:
                    actual = int(self._send(url, "eth_chainId", []), 16)
                    if actual != self.chain_id:
                        raise JSONRPCError(f"wrong chain ID {actual}")
                    self._validated.add(url)
                result = self._send(url, method, params)
                self.last_host = host
                if cache:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
                    temporary.write_text(json.dumps({"provider": host, "method": method, "params": params, "result": result}))
                    temporary.replace(path)
                return result
            except Exception as exc:
                failures.append(f"{host}: {type(exc).__name__}")
                time.sleep(0.2)
        raise JSONRPCError(f"{method} failed: {', '.join(failures)}")

    def transaction(self, tx_hash: str) -> dict:
        return self.call("eth_getTransactionByHash", [tx_hash])

    def receipt(self, tx_hash: str) -> dict:
        return self.call("eth_getTransactionReceipt", [tx_hash])

    def block(self, number: int) -> dict:
        return self.call("eth_getBlockByNumber", [hex(number), False])

    def lower_bound_block(self, timestamp: int) -> int:
        low = 0
        high = int(self.call("eth_blockNumber", [], cache=False), 16)
        if int(self.block(high)["timestamp"], 16) < timestamp:
            raise ValueError("timestamp is beyond the current chain tip")
        while low < high:
            middle = (low + high) // 2
            if int(self.block(middle)["timestamp"], 16) < timestamp:
                low = middle + 1
            else:
                high = middle
        return low

    def call_trace(self, tx_hash: str) -> dict | None:
        try:
            return self.call("debug_traceTransaction", [tx_hash, {"tracer": "callTracer", "timeout": "20s"}])
        except JSONRPCError:
            return None
