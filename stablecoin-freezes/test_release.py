"""Generate a fictitious study in a temporary directory. No provider records."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from reproduce import SEGMENTS, calculate


def save(path, fields, rows):
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields.split())
        writer.writerows(rows)


class Replication(unittest.TestCase):
    def test_demo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            save(data / "supply.csv", "date_utc chain token circulating_usd",
                 ((date(2020, 1, 1) + timedelta(days=i), *s.split("_"), 10**9)
                  for i in range(2496) for s in SEGMENTS))
            f = "AddedBlackList(address)"
            rows = [
                ("2023-01-01", "ethereum", "USDT", f, "A", "1000000", ""),
                ("2023-01-02", "ethereum", "USDT", "DestroyedBlackFunds(address,uint256)", "A", "", "1000000"),
                ("2023-01-03", "ethereum", "USDT", "RemovedBlackList(address)", "A", "", ""),
                ("2026-01-01", "tron", "USDT", f, "B", "", ""),
                ("2026-01-02", "ethereum", "USDC", "Blacklisted(address)", "C", "0", ""),
                ("2026-01-03", "ethereum", "USDT", f, "A", "3000000", ""),
                ("2026-01-04", "ethereum", "USDT", f, "A", "3000000", ""),
            ]
            save(data / "events.csv",
                 "timestamp_utc chain token event wallet_hex balance_raw destroyed_units_raw transaction_hash block_number log_index method",
                 ((d+"T00:00:00+00:00", *r, "test"+str(i), i+1, 0, "demo")
                  for i, (d, *r) in enumerate(rows)))
            summary, rates, cases = calculate(data)
            self.assertEqual(len(rates), 28)
            self.assertEqual(len(cases), 1)
            for key, value in dict(events=7, freezes=5, known=4, both=1, usd="7",
                                   repeat=1, without_repeats="4", median_days=2,
                                   zero_usdc=1, rate_factor="4.0000").items():
                self.assertEqual(summary[key], value)
            (root / "expected.json").write_text(json.dumps(summary))
            with (root / "SHA256SUMS").open("w") as manifest:
                for name in ("data/events.csv", "data/supply.csv", "expected.json"):
                    print(hashlib.sha256((root/name).read_bytes()).hexdigest(), name, file=manifest)
            cmd = [sys.executable, "-I", "-S", str(Path(__file__).with_name("reproduce.py").resolve()), temp]
            subprocess.run(cmd, check=True, capture_output=True)
            self.assertEqual(json.loads((root / "results/summary.json").read_text()), summary)
            with (data / "events.csv").open("ab") as stream:
                stream.write(b"!")
            failed = subprocess.run(cmd, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn(b"Checksum mismatch", failed.stderr)


if __name__ == "__main__":
    unittest.main()
