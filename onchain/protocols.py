from dataclasses import dataclass

from Crypto.Hash import keccak


def signature_hash(signature: str) -> str:
    digest = keccak.new(digest_bits=256)
    digest.update(signature.encode())
    return "0x" + digest.hexdigest()


@dataclass(frozen=True)
class Rule:
    category: str
    service: str
    signature: str
    kind: str = "event"

    @property
    def fingerprint(self) -> str:
        value = signature_hash(self.signature)
        return value if self.kind == "event" else value[:10]


# Rules deliberately identify protocol families from direct contract evidence.
# Address labels are kept separate because their provenance and validity change.
RULES = (
    Rule("DEX и swap-протоколы", "Uniswap V2-compatible", "Swap(address,uint256,uint256,uint256,uint256,address)"),
    Rule("DEX и swap-протоколы", "Uniswap V3-compatible", "Swap(address,address,int256,int256,uint160,uint128,int24)"),
    Rule("DEX и swap-протоколы", "Curve-compatible", "TokenExchange(address,int128,uint256,int128,uint256)"),
    Rule("Пулы ликвидности", "Curve-compatible", "AddLiquidity(address,uint256[3],uint256[3],uint256,uint256)"),
    Rule("Пулы ликвидности", "Curve-compatible", "RemoveLiquidityOne(address,uint256,uint256)"),
    Rule("DEX и swap-протоколы", "Balancer V2-compatible", "Swap(bytes32,address,address,uint256,uint256)"),
    Rule("Кроссчейн-мосты", "Wormhole-compatible", "LogMessagePublished(address,uint64,uint32,bytes,uint8)"),
    Rule("Кроссчейн-мосты", "Circle CCTP-compatible", "MessageSent(bytes)"),
    Rule("Кроссчейн-мосты", "Across-compatible", "FundsDeposited(bytes32,address,address,uint256,uint256,uint256,int64,uint32,bytes)"),
    Rule("Кредитные протоколы", "Aave-compatible", "Borrow(address,address,address,uint256,uint8,uint256,uint16)"),
    Rule("Кредитные протоколы", "Aave-compatible", "Supply(address,address,address,uint256,uint16)"),
    Rule("Кредитные протоколы", "Compound-compatible", "Borrow(address,uint256,uint256,uint256)"),
)

EVENT_RULES = {rule.fingerprint: rule for rule in RULES if rule.kind == "event"}
CALL_RULES = {rule.fingerprint: rule for rule in RULES if rule.kind == "call"}


class ProtocolRegistry:
    def __init__(self, labels: dict[str, dict] | None = None):
        self.labels = {address.lower(): value for address, value in (labels or {}).items()}

    def classify_address(self, address: str | None) -> tuple[str, str, str] | None:
        if not address:
            return None
        label = self.labels.get(address.lower())
        if not label:
            return None
        return label["category"], label["service"], label.get("confidence", "labelled_address")

    def classify_log(self, log: dict) -> Rule | None:
        topics = log.get("topics") or []
        return EVENT_RULES.get(topics[0].lower()) if topics else None

    def classify_call(self, call: dict) -> Rule | None:
        data = call.get("input") or ""
        return CALL_RULES.get(data[:10].lower()) if len(data) >= 10 else None
