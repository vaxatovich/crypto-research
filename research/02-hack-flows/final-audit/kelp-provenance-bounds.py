"""Minimum attributable rsETH per destination under chronological mixing."""
import csv
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
source = Path(sys.argv[1])
prior = list(csv.DictReader((root / "kelp-next-hop-edges.csv").open()))
rows = []
for name in ("kelp-next-windows.json", "kelp-26k-window.json"):
    for w in json.loads((source / name).read_text()):
        assert "error" not in w
        pages = w["pages"]
        directions = {tuple(p["topics"]) for p in pages}
        assert len(directions) == 2
        for direction in directions:
            bounds = sorted((p["first"], p["last"]) for p in pages if tuple(p["topics"]) == direction)
            assert bounds[0][0] == w["first_block"] and bounds[-1][1] == w["last_block"]
            assert all(a[1] + 1 == b[0] for a, b in zip(bounds, bounds[1:]))
        addr = w["address"]
        known = {(r["transaction"],int(r["log_index"])):int(r["amount_raw"])
            for r in prior if r["destination"] == addr}
        logs = {}
        for p in pages:
            for e in p["logs"]:
                k = e["transactionHash"],int(e["logIndex"],16)
                assert k not in logs or logs[k] == e
                logs[k] = e
        events = []
        for key,e in sorted(logs.items(),key=lambda x:(int(x[1]["blockNumber"],16),x[0][1])):
            a,b = ("0x"+e["topics"][i][-40:] for i in (1,2))
            n = int(e["data"],16)
            if n and a != b:
                assert addr in (a,b)
                events.append((b,n,known.get(key,0)))
                if key in known:
                    assert b == addr and known[key] == n
        assert known.keys() <= logs.keys()
        opening,closing = [int(w["balances"][str(b)]) for b in (w["first_block"]-1,w["last_block"])]
        assert opening + sum(n if b==addr else -n for b,n,t in events) == closing
        for target in sorted({b for b,n,t in events} | {addr}):
            tagged,other,minimum = 0,opening,0
            for b,n,t in events:
                if b==addr:
                    tagged += t
                    other += n-t
                else:
                    assert tagged+other >= n
                    used_tagged = max(0,n-other) if b==target else min(n,tagged)
                    tagged -= used_tagged
                    other -= n-used_tagged
                    if b==target:
                        minimum += used_tagged
            if target==addr:
                minimum=tagged
            if minimum:
                rows.append(dict(address=addr,destination=target,
                    metric="end_balance" if target==addr else "outgoing",
                    linked_in_raw=sum(known.values()),min_linked_raw=minimum,evidence=name))

with (root / "kelp-provenance-bounds.csv").open("w",newline="") as f:
    writer=csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
