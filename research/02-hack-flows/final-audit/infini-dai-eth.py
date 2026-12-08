"""Summarize DAI routes and explicitly matched WETH receipt transactions."""
import csv
import json
from collections import defaultdict
from pathlib import Path
import sys

base=Path(sys.argv[1])
evidence=json.loads((base/"infini-token-windows.json").read_text())
dai=evidence["windows"][1]
acct=dai["address"][2:]
anchor=dai["ends_utc"]-259200

def events(window):
    pages=window["pages"]
    queries={tuple(page["topics"]) for page in pages}
    assert len(queries)==2
    for query in queries:
        spans=sorted((p["first"],p["last"]) for p in pages if tuple(p["topics"])==query)
        assert spans[0][0]==window["first_block"] and spans[-1][1]==window["last_block"]
        assert all(a[1]+1==b[0] for a,b in zip(spans,spans[1:]))
    return {(x["transactionHash"],x["logIndex"]):x for page in pages for x in page["logs"]}.values()

def count(logs, account):
    credits,debits=[],[]
    for event in logs:
        n=int(event["data"],16)
        a,b=[event["topics"][i][-40:] for i in (1,2)]
        if n and a!=b:
            if b==account: credits.append((event,n))
            if a==account: debits.append((event,n))
    return credits,debits

def assert_balance(window, credits, debits):
    opening=int(window["balances"][str(window["first_block"]-1)])
    closing=int(window["balances"][str(window["last_block"])])
    assert opening+sum(n for _,n in credits)-sum(n for _,n in debits)==closing

credits,debits=count(events(dai),acct)
assert_balance(dai,credits,debits)
weth=json.loads((base/"infini-weth-window.json").read_text())["windows"][0]
assert weth["address"]==dai["address"] and weth["ends_utc"]==dai["ends_utc"]
wc,wd=count(events(weth),acct)
assert_balance(weth,wc,wd)
by_hash=defaultdict(int)
for event,n in wc:
    by_hash[event["transactionHash"]]+=n
withdrawals = {}
for receipt in json.loads((base/"infini-withdrawal-events.json").read_text()):
    assert "error" not in receipt and receipt["tx"] not in withdrawals
    withdrawals[receipt["tx"]] = sum(int(log["data"],16) for log in receipt["withdrawals"])
assert withdrawals.keys() == {event["transactionHash"] for event,_ in debits}
rows=[]
for event,n in sorted(debits,key=lambda item:(int(item[0]["blockNumber"],16),int(item[0]["logIndex"],16))):
    tx=event["transactionHash"]
    rows.append(dict(tx=tx,log_index=int(event["logIndex"],16),recipient="0x"+event["topics"][2][-40:],
        elapsed_seconds=int(event["blockTimestamp"],16)-anchor,dai_raw=n,
        same_tx_weth_in_raw=by_hash.pop(tx,""),
        same_tx_unwrap_gross_wei=withdrawals.pop(tx,"")))
out=Path(__file__).resolve().parent/"infini-dai-transfers.csv"
with out.open("w",newline="") as stream:
    w=csv.DictWriter(stream,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print("dai logs",len(rows),"distinct recipients",len({r["recipient"] for r in rows}))
print("weth matched",sum(int(r["same_tx_weth_in_raw"] or 0) for r in rows),"transactions",sum(bool(r["same_tx_weth_in_raw"]) for r in rows))
print("weth total in/out",sum(n for e,n in wc),sum(n for e,n in wd))
