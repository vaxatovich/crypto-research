"""Produce the review decisions and annual evidence counts for the pinned register."""
import csv
import json
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
PILOT = '2026-12-05-pilot-final.md'
BATCH = '2026-12-07-route-batch.md'
ROUTES = 'route-audit-dec07/README.md'
COLLISIONS = '2026-12-05-catalog-collisions.md'
YEARN = 'https://github.com/yearn/yearn-security/blob/master/disclosures/2021-02-04.md'
DECISIONS = {
    14: ('confirmed', 'canonical_visor_incident_conflicting_loss_estimates', COLLISIONS),
    174: ('duplicate', 'same_visor_incident_as_row_14', COLLISIONS),
    801: ('insufficient', 'two_merlin_events_reported_row_to_hash_assignment_open', COLLISIONS),
    883: ('insufficient', 'two_merlin_events_reported_row_to_hash_assignment_open', COLLISIONS),
    472: ('insufficient', 'shezmu_description_ocelot_name_conflict', COLLISIONS),
    958: ('insufficient', 'standalone_ocelot_anchor_missing', COLLISIONS),
    662: ('excluded', 'protective_withdrawal_and_return', '2026-12-05-missing-loss-review.md'),
    79: ('excluded', 'unauthorized_issuance_on_discarded_fork_no_established_theft',
         '2026-12-05-missing-loss-review-5.md'),
    442: ('confirmed', 'yearn_vault_loss_feb_04_disclosure_feb_05', YEARN),
    381: ('confirmed', 'victim_withdrawal_and_bitcoin_outputs_reconciled', ROUTES),
    977: ('confirmed', 'project_reported_withdrawal_route_partially_documented',
          'https://www.drift.trade/updates/incident-recovery-update-april-16-2026-now'),
    989: ('confirmed', 'forensic_report_links_deployer_transfers_and_proceeds',
          'https://www.bitquery.io/investigations/xmr1-hyperliquid-hack'),
    861: ('confirmed', 'slowmist_and_blockaid_report_user_wallet_debits',
          'https://altcoinreporter.com/dory-arbitrum-exploit-wallet-sweeps-1m-unbacked-mint/'),
    531: ('insufficient', 'catalog_reports_nft_theft_and_partial_recovery_amount_unavailable',
          'https://defillama.com/protocol/tokenworks'),
    236: ('confirmed', 'project_reports_eth_and_bsc_withdrawals',
          'https://medium.com/defipie/hacking-investigation-85e07454f1c9'),
    1130: ('confirmed', 'certik_reports_sashimiswap_loss',
           'https://www.certik.com/blog/sashimi-swap-exploit'),
}
INTERVALS = {
    1066: ('pool_liquidity_observed', 2121, '2026-12-07-batch-audit.md'),
    1018: ('pool_liquidity_observed', 14715, '2026-12-07-poly-curve.md'),
    962: ('privacy_pool_observed', 6432, '2026-12-06-euler-timing.md'),
    1204: ('lending_deposit_observed', 192, BATCH),
}


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerows(rows)


def main():
    annual = [['year', 'catalog_rows', 'confirmed', 'excluded', 'duplicate', 'insufficient',
               'loss_missing', 'tool_share_n', 'exact_first_use_n', 'observed_intervals_n', 't80_n']]
    all_rows = set()
    for p in sorted((ROOT / 'catalog-register').glob('20*.csv')):
        year = p.stem
        counts = Counter()
        decisions = [['row', 'decision', 'reason', 'source', 'loss_status', 'scope_status']]
        for row in csv.DictReader(p.read_text().splitlines()):
            i = int(row['snapshot_row'])
            assert i not in all_rows
            all_rows.add(i)
            status, reason, source = DECISIONS.get(i, (None, None, None))
            if not status and row['verified_withdrawal_anchor']:
                status, reason, source = 'confirmed', 'previous_verified_withdrawal_anchor', BATCH
            if not status and row['pilot_candidate'].split(':')[-1] in {
                'date_and_chain_overlap', 'date_overlap_ethereum_subset',
            }:
                status, reason, source = 'confirmed', 'pilot_incident_date_and_network_supported', PILOT
            if not status:
                status = 'insufficient'
                if row['prior_review']:
                    reason, source = 'prior_review_does_not_establish_eligibility', row['prior_review']
                else:
                    reason, source = 'no_independent_case_attribution_in_register', 'https://api.llama.fi/hacks'
            missing = not row['catalog_loss_usd']
            counts[status] += 1
            counts['missing'] += missing
            counts['interval'] += i in INTERVALS
            counts['t80'] += i == 381
            decisions.append([i, status, reason, source, 'unknown' if missing else 'catalog_estimate',
                              'btc_utxo_72h_reconciled' if i == 381 else 'full_route_unverified'])
        write_csv(OUT / f'decisions-{year}.csv', decisions)
        annual.append([year, len(decisions) - 1, *(counts[k] for k in
                       ('confirmed', 'excluded', 'duplicate', 'insufficient', 'missing')),
                       0, 0, counts['interval'], counts['t80']])
    assert len(all_rows) == 1307
    assert DECISIONS.keys() <= all_rows and INTERVALS.keys() <= all_rows
    write_csv(OUT / 'annual.csv', annual)
    write_csv(OUT / 'observations.csv',
              [['row', 'observation', 'elapsed_seconds', 'source']] +
              [[i, *value] for i, value in INTERVALS.items()] + [[381, 't80_same_bitcoin_block', '', ROUTES]])
    print(json.dumps(annual))


if __name__ == '__main__':
    main()
