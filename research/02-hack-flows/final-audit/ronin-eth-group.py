"""Reconcile the Ronin three-address ETH balance with internal edges removed."""
import csv
import json
from pathlib import Path
import sys

path = Path(sys.argv[1])
data = json.loads(path.read_text())
main = data["address"].lower()
accounts = {main: data["main"], **data["secondary_addresses"]}
internal = {}
seen_in, seen_out = set(), set()
for address, account in accounts.items():
    for entry in account["history"]["txlist"]:
        sender, recipient = entry["from"].lower(), entry["to"].lower()
        amount = int(entry["value"])
        if amount and sender in accounts and recipient in accounts:
            key = entry["hash"]
            assert key not in internal or internal[key] == amount
            internal[key] = amount
            if address == sender:
                seen_out.add(key)
            if address == recipient:
                seen_in.add(key)

assert seen_in == seen_out == internal.keys()

def across(key):
    return sum(int(account[key]) for account in accounts.values())

swaps = {}
for address, acct in accounts.items():
    for e in acct["history"]["txlistinternal"]:
        tx = e["transactionHash"]
        if e["to"].lower() == address and int(e["value"]):
            assert tx not in swaps
            swaps[tx] = int(e["value"])
expected = {e["hash"]: int(e["eth_wei"]) for e in data["swaps"]}
assert all(swaps.get(key) == value for key, value in expected.items())
assert sum(swaps.values()) - sum(expected.values()) == 173600 * 10**18
flow = sum(internal.values())
incoming = across("eth_in_wei") - flow
outgoing = across("eth_out_wei") - flow
opening, closing, fees = map(across, ("eth_start_wei", "eth_end_wei", "fees_wei"))
assert incoming == sum(swaps.values()) and outgoing == 0
assert opening + incoming - outgoing - fees == closing
row = dict(incident="Ronin", start_epoch=data["start_time"], end_epoch=data["end_time"],
    scoped_addresses=len(accounts), opening_wei=opening, theft_eth_wei=incoming-sum(expected.values()),
    swap_proceeds_wei=sum(expected.values()), internal_transfers_excluded_wei=flow,
    external_outgoing_wei=outgoing, fees_wei=fees, closing_wei=closing)
with Path(__file__).with_name("ronin-eth-group-72h.csv").open("w", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=list(row))
    writer.writeheader()
    writer.writerow(row)
print(row)
