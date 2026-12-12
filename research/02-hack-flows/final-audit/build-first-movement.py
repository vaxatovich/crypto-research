"""Reconcile token windows and export timing coverage without imputing missing events."""
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
evidence_root = Path(sys.argv[1])

def read(name):
    with (root / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def write(name, rows):
    with (root / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()

branches = []
sources = {
    "large-hacks-2023-orbit-windows.json": (2023, "430", "Orbit Bridge"),
    "large-hacks-2024-wazirx-window.json": (2024, "533", "WazirX"),
    "final-kelp-windows.json": (2026, "1204", "Kelp"),
}
for name, (year, row, case) in sources.items():
    candidates = [evidence_root / name, evidence_root / "synthesis-dec07" / name,
        evidence_root / "final-audit" / "final-evidence" / name]
    source = next((p for p in candidates if p.is_file()), candidates[0])
    for window in json.loads(source.read_text()):
        first, last = window["first_block"], window["last_block"]
        pages = window["pages"]
        queries = {tuple(p["topics"]) for p in pages}
        assert len(queries) == 2
        for query in queries:
            spans = sorted((p["first"], p["last"]) for p in pages if tuple(p["topics"]) == query)
            assert spans[0][0] == first and spans[-1][1] == last
            assert all(a[1] + 1 == b[0] for a, b in zip(spans, spans[1:]))
        events = {(x["transactionHash"], x["logIndex"]): x for p in pages for x in p["logs"]}
        addr = window["address"][2:].lower()
        ins, outs = [], []
        for x in events.values():
            sender, recipient = (x["topics"][i][-40:].lower() for i in (1, 2))
            if int(x["data"], 16) and sender != recipient:
                if recipient == addr:
                    ins.append(x)
                if sender == addr:
                    outs.append(x)
        assert ins
        def order(x):
            return int(x["blockNumber"], 16), int(x["logIndex"], 16)
        inbound = min(ins, key=order)
        outgoing = min(outs, key=order, default=None)
        start = int(inbound["blockTimestamp"], 16)
        end = int(window["ends_utc"])
        start_balance = int(window["balances"][str(first - 1)])
        end_balance = int(window["balances"][str(last)])
        inflow = sum(int(x["data"], 16) for x in ins)
        outflow = sum(int(x["data"], 16) for x in outs)
        assert start_balance + inflow - outflow == end_balance
        when = int(outgoing["blockTimestamp"], 16) if outgoing else None
        assert when is None or order(outgoing) > order(inbound)
        t80 = None
        if start_balance == 0 and len(ins) == 1:
            moved = 0
            for event in sorted(outs, key=order):
                moved += int(event["data"], 16)
                if 5 * moved >= 4 * inflow:
                    t80 = int(event["blockTimestamp"], 16) - start
                    break
        branches.append(dict(year=year, row=row, incident=case, branch=window["name"],
            token_contract=window["token"], receiver=window["address"],
            receipt_utc=utc(start), receipt_tx=inbound["transactionHash"],
            first_out_utc=utc(when) if when is not None else "",
            first_out_tx=outgoing["transactionHash"] if outgoing else "",
            first_out_seconds_from_receipt=when-start if when is not None else "",
            time_to_80pct_seconds_on_single_funded_address=t80 if t80 is not None else "",
            right_censor_seconds=end-start if when is None else "",
            end_utc=utc(end), inflow_raw=inflow, outflow_raw=outflow,
            start_balance_raw=start_balance, end_balance_raw=end_balance, source=name))
write("verified-token-branches.csv", branches)

ledger = read("early-window-ledger.csv")
by_case = {}
for branch in branches:
    by_case.setdefault((str(branch["year"]), branch["row"]), []).append(branch)
result = []
for incident in ledger:
    key = incident["year"], incident["row"]
    covered = by_case.get(key, [])
    observed = incident["earliest_observed_seconds"]
    basis = incident["time_basis"]
    # Orbit's earliest verified incident withdrawal predates the selected USDC receipt.
    if key == ("2023", "430"):
        first_receipt = min(b["receipt_utc"] for b in covered)
        first_send = min(b["first_out_utc"] for b in covered if b["first_out_utc"])
        observed = str(int((datetime.fromisoformat(first_send) - datetime.fromisoformat(first_receipt)).total_seconds()))
    status = "unknown"
    if observed:
        status = "observed_upper_bound"
    elif basis == "same_block_after_withdrawal":
        status = "same_block_seconds_unknown"
    if incident["observed_destination"] == "Возврат проекту":
        status = "return_upper_bound"
    result.append(dict(year=key[0], row=key[1], incident=incident["incident"],
        timing_status=status, observed_seconds_from_reported_anchor=observed,
        anchor_scope="first_verified_incident_withdrawal" if key in (("2023","430"),("2022","1059"))
            else ("as_documented_in_source" if basis else ""),
        observed_destination=incident["observed_destination"], exact_first_incident_wide="unresolved",
        verified_token_windows=len(covered), within_withdrawal_tx=incident["in_withdrawal_tx"],
        evidence_source=incident["evidence_source"]))
write("first-movement-ledger.csv", result)

annual = []
statuses = ("observed_upper_bound", "same_block_seconds_unknown", "return_upper_bound", "unknown")
for year in range(2020, 2027):
    cohort = [r for r in result if int(r["year"]) == year]
    counts = Counter(r["timing_status"] for r in cohort)
    assert sum(counts[k] for k in statuses) == len(cohort)
    annual.append(dict(year=year,included=len(cohort), **{key:counts[key] for key in statuses},
        verified_token_windows=sum(r["verified_token_windows"] for r in cohort),
        exact_incident_wide=0))
write("annual-first-movement-coverage.csv", annual)
