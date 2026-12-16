"""Build per-incident evidence and annual bounds from the audited cohort."""
from collections import Counter
import csv
from pathlib import Path

root = Path(__file__).resolve().parent

def read(name):
    with (root / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def write(name, items):
    with (root / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)

cohort = read("crypto-hacks-strict-subset.csv")
keys = {(r["year"], r["snapshot_row"]) for r in cohort}
indexed = {}
for event in read("early-evidence.csv"):
    key = (event["year"], event["row"])
    assert key in keys, key
    indexed.setdefault(key, []).append(event)

ledger = []
for case in cohort:
    key = (case["year"], case["snapshot_row"])
    events = indexed.get(key, [])
    after = [e for e in events if e["time_basis"] == "observed_after_withdrawal"]
    first = min(after, key=lambda e: int(e["seconds"]), default=None)
    same_block = next((e for e in events if e["time_basis"] == "same_block_after_withdrawal"), None)
    positive = (first and int(first["seconds"]) <= 1200) or same_block
    evidence = same_block or first or {}
    lower = "observed" if positive else "unknown"
    ledger.append(dict(year=key[0], row=key[1], incident=case["name"],
        movement_by_20min=lower, earliest_observed_seconds=evidence.get("seconds", ""),
        time_basis=evidence.get("time_basis", ""),
        observed_destination=evidence.get("destination", ""),
        first_move_incident_wide="unresolved",
        in_withdrawal_tx=int(any(e["time_basis"] == "within_withdrawal_transaction" for e in events)),
        full_20min_window="unverified", evidence_source=evidence.get("source", "")))

write("early-window-ledger.csv", ledger)
annual = []
for year in range(2020, 2027):
    group = [r for r in ledger if int(r["year"]) == year]
    counts = Counter(r["movement_by_20min"] for r in group)
    n = len(group)
    assert counts["observed"] + counts["unknown"] == n
    annual.append(dict(year=year, included=n,
        documented_by_20min=counts["observed"], unresolved=counts["unknown"],
        documented_lower_bound_pct=f'{100 * counts["observed"] / n:.2f}',
        incident_wide_first_destination_classified=0))
write("annual-early-window-coverage.csv", annual)
