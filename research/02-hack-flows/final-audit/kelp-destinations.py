"""Reconcile Kelp receivers against the original rsETH distribution."""
import csv
import json
from pathlib import Path
import sys

def events(w):
    return {(e["transactionHash"], e["logIndex"]): e for p in w["pages"] for e in p["logs"]}

def sender(e):
    return "0x" + e["topics"][1][-40:]

def recipient(e):
    return "0x" + e["topics"][2][-40:]

def amount(e):
    return int(e["data"], 16)

first, second = json.loads(Path(sys.argv[1]).read_text())
additional = json.loads(Path(sys.argv[2]).read_text())
source = {
    recipient(e): (k, amount(e))
    for k, e in events(first).items()
    if sender(e) == first["address"] and amount(e)
}
assert len(source) == 7 and sum(n for _, n in source.values()) == 116500 * 10**18
assert {w["address"] for w in [second, *additional]} == source.keys()
reserve = "0x2d62109243b87c4ba3ee7ba1d91b0dd0a074d7b1"
rows = []
for w in [second, *additional]:
    address = w["address"]
    key, allocation = source[address]
    row = dict(receiver=address, original_transfer=key[0], allocation_raw=allocation,
        to_aave_reserve_raw="", other_out_raw="", end_balance_raw="", status="query_incomplete")
    rows.append(row)
    if "error" in w or any("logs" not in p for p in w["pages"]):
        continue
    assert w["token"] == first["token"] and w["ends_utc"] == first["ends_utc"]
    assert w["first_block"] == first["first_block"] and w["last_block"] == first["last_block"]
    for direction in {tuple(p["topics"]) for p in w["pages"]}:
        spans = sorted((p["first"], p["last"]) for p in w["pages"] if tuple(p["topics"]) == direction)
        assert spans[0][0] == w["first_block"] and spans[-1][1] == w["last_block"]
        assert all(a[1]+1 == b[0] for a,b in zip(spans,spans[1:]))
    balances = w["balances"]
    try:
        opening, closing = (int(balances[str(b)]) for b in (w["first_block"]-1, w["last_block"]))
    except (ValueError, KeyError):
        continue
    e = events(w)
    assert amount(e[key]) == allocation and recipient(e[key]) == address
    incoming = sum(amount(x) for x in e.values() if recipient(x) == address and sender(x) != address)
    out = [x for x in e.values() if sender(x) == address and recipient(x) != address]
    outgoing = sum(map(amount,out))
    assert opening + incoming - outgoing == closing
    row["status"] = "mixed_funds" if opening or incoming != allocation else "reconciled"
    if row["status"] == "reconciled":
        reserve_raw = sum(amount(e) for e in out if recipient(e) == reserve)
        row.update(to_aave_reserve_raw=reserve_raw, other_out_raw=outgoing-reserve_raw, end_balance_raw=closing)

with Path(__file__).with_name("kelp-destinations-72h.csv").open("w", newline="") as file:
    writer=csv.DictWriter(file,fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
for r in rows:
    print(r["receiver"],r["status"],*[int(r[k])//10**18 if r[k]!="" else "-" for k in ("allocation_raw","to_aave_reserve_raw","other_out_raw","end_balance_raw")])
