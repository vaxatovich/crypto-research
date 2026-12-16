"""Group attributable rsETH destinations before the first unrelated credit."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
evidence = Path(sys.argv[1])
windows = json.loads((evidence / "kelp-six-windows.json").read_text())
windows += json.loads((evidence / "final-kelp-windows.json").read_text())[1:]
initial = json.loads((evidence / "final-kelp-windows.json").read_text())[0]["address"]

def address(event, index):
    return "0x" + event["topics"][index][-40:]

def event_order(event):
    return int(event["blockNumber"], 16), int(event["logIndex"], 16)

rows = []
totals = defaultdict(int)
unknown = 0
for window in windows:
    assert all("logs" in p for p in window["pages"])
    account = window["address"]
    assert int(window["balances"][str(window["first_block"]-1)]) == 0
    logset = {(e["transactionHash"],e["logIndex"]):e for p in window["pages"] for e in p["logs"]}
    events = sorted((e for e in logset.values()
        if int(e["data"],16) and address(e,1)!=address(e,2)), key=event_order)
    credits = [e for e in events if address(e,2)==account and address(e,1)==initial]
    assert len(credits) == 1
    remaining = 0
    mixed = False
    for event in events:
        amount = int(event["data"],16)
        if address(event,2) == account:
            if event == credits[0]:
                remaining += amount
            else:
                mixed = True
        elif not mixed:
            assert address(event,1)==account and remaining >= amount
            remaining -= amount
            dest = address(event,2)
            totals[dest] += amount
            rows.append(dict(source=account,destination=dest,
                transaction=event["transactionHash"],log_index=int(event["logIndex"],16),
                amount_raw=amount))
    if not mixed:
        assert remaining == int(window["balances"][str(window["last_block"])])
    unknown += remaining

assert sum(totals.values()) + unknown == 116500 * 10**18
def write(name, items):
    with (root / name).open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)
write("kelp-next-hop-edges.csv", rows)
write("kelp-next-hop-totals.csv",
    [dict(destination=k, amount_raw=v) for k,v in sorted(totals.items())] +
    [dict(destination="unresolved_provenance_after_mixing", amount_raw=unknown)])

downstream = json.loads((evidence / "kelp-next-windows.json").read_text())
summary = []
for window in downstream:
    account = window["address"]
    assert len({tuple(p["topics"]) for p in window["pages"]}) == 2
    for query in {tuple(p["topics"]) for p in window["pages"]}:
        spans = sorted((p["first"],p["last"]) for p in window["pages"] if tuple(p["topics"])==query)
        assert spans[0][0] == window["first_block"] and spans[-1][1] == window["last_block"]
        assert all(a[1]+1 == b[0] for a,b in zip(spans,spans[1:]))
    unique = {(e["transactionHash"],int(e["logIndex"],16)):e
        for p in window["pages"] for e in p["logs"]}
    attributable = [r for r in rows if r["destination"] == account]
    for r in attributable:
        found = unique[r["transaction"], r["log_index"]]
        assert address(found,2) == account and int(found["data"],16) == r["amount_raw"]
    tagged = sum(r["amount_raw"] for r in attributable)
    opening,closing = [int(window["balances"][str(b)]) for b in (window["first_block"]-1,window["last_block"])]
    ins = outs = returned = 0
    target = "0x85d456b2dff1fd8245387c0bfb64dfb700e98ef3"
    for event in unique.values():
        a,b = address(event,1),address(event,2)
        if a==b: continue
        raw = int(event["data"],16)
        if b==account: ins += raw
        if a==account:
            outs += raw
            if b==target: returned += raw
    assert opening + ins - outs == closing and tagged <= ins
    summary.append(dict(account=account, linked_in_raw=tagged, opening_raw=opening, gross_in_raw=ins,
        gross_out_raw=outs, closing_raw=closing, origin_address_gross_in_raw=returned,
        min_linked_to_origin_raw=max(0,tagged-(outs-returned)-closing),
        min_linked_remaining_raw=max(0,tagged-outs)))
write("kelp-downstream-72h.csv",summary)
