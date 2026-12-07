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
    56: ("confirmed", "project_report_2030841_dai",
          "https://akropolis.notion.site/Akropolis-Hack-Update-10f48dfa44a544e5a7b24f298c759c6d"),
    109: ("confirmed", "project_confirms_user_assets_drained_nov16_vs_nov17_discrepancy",
          "https://www.originprotocol.com/blog/what-weve-changed-since-the-ousd-attack?lang=en"),
    110: ("confirmed", "arkham_attributes_btc_theft_exact_anchor_open",
          "https://arkm.com/announcements/arkham-uncovers"),
    121: ("confirmed", "reported_investor_funds_removed_actor_identity_open",
          "https://www.coindesk.com/tech/2020/12/02/108m-stolen-developers-implicated-in-alleged-smart-contract-rug-pull"),
    269: ("confirmed", "documented_dforce_loss_event_returns_separate",
          "https://assets.coingecko.com/reports/2020-Year-End-Report/CoinGecko-2020-Report.pdf#page=23"),
    300: ("excluded", "funds_locked_by_error_no_attacker_withdrawal_reported",
          "https://defillama.com/hacks?chain=Ethereum"),
    319: ("confirmed", "project_confirms_stablecoin_vault_drain",
          "https://harvest.finance/docs/other/security/incidents/fusdc-fusdt-economic-attack-oct-26-2020"),
    514: ("confirmed", "project_reported_stablecoin_outflow_dec17_to_18",
          "https://www.theblock.co/news/defi/2020-12-18-defi-warp-finance-attacked-lost-7-7-million-stablecoins-88415"),
    596: ("confirmed", "exchange_confirms_hot_wallet_withdrawals",
          "https://exmo.com/blog/en/notifications/security-incident-report"),
    799: ("confirmed", "exchange_confirms_sep25_utc_detection_catalog_sep29",
          "https://www.kucoin.com/blog/kucoin-security-incident-update"),
    957: ("confirmed", "theft_from_founder_wallet_protocol_loss_not_attributed",
          "https://www.theblock.co/news/defi/2020-12-14-nexus-mutual-founder-attack-funds-8-million-lost-87632"),
    981: ("confirmed", "foundation_confirms_user_wallet_theft",
          "https://blog.iota.org/protecting-user-tokens-and-rebooting-the-coordinator-95ff96625186/"),
    983: ("confirmed", "reported_gross_drain_and_partial_return_separate",
          "https://www.theblock.co/news/defi/2020-11-14-value-defi-exploit-dai-attack-protocol-84653"),
    1111: ("confirmed", "opyn_reported_371260_usdc_stolen",
          "https://medium.com/opyn/opyn-eth-put-exploit-c5565c528ad2"),
    1171: ("confirmed", "reported_btc_and_xmr_theft_from_individual_trades",
          "https://www.theblock.co/news/markets/2020-04-08-decentralized-crypto-exchange-bisq-halts-trading-due-to-critical-security-vulnerability-61226"),
    1226: ("confirmed", "coingecko_records_pickle_incident_nov21_catalog_nov22",
          "https://assets.coingecko.com/reports/2020-Year-End-Report/CoinGecko-2020-Report.pdf#page=23"),
    59: ("insufficient", "documented_reorganization_without_victim_outflow_attribution",
          "https://forum.grin.mw/t/grin-51-attack-technical-report-published/7946/"),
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
