"""Build the row-level review register from the pinned DefiLlama export."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT = 'bacf38bb578dcad7d48d3f1f70c48b291c849ff2c151970d153be13dabdce13e'
ROOT = Path(__file__).resolve().parents[1]
RPC_NETWORKS = {'ethereum', 'bsc', 'bnb chain', 'binance smart chain',
                'polygon', 'arbitrum', 'optimism', 'base'}


def day(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).date().isoformat()


def identity(name, date, networks):
    return name.strip().casefold(), date, tuple(sorted(n.casefold() for n in networks or []))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raw = args.snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT:
        raise ValueError('Snapshot checksum differs from the reviewed export')
    cross = json.loads((ROOT / 'checkpoints/2026-12-05-registry-crosswalk.json').read_text())
    batch = json.loads((ROOT / 'checkpoints/2026-12-07-route-batch.json').read_text())
    evidence = defaultdict(list)
    for report in sorted(ROOT.glob('*missing-loss-review*.md')):
        for idx in re.findall(r'^\| (\d+)\.', report.read_text(), re.M):
            evidence[int(idx)].append(report.name)
    previous = defaultdict(list)
    def old_key(row):
        return identity(row['name'], row['date_utc'], row['chains'])
    for row in cross['missing_amount_rows']:
        previous[old_key(row)].extend(evidence[int(row['source_index_zero_based'])])
    pilot_matches = defaultdict(list)
    for candidate in cross['candidate_matches']:
        pilot_matches[old_key(candidate['catalog'])].append(candidate['pilot_case'] + ':' + candidate['status'])
        previous[old_key(candidate['catalog'])].append('2026-12-05-registry-crosswalk.md')
    for group in cross['exact_key_collision_groups']:
        for row in group:
            previous[old_key(row)].append('2026-12-05-catalog-collisions.md')

    cases = {
        ('kucoin', '2020-09-29'): ['H-001'],
        ('cream lending', '2021-10-27'): ['H-004'],
        ('poly network', '2021-08-10'): ['H-003', 'dec07-poly-network'],
        ('beanstalk', '2022-04-17'): ['H-006'],
        ('euler v1', '2023-03-13'): ['dec07-euler'],
        ('bybit', '2025-02-21'): ['H-013', 'dec07-bybit'],
        ('kelp', '2026-04-18'): ['H-018'],
    }
    confirmed_anchor = {
        'H-003': 0, 'dec07-euler': 0, 'H-006': 0, 'H-004': 0,
        'dec07-bybit': 0, 'H-018': 0,
    }
    groups = defaultdict(list)
    indexed = []
    for idx, row in enumerate(json.loads(raw)):
        date = day(row['date'])
        if '2020-01-01' <= date <= '2026-12-31':
            key = identity(row['name'], date, row['chain'])
            groups[key].append(idx)
            indexed.append((idx, row, key))
    by_year = defaultdict(list)
    for idx, row, key in indexed:
        name, date, networks = key
        ids = cases.get((name, date), [])
        reports = set(previous[key])
        if ids:
            reports.add('2026-12-07-route-batch.md')
        candidates = sorted(set(h for i in ids for h in batch[i]['seed']['seed_transactions']))
        anchors = [batch[i]['seed']['seed_transactions'][confirmed_anchor[i]]
                   for i in ids if i in confirmed_anchor]
        other = [i for i in groups[key] if i != idx]
        chain_status = ('unknown' if not networks else 'configured' if set(networks) & RPC_NETWORKS
                        else 'needs_network_adapter')
        blockers = []
        if other:
            blockers.append('resolve_collision')
        if not anchors:
            blockers.append('verify_withdrawal_anchor')
        if row['amount'] is None:
            blockers.append('establish_comparable_loss')
        if chain_status != 'configured':
            blockers.append(chain_status)
        blockers.append('verify_route_coverage')
        by_year[date[:4]].append({
            'snapshot_row': idx, 'date_utc': date, 'name': row['name'],
            'chains': '|'.join(row['chain'] or []), 'catalog_loss_usd': row['amount'],
            'catalog_classification': row.get('classification'),
            'catalog_source': row.get('source'), 'network_access': chain_status,
            'same_key_rows': '|'.join(map(str, other)),
            'prior_review': '|'.join(sorted(reports)),
            'pilot_candidate': '|'.join(pilot_matches[key]), 'route_case_ids': '|'.join(ids),
            'verified_withdrawal_anchor': '|'.join(anchors),
            'related_rpc_seeds': '|'.join(candidates),
            'annual_inclusion': 'pending', 'open_checks': '|'.join(blockers),
        })
    args.output.mkdir(parents=True, exist_ok=True)
    totals = {}
    for year, rows in sorted(by_year.items()):
        with (args.output / f'{year}.csv').open('w', encoding='utf-8', newline='') as out:
            writer = csv.DictWriter(out, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        totals[year] = {'rows': len(rows), 'missing_loss': sum(r['catalog_loss_usd'] is None for r in rows),
                        'prior_review': sum(bool(r['prior_review']) for r in rows),
                        'linked_rpc_case': sum(bool(r['route_case_ids']) for r in rows),
                        'pilot_candidate': sum(bool(r['pilot_candidate']) for r in rows),
                        'linked_anchor': sum(bool(r['verified_withdrawal_anchor']) for r in rows),
                        'network_access': dict(Counter(r['network_access'] for r in rows))}
    (args.output / 'coverage.json').write_text(json.dumps(totals, indent=2) + '\n')


if __name__ == '__main__':
    main()
