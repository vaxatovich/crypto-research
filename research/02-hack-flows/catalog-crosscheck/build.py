"""Match public incident metadata and verify candidate Ethereum receipts."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

URL = 'https://gateway.tenderly.co/public/mainnet'
ALIASES = {'bsc': 'bsc', 'bnb chain': 'bsc', 'binance smart chain': 'bsc',
           'ethereum mainnet': 'ethereum', 'arbitrum one': 'arbitrum',
           'polygon pos': 'polygon'}


def name(value):
    return re.sub(r'[^a-z0-9]', '', value.casefold())


def chains(values):
    return {ALIASES.get(x.strip().casefold(), x.strip().casefold()) for x in values if x.strip()}


def url_call(method, params, attempts):
    payload = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                         separators=(',', ':')).encode()
    attempt = {'source': URL, 'method': method, 'params': params,
               'request_sha256': hashlib.sha256(payload).hexdigest()}
    attempts.append(attempt)
    try:
        request = Request(URL, payload, {'Content-Type': 'application/json'})
        with urlopen(request, timeout=9) as response:
            attempt.update(http_status=response.status, retry_after=response.headers.get('Retry-After'))
            data = json.load(response)
        if data.get('error'):
            attempt['error'] = data['error']
        return data.get('result')
    except (OSError, ValueError) as exc:
        attempt.update(error=str(exc), http_status=getattr(exc, 'code', None),
                       retry_after=getattr(exc, 'headers', {}).get('Retry-After'))
        return None


def verify(tx_hash):
    record = {'hash': tx_hash, 'attempts': []}
    receipt = url_call('eth_getTransactionReceipt', [tx_hash], record['attempts'])
    if not receipt:
        record['status'] = 'receipt_unavailable'
        return record
    block = url_call('eth_getBlockByHash', [receipt['blockHash'], False], record['attempts'])
    if not block:
        record['status'] = 'block_unavailable'
        return record
    matches = (receipt['transactionHash'].lower() == tx_hash
               and receipt['blockHash'] == block['hash']
               and receipt['blockNumber'] == block['number']
               and tx_hash in block['transactions'])
    record.update(status=('matched' if receipt['status'] == '0x1' else 'failed_transaction')
                  if matches else 'identity_conflict',
                  block=int(block['number'], 16), block_hash=block['hash'],
                  timestamp=datetime.fromtimestamp(int(block['timestamp'], 16), timezone.utc).isoformat(),
                  receipt_status=receipt['status'], log_count=len(receipt['logs']))
    return record


def main():
    p = argparse.ArgumentParser()
    p.add_argument('external', type=Path)
    p.add_argument('register', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--rpc-limit', type=int, default=0)
    p.add_argument('--skip-rpc', type=Path)
    args = p.parse_args()
    raw = args.external.read_bytes()
    external = json.loads(raw)
    catalog = [r for f in sorted(args.register.glob('20*.csv'))
               for r in csv.DictReader(f.read_text().splitlines())]
    index = defaultdict(list)
    local_counts = Counter((name(r['name']), r['date_utc']) for r in catalog)
    for row in external:
        index[name(row['protocol_name']), row['occurrence_date']].append(row)
    rows, candidates = [], []
    already = {h for r in catalog for h in r['related_rpc_seeds'].split('|') if h}
    for r in catalog:
        k = name(r['name']), r['date_utc']
        eligible = [e for e in index[k] if chains(e['chains']) & chains(r['chains'].split('|'))]
        if not eligible:
            continue
        unique = len(eligible) == 1 and local_counts[k] == 1
        for e in eligible:
            hashes = sorted({h.lower() for h in e['attack_transaction_hashes']
                             if re.fullmatch(r'0x[0-9a-fA-F]{64}', h)})
            status = 'unique_metadata_candidate' if unique else 'ambiguous'
            eth_only = chains(e['chains']) == {'ethereum'} and 'ethereum' in chains(r['chains'].split('|'))
            rows.append({'catalog_row': int(r['snapshot_row']), 'date': r['date_utc'],
                         'name': r['name'], 'external_id': e['incident_id'],
                         'shared_chains': '|'.join(sorted(chains(e['chains']) & chains(r['chains'].split('|')))),
                         'match': status, 'external_hashes': '|'.join(hashes),
                         'ethereum_only_external': eth_only})
            if unique and eth_only:
                candidates.extend((r['date_utc'], h) for h in hashes if h not in already)
    queues = defaultdict(list)
    for date, h in sorted(set(candidates)):
        queues[date[:4]].append(h)
    order = list(dict.fromkeys(h for i in range(max(map(len, queues.values()), default=0))
                               for q in queues.values() if i < len(q) for h in [q[i]]))
    if args.skip_rpc:
        prior = {item['hash'] for item in json.loads(args.skip_rpc.read_text())}
        order = [h for h in order if h not in prior]
    with ThreadPoolExecutor(max_workers=12) as pool:
        verified = list(pool.map(verify, order[:args.rpc_limit]))
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / 'matches.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    (args.output / 'rpc.json').write_text(json.dumps(verified, indent=2) + '\n')
    totals = {'external_sha256': hashlib.sha256(raw).hexdigest(), 'external_rows': len(external),
              'catalog_rows': len(catalog), 'matched_rows': len({r['catalog_row'] for r in rows}),
              'unique_match_rows': sum(r['match'] == 'unique_metadata_candidate' for r in rows),
              'unique_with_hash': sum(r['match'] == 'unique_metadata_candidate' and bool(r['external_hashes'])
                                      for r in rows), 'ethereum_new_hash_candidates': len(order),
              'rpc_status': dict(Counter(r['status'] for r in verified))}
    (args.output / 'coverage.json').write_text(json.dumps(totals, indent=2) + '\n')
    print(json.dumps(totals))


if __name__ == '__main__':
    main()
