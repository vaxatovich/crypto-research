"""Link verified destination receipts and count each original lot once."""
import csv
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
research = Path(sys.argv[1])
base = research / "synthesis-dec07"

def logs(window):
    unique = {}
    for page in window["pages"]:
        for event in page["logs"]:
            key = event["transactionHash"], event["logIndex"]
            assert key not in unique or unique[key] == event
            unique[key] = event
    return [e for e in unique.values() if int(e["data"], 16) > 0]

def amount(event):
    return int(event["data"], 16)

def parties(event):
    return [log[-40:] for log in event["topics"][1:3]]

def write(name, rows):
    with (root / name).open("w", encoding="utf-8", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

path = "final-audit/final-evidence/final-kelp-windows.json"
first, second = json.loads((research / path).read_text())
a, b = first["address"][2:], second["address"][2:]
assert first["token"] == second["token"] and first["ends_utc"] == second["ends_utc"]
first_events = logs(first)
second_events = logs(second)
origin = [e for e in first_events if parties(e)[1] == a]
first_outs = [e for e in first_events if parties(e)[0] == a]
inbound = [e for e in second_events if parties(e)[1] == b]
assert len(origin) == len(inbound) == 1
assert [e for e in first_outs if parties(e) == [a, b]] == inbound
second_outs = [e for e in second_events if parties(e)[0] == b]
total = amount(origin[0])
linked = amount(inbound[0])
assert sum(map(amount, first_outs)) == total and sum(map(amount, second_outs)) == linked
assert len({parties(e)[1] for e in second_outs}) == 1
for w in (first, second):
    assert all(int(v) == 0 for v in w["balances"].values())

edges = []
for stage, group in ((1, first_outs), (2, second_outs)):
    for e in group:
        src, dst = parties(e)
        edges.append(dict(incident="Kelp", stage=stage, asset="rsETH",
            tx=e["transactionHash"], log_index=int(e["logIndex"], 16), sender="0x"+src,
            recipient="0x"+dst, amount_raw=amount(e), evidence=path))
write("linked-route-edges.csv", edges)

ronin_path = "synthesis-dec07/ronin-2022-72h.json"
ronin = json.loads((research / ronin_path).read_text())
tokens = ronin["main"]["history"]["tokentx"]
a = ronin["address"].lower()
source = [e for e in tokens if e["to"].lower() == a]
forward = [e for e in tokens if e["from"].lower() == a]
assert len(source) == 1
ronin_total = int(source[0]["value"])
ronin_linked = sum(int(e["usdc_raw"]) for e in ronin["swaps"])
assert sum(int(e["value"]) for e in forward) == ronin_linked == ronin_total

def partition(year, case, asset, denom, numerator, category, source):
    assert 0 <= numerator <= denom
    return dict(year=year, incident=case, asset=asset, initial_raw=denom,
        linked_to_destination_raw=numerator, other_or_unresolved_raw=denom-numerator,
        linked_pct=f"{100 * numerator / denom:.4f}", destination=category, evidence=source)

rows = [
    partition(2022,"Ronin","USDC",ronin_total,ronin_linked,"DEX swap",ronin_path),
    partition(2026,"Kelp","rsETH",total,linked,"Aave reserve",path),
]
write("verified-route-partitions.csv", rows)
