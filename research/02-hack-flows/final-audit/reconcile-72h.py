"""Reconcile address-level token balances and the Ronin first-receiver ETH account."""
import csv
import json
from pathlib import Path
import sys

research = Path(sys.argv[1])
out = Path(__file__).resolve().parent
s = research / "synthesis-dec07"
inputs = {
    "large-hacks-2020-dai-window.json": 2020,
    "large-hacks-2021-token-windows.json": 2021,
    "large-hacks-2022-token-windows.json": 2022,
    "large-hacks-2023-token-windows.json": 2023,
    "large-hacks-2023-orbit-windows.json": 2023,
    "large-hacks-2024-wazirx-window.json": 2024,
    "final-audit/final-evidence/final-kelp-windows.json": 2026,
}
for suffix in ("kucoin-usdt", "harvest-usdc", "harvest-usdt", "lendf-imbtc", "lendf-wbtc"):
    inputs[f"large-hacks-2020-resolved-{suffix}.json"] = 2020

def value(log):
    if isinstance(log, list):
        tx, idx, block, sender, recipient, raw = log
        return tx, int(idx), int(block), sender, recipient, int(raw)
    return (log["transactionHash"], int(log["logIndex"], 16), int(log["blockNumber"], 16),
            log["topics"][1][-40:], log["topics"][2][-40:], int(log["data"], 16))

rows = []
for path, year in inputs.items():
    file = (research if path.startswith("final-audit") else s) / path
    data = json.loads(file.read_text())
    windows = data if isinstance(data, list) else data.get("windows", [data.get("window")])
    for w in windows:
        first, last = w["first_block"], w["last_block"]
        address = w["address"][2:].lower()
        by_query = {}
        events = {}
        for page in w["pages"]:
            by_query.setdefault(tuple(page["topics"]), []).append((page["first"], page["last"]))
            for log in page["logs"]:
                event = value(log)
                key = event[:2]
                assert event[2] in range(page["first"], page["last"] + 1)
                assert key not in events or events[key] == event
                events[key] = event
        assert len(by_query) == 2
        for bounds in by_query.values():
            spans = sorted(bounds)
            assert spans[0][0] == first and spans[-1][1] == last
            assert all(a[1]+1 == b[0] for a, b in zip(spans, spans[1:])), w["name"]
        movements = [x for x in events.values() if x[5] and x[3].lower() != x[4].lower()]
        ins = [x for x in movements if x[4].lower() == address]
        outs = [x for x in movements if x[3].lower() == address]
        incoming, outgoing = (sum(x[5] for x in group) for group in (ins, outs))
        opening = int(w["balances"][str(first - 1)])
        closing = int(w["balances"][str(last)])
        assert opening + incoming - outgoing == closing, w["name"]
        rows.append(dict(year=year, branch=w["name"], asset=w.get("token", "0x6b175474e89094c44da98b954eedeac495271d0f"), address=w["address"],
            start_block=first, end_block=last, window_end_utc_epoch=w["ends_utc"],
            opening_raw=opening, incoming_raw=incoming, outgoing_raw=outgoing,
            fee_raw="", closing_raw=closing, incoming_events=len(ins), outgoing_events=len(outs),
            attribution="address_token_gross_only", evidence=str(file.relative_to(research))))
ronin_file = s / "ronin-2022-72h.json"
ronin = json.loads(ronin_file.read_text())
main = ronin["main"]
opening, incoming, outgoing, fee, closing = (
    int(main[key]) for key in ("eth_start_wei", "eth_in_wei", "eth_out_wei", "fees_wei", "eth_end_wei")
)
assert opening + incoming - outgoing - fee == closing
rows.append(dict(year=2022, branch="ronin_first_receiver_eth", asset="ETH", address=ronin["address"],
    start_block=ronin["start_block"], end_block=ronin["end_block"], window_end_utc_epoch=ronin["end_time"],
    opening_raw=opening, incoming_raw=incoming, outgoing_raw=outgoing, fee_raw=fee, closing_raw=closing,
    incoming_events="", outgoing_events="", attribution="address_native_gross_only",
    evidence=str(ronin_file.relative_to(research))))
with (out / "reconciled-72h-balances.csv").open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(len(rows))
