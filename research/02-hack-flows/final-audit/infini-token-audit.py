"""Reconcile Infini ERC-20 balances and classify the first tracked USDC movement."""
import json
from pathlib import Path
import sys
from datetime import datetime, timezone
from decimal import Decimal

d=json.loads(Path(sys.argv[1]).read_text())
anchor=int(datetime.fromisoformat(d["anchor"]["timestamp"]).timestamp())
summary=[]
for w in d["windows"]:
    a=w["address"][2:]
    pages=w["pages"]
    directions={tuple(p["topics"]) for p in pages}
    assert len(directions)==2
    for direction in directions:
        spans=sorted((p["first"],p["last"]) for p in pages if tuple(p["topics"])==direction)
        assert spans[0][0]==w["first_block"] and spans[-1][1]==w["last_block"]
        assert all(x[1]+1==y[0] for x,y in zip(spans,spans[1:]))
    events={(e["transactionHash"],e["logIndex"]):e for p in pages for e in p["logs"]}
    def raw(e):return int(e["data"],16)
    incoming=[e for e in events.values() if e["topics"][2][-40:]==a and e["topics"][1][-40:]!=a and raw(e)]
    outgoing=[e for e in events.values() if e["topics"][1][-40:]==a and e["topics"][2][-40:]!=a and raw(e)]
    initial=int(w["balances"][str(w["first_block"]-1)])
    ending=int(w["balances"][str(w["last_block"])])
    total_in,total_out=map(lambda s:sum(map(raw,s)),(incoming,outgoing))
    assert initial+total_in-total_out==ending
    first=min(outgoing,key=lambda e:(int(e["blockNumber"],16),int(e["logIndex"],16)))
    elapsed=int(first["blockTimestamp"],16)-anchor
    source_ids={r["transactionHash"] for r in d["source_receipts"]}
    source=sum(raw(e) for e in incoming if e["transactionHash"] in source_ids)
    result=dict(asset=w["name"],initial_raw=initial,incoming_raw=total_in,outgoing_raw=total_out,
        ending_raw=ending,source_receipts_in_raw=source,first_out_raw=raw(first),
        first_out_seconds=elapsed,first_out_tx=first["transactionHash"],first_out_to="0x"+first["topics"][2][-40:])
    summary.append(result)
Path(__file__).with_name("infini-token-summary.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(summary))
