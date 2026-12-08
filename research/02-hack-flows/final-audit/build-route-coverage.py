"""Summarize documented route evidence against the working incidence cohort."""
from collections import defaultdict
import csv
from pathlib import Path

root = Path(__file__).resolve().parent

def read(name):
    with (root / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

cohort = {(int(r["year"]),r["snapshot_row"]) for r in read("crypto-hacks-strict-subset.csv")}
assert len(cohort) == 139
events = read("early-evidence.csv") + read("additional-route-evidence.csv")
grouped = defaultdict(set)
for event in events:
    y,r = int(event["year"]),event["row"]
    assert (y,r) in cohort
    if event["time_basis"] != "within_withdrawal_transaction":
        grouped[y,event["destination"]].add(r)
categories = sorted({c for y,c in grouped})
rows=[]
for y in range(2020,2027):
    n = sum(yr==y for yr,_ in cohort)
    observed = set().union(*(grouped[y,c] for c in categories))
    for c in categories:
        k=len(grouped[y,c])
        rows.append(dict(year=y,destination=c,included=n,documented_cases=k,
            documented_min_pct=f"{100*k/n:.2f}" if k else "",
            coverage_without_any_listed_evidence=n-len(observed)))
with (root / "annual-route-evidence.csv").open("w",encoding="utf-8",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
