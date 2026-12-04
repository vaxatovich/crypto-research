from dataclasses import asdict, dataclass, field
from typing import Any


def normalize_address(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.lower()
    if not value.startswith("0x") or len(value) != 42:
        raise ValueError(f"invalid EVM address: {value}")
    int(value[2:], 16)
    return value


def normalize_hash(value: str) -> str:
    value = value.lower()
    if not value.startswith("0x") or len(value) != 66:
        raise ValueError(f"invalid transaction hash: {value}")
    int(value[2:], 16)
    return value


@dataclass(frozen=True)
class Incident:
    incident_id: str
    chain_id: int
    start_timestamp: int
    horizon_hours: int = 72
    seed_addresses: tuple[str, ...] = ()
    seed_transactions: tuple[str, ...] = ()
    name: str | None = None
    source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.incident_id.strip():
            raise ValueError("incident_id is required")
        if self.chain_id <= 0 or self.start_timestamp <= 0 or self.horizon_hours <= 0:
            raise ValueError("chain_id, start_timestamp and horizon_hours must be positive")
        object.__setattr__(self, "seed_addresses", tuple(normalize_address(v) for v in self.seed_addresses))
        object.__setattr__(self, "seed_transactions", tuple(normalize_hash(v) for v in self.seed_transactions))

    @property
    def end_timestamp(self) -> int:
        return self.start_timestamp + self.horizon_hours * 3600

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Incident":
        return cls(
            incident_id=str(value["incident_id"]),
            chain_id=int(value["chain_id"]),
            start_timestamp=int(value["start_timestamp"]),
            horizon_hours=int(value.get("horizon_hours", 72)),
            seed_addresses=tuple(value.get("seed_addresses", ())),
            seed_transactions=tuple(value.get("seed_transactions", ())),
            name=value.get("name"),
            source_ids=tuple(value.get("source_ids", ())),
        )


@dataclass(frozen=True)
class Observation:
    incident_id: str
    chain_id: int
    transaction_hash: str
    block_number: int
    timestamp: int
    category: str
    service: str
    evidence_type: str
    contract: str | None = None
    selector_or_topic: str | None = None
    confidence: str = "direct_onchain"
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
