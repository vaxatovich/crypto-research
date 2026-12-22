"""Optional export from the private v1.6 audit directory. Run outside the release workflow."""
import csv
import sys
from decimal import Decimal
from pathlib import Path

src = Path(sys.argv[1]) / "input"
dest = Path(sys.argv[2])
dest.mkdir(parents=True, exist_ok=True)

def read(name):
    with (src / (name + ".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write(name, rows):
    with (dest / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

balances = {}
for r in read("ethereum_balance_candidates"):
    balances[r["tx"]] = (r["pre_event_candidate_raw"], r["audit_status"])
for r in read("tron_external_reference_comparison"):
    amount = r["candidate_usdt"]
    if amount:
        units = Decimal(amount) * 10**6
        if units != int(units):
            raise ValueError(amount)
        amount = str(int(units))
    balances[r["tx"]] = (amount, r["provenance"] if amount else r["original_status"])

rows = []
for r in read("events_aggregate_reconciled"):
    value, method = balances.pop(r["transaction_hash"], ("", ""))
    r.update(balance_raw=value, method=method)
    rows.append(r)
if balances:
    raise ValueError("Orphaned balances")
write("events", rows)
write("supply", [{k: r[k] for k in ("date_utc","chain","token","circulating_usd","source","retrieved_at")}
                 for r in read("stablecoin_daily_supply_2020_2026")])
