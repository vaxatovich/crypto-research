"""Offline replication of the study. Python 3.10+, standard library only."""
import argparse
import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent

BILLION = 10**9
SEGMENTS = ("ethereum_USDT", "ethereum_USDC", "tron_USDT")
FREEZE = {"AddedBlackList(address)", "Blacklisted(address)"}
RELEASE = {"RemovedBlackList(address)", "UnBlacklisted(address)"}
BURN = "DestroyedBlackFunds(address,uint256)"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(data, name):
    with (data / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def write(out, name, rows):
    with (out / name).open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def segment(row):
    return row["chain"] + "_" + row["token"]


def calculate(data):
    days = [str(date(2020, 1, 1) + timedelta(days=i)) for i in range(2496)]
    supply = {}
    for r in read(data, "supply.csv"):
        key = segment(r), r["date_utc"]
        check(key not in supply and D(r["circulating_usd"]) > 0, str(key))
        supply[key] = D(r["circulating_usd"]) / BILLION
    check(set(supply) == {(s, d) for s in SEGMENTS for d in days}, "Supply coverage")
    rows = read(data, "events.csv")
    check(len({r["transaction_hash"] for r in rows}) == len(rows), "Duplicate hash")
    rows.sort(key=lambda r: (r["chain"], int(r["block_number"]), int(r["log_index"])))
    active, first = set(), {}
    daily, totals, largest = Counter(), Counter(), Counter()
    money, repeats, conditional = 0, 0, 0
    for r in rows:
        s, addr, op = segment(r), r["wallet_hex"], r["event"]
        key = s, addr
        t = datetime.fromisoformat(r["timestamp_utc"])
        day = str(t.date())
        check((s, day) in supply, day)
        if op in FREEZE:
            daily[s, day] += 1
            totals["freezes"] += 1
            raw = r["balance_raw"]
            amount = int(raw or 0)
            check(amount >= 0, "Negative balance")
            totals["known"] += int(bool(raw))
            money += amount
            if r["method"] in ("mass", "pilot"):
                conditional += amount
            if key in active:
                repeats += amount
                totals["repeat"] += 1
            active.add(key)
            if s.startswith("ethereum") and "2026-01" <= day[:7] <= "2026-10":
                check(bool(raw), "Missing Ethereum balance")
                largest[addr] += amount
                if s == "ethereum_USDC":
                    totals["usdc_2026"] += 1
                    totals["zero_usdc"] += int(amount == 0)
            if key not in first and day <= "2025-10-30":
                first[key] = dict(segment=s, address=addr, start=t, freeze_tx=r["transaction_hash"],
                                  balance_raw=raw, release_seconds=None, release_tx="", burn_tx="")
            continue
        check(op in RELEASE or op == BURN, op)
        totals["releases" if op in RELEASE else "burn_events"] += 1
        if op in RELEASE:
            active.discard(key)
        case = first.get(key)
        if not case or case["release_tx"] or t - case["start"] > timedelta(days=365):
            continue
        if op in RELEASE:
            case["release_tx"] = r["transaction_hash"]
            case["release_seconds"] = int((t - case["start"]).total_seconds())
        elif int(r["destroyed_units_raw"]) > 0 and not case["burn_tx"]:
            case["burn_tx"] = r["transaction_hash"]

    cases = list(first.values())
    times = [c["release_seconds"] / 86400 for c in cases if c["release_tx"]]
    positive = [c for c in cases if c["segment"] == "ethereum_USDT" and int(c["balance_raw"]) > 0]
    summary = dict(totals, events=len(rows), usd=str(D(money)/10**6),
                   without_repeats=str(D(money-repeats)/10**6),
                   without_conditional=str(D(money-conditional)/10**6),
                   largest_address=max(largest, key=largest.get),
                   largest_pct=round(max(largest.values())*100/sum(largest.values()), 4),
                   cohort=len(cases), released365=len(times), median_days=round(statistics.median(times), 3) if times else None,
                   released7=sum(t <= 7 for t in times), released30=sum(t <= 30 for t in times),
                   both=sum(bool(c["burn_tx"] and c["release_tx"]) for c in cases),
                   eth_usdt_positive=len(positive), burned=sum(bool(c["burn_tx"]) for c in positive))
    rates = []
    for year in range(2020, 2027):
        dates = [d for d in days if d.startswith(str(year)) and d[5:7] <= "10"]
        for name in ("all", *SEGMENTS):
            group = SEGMENTS if name == "all" else [name]
            amounts = [sum(supply[s, d] for s in group) for d in dates]
            counts = [sum(daily[s, d] for s in group) for d in dates]
            avg = statistics.mean(amounts)
            rates.append(dict(year=year, segment=name, freezes=sum(counts), mean_bn=avg,
                              per_bn=sum(counts)/avg, daily_sum=sum(n/v for n,v in zip(counts, amounts)),
                              drop_peak=(sum(counts)-max(counts))/avg))
    def rate(y, s="all"):
        return next(r for r in rates if r["year"] == y and r["segment"] == s)
    a, b = rate(2023), rate(2026)
    def tron(y):
        return rate(y, "tron_USDT")["freezes"] / rate(y)["mean_bn"]
    summary["rate_factor"] = str(round(b["per_bn"]/a["per_bn"], 4))
    summary["tron_contribution_pct"] = str(round(100*(tron(2026)-tron(2023))/(b["per_bn"]-a["per_bn"]), 3))
    return summary, rates, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Local snapshot folder containing data/, SHA256SUMS and expected.json")
    args = parser.parse_args()
    root = args.snapshot.resolve()
    check(not root.is_relative_to(ROOT), "Keep the snapshot outside this module")
    allowed = {"data/events.csv", "data/supply.csv", "expected.json"}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        check(name in allowed, "Unexpected or repeated path")
        allowed.remove(name)
        check(hashlib.sha256((root/name).read_bytes()).hexdigest() == digest, "Checksum mismatch: "+name)
    check(not allowed, "Incomplete checksum manifest")
    result, rates, cases = calculate(root / "data")
    check(result == json.loads((root/"expected.json").read_text()), "Unexpected metrics")
    out = root / "results"
    out.mkdir(exist_ok=True)
    write(out, "rates.csv", rates)
    write(out, "cohort.csv", cases)
    report = json.dumps(result, indent=2, sort_keys=True)
    (out/"summary.json").write_text(report+chr(10), encoding="utf8")
    print(report)
    print("PASS - snapshot checksums and expected metrics match.")


if __name__ == "__main__":
    main()
