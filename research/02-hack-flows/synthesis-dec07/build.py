"""Produce the review decisions and annual evidence counts for the pinned register."""
import csv
import json
from collections import Counter
from datetime import datetime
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
    25: ('confirmed', 'bzx_feb15_distinct_with_lender_loss_separate_from_initiator_profit',
          'https://www.palkeo.com/en/projets/ethereum/bzx.html'),
    29: ('confirmed', 'exchange_reported_btc_eth_and_other_asset_theft',
          'https://cointelegraph.com/news/hacked-italian-exchange-altsbit-to-shut-down-in-may-2020'),
    87: ('confirmed', 'project_reports_liquidity_removed_realized_proceeds_separate_from_price_drop',
          'https://decrypt.co/46909/exploit-sinks-axion-token-price-99-on-first-day'),
    90: ('confirmed', 'forensic_report_identifies_pool_drain_at_block_10355807',
          'https://www-cn.certik.com/blog/little-pains-great-gains-balancer-defi-contract-was-drained'),
    221: ('confirmed', 'reported_eth_outflow_compensation_separate',
          'https://thecryptoguardian.com/crypto-incidents/soda-2020-09-20/'),
    229: ('confirmed', 'dec28_incident_reported_one_initiator_returned_proceeds',
          'https://www.theblock.co/post/89368/defi-protocol-cover-exploited-attackers-minted-at-least-40-quintillion-tokens'),
    246: ('insufficient', 'exchange_loss_claim_disputed_no_verified_victim_transfer',
          'https://altillyfiles.com/chronicle'),
    291: ('confirmed', 'two_affected_wallet_outflows_verified_in_bitcoin_blocks_638606_and_638692',
          'https://www.certik.com/blog/analysis-how-hackers-stole-337-btc-cashaa-bitcoin-wallets'),
    322: ('confirmed', 'peckshield_confirms_nov06_withdrawal_nov16_publication',
          'https://peckshield.medium.com/cheese-bank-incident-root-cause-analysis-d076bf87a1e7'),
    340: ('insufficient', 'exchange_claimed_attack_without_independent_victim_withdrawal',
          'https://www.theblock.co/news/markets/2021-01-18-russian-crypto-exchange-livecoin-shutting-down-after-claimed-attack-loss-91581'),
    357: ('confirmed', 'secondary_incident_report_attributes_two_eth_withdrawals_exact_utc_open',
          'https://thecryptoguardian.com/crypto-incidents/ethercrash-2020-10-30/'),
    374: ('excluded', 'zero_bid_auction_losses_without_evidence_of_unauthorized_withdrawal',
          'https://www3.weforum.org/docs/WEF_DeFi_Policy_Maker_Toolkit_2021.pdf#page=19'),
    385: ('confirmed', 'reported_xrp_phishing_theft_nov06_publication_first_debit_unverified',
          'https://invezz.com/news/2020/11/06/ledger-wallet-users-lose-1m-xrp-to-a-fraudulent-site/'),
    537: ('confirmed', 'slowmist_reports_veth_removed_from_pool_compensation_separate',
          'https://hacked.slowmist.io/?c=&page=103'),
    676: ('confirmed', 'okex_reports_etc_double_spend_loss_in_first_august_attack_distinct_from_row_1339',
          'https://www.coindesk.com/markets/2020/08/17/okex-mulls-etc-delisting-after-losses-from-two-51-attacks'),
    692: ('confirmed', 'slowmist_reports_trx_loss_partial_addresses_only',
          'https://hacked.slowmist.io/?c=Tron&page=1'),
    736: ('confirmed', 'reported_eminence_outflow_and_partial_return',
          'https://www.theblock.co/news/defi/2020-09-29-yfi-eminence-defi-protocol-exploited-79061'),
    743: ('confirmed', 'bzx_feb18_second_distinct_loss',
          'https://www.theblock.co/news/defi/2020-02-18-bzx-attacked-again-645k-in-eth-estimated-to-be-lost-56207'),
    813: ('confirmed', 'reported_eth_realized_from_pool_during_withdrawal',
          'https://decrypt.co/44645/ethereum-pro'),
    917: ('confirmed', 'secondary_incident_report_attributes_eos_outflow_hashes_open',
          'https://thecryptoguardian.com/crypto-incidents/coral-2020-09-10/'),
    932: ('confirmed', 'bancor_2020_third_party_sweep_separate_from_protective_operations_catalog_version_mismatch',
          'https://revoke.cash/exploits/bancor'),
    968: ('confirmed', 'exchange_reported_customer_btc_and_eth_theft',
          'https://www.coindesk.com/markets/2020/08/03/crypto-firm-hacked-for-14m-admits-it-will-struggle-to-reimburse-users'),
    1028: ('confirmed', 'documented_uniswap_v1_pool_loss_distinct_from_lendfme',
          'https://www.fsa.go.jp/policy/bgin/ResearchPaper_Summary_qunie_en.pdf#page=31'),
    1157: ('insufficient', 'reported_initiator_proceeds_victim_pool_debits_not_reconciled',
          'https://www.chainsec.io/defi-hacks'),
    1205: ('confirmed', 'foundation_reports_recovered_ae_tokens_exchange_debits_and_timing_open',
          'https://blog.aeternity.com/a-tale-of-attack-and-recovery'),
    1244: ('confirmed', 'project_contributor_reports_loss_in_sushiswap_pool',
          'https://forklog.com/en/defi-protocol-sushiswap-loses-up-to-15000-due-to-vulnerability/'),
    1250: ('confirmed', 'exchange_reported_multichain_hot_wallet_outflow',
          'https://www.theblock.co/news/markets/2020-09-08-european-crypto-exchange-eterbase-hacked-lost-5-million-77141'),
    1339: ('confirmed', 'documented_second_etc_double_spend_distinct_from_okex_first_wave',
          'https://www.bitquery.io/blog/ethereum-classic-attack-8-august-catch-me-if-you-can'),
    1370: ('insufficient', 'double_spend_reported_victim_and_off_chain_payout_unverified',
          'https://dn.institute/research/cyberattacks/incidents/2020-01-23-bitcoin-gold/'),
    14: ('confirmed', 'canonical_visor_incident_conflicting_loss_estimates', COLLISIONS),
    174: ('duplicate', 'same_visor_incident_as_row_14', COLLISIONS),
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


def load_review_decisions(year):
    with (OUT / f'decisions-evidence-{year}.csv').open(newline='') as source:
        return {
            int(row['row']): (row['decision'], row['reason'], row['source'])
            for row in csv.DictReader(source)
        }


def tapioca_bridge_interval():
    evidence = json.loads((OUT / '2023-2025-onchain-gaps.json').read_text())
    tapioca = {row['source_role']: row for row in evidence['transactions']
               if row['case'] == 'tapioca' and row['status'] == 'ok'}
    debit = tapioca['USDC pool outflow']
    bridge = tapioca['first checked USDC branch Stargate source']
    assert debit['sender'] == bridge['sender']
    start = datetime.fromisoformat(debit['timestamp'])
    end = datetime.fromisoformat(bridge['timestamp'])
    assert start < end
    return int((end - start).total_seconds())


def minterest_bridge_interval():
    evidence = json.loads((OUT / '2024-2025-case-receipts.json').read_text())
    minterest = {row['source_role']: row for row in evidence['evm']
                 if row['row'] == 665 and row['status'] == 'ok'}
    start = minterest['protocol-linked outflow candidate']
    send = minterest['WETH branch bridge send']
    assert start['sender'] == send['sender']
    seconds = int((datetime.fromisoformat(send['timestamp'])
                   - datetime.fromisoformat(start['timestamp'])).total_seconds())
    assert seconds > 0
    return seconds


INTERVALS = {
    665: ('bridge_send_observed', minterest_bridge_interval(), '2024-2025-verified-routes.md'),
    27: ('bridge_send_observed', tapioca_bridge_interval(), '2023-2025-onchain-followup.md'),
    1059: ('dex_swap_observed',
           json.loads((OUT / 'ronin-2022-72h.json').read_text())['seconds_to_first_observed_dex'],
           '2022-review.md'),
    1066: ('pool_liquidity_observed', 2121, '2026-12-07-batch-audit.md'),
    1018: ('pool_liquidity_observed', 14715, '2026-12-07-poly-curve.md'),
    962: ('privacy_pool_observed', 6432, '2026-12-06-euler-timing.md'),
    1204: ('lending_deposit_observed', 192, BATCH),
}


T80 = {
    291: ('t80_post_withdrawal_bitcoin',
          json.loads((OUT / 'cashaa-72h-evidence.json').read_text())['t80_elapsed_seconds'],
          'cashaa-72h-evidence.json'),
    381: ('t80_same_bitcoin_block', '', ROUTES),
}

SCOPE = {
    220: 'arbitrum_wbtc_vault_outflow_verified_full_route_open',
    27: 'arbitrum_outflows_and_one_bnb_bridge_credit_verified_full_route_open',
    22: 'bsc_july21_receipt_verified_full_route_open',
    40: 'optimism_march14_receipt_verified_full_route_open',
    183: 'ethereum_frontrunner_receipt_and_original_revert_verified',
    665: 'mantle_debits_and_two_layerzero_destinations_verified_full_route_open',
    839: 'bsc_oct21_receipt_verified_full_route_open',
    1382: 'sui_first_success_and_recipient_balance_changes_verified_full_route_open',
    430: 'five_large_vault_debits_verified_full_recipient_window_open',
    992: 'ethereum_pool_outflow_and_distinct_ethereum_optimism_recovery_verified',
    590: 'ethereum_user_usdt_debit_verified_arbitrum_and_full_route_open',
    1122: 'collateral_outflows_and_preparation_distinguished_full_route_open',
    1189: 'two_arbitrum_extractions_verified_third_and_full_route_open',
    540: 'native_and_steth_cold_wallet_debits_verified_full_route_open',
    278: 'penpie_ethereum_and_arbitrum_anchor_receipts_verified',
    414: 'bridge_initial_assets_and_selected_72h_transfers_verified',
    509: 'htx_eth_hot_wallet_withdrawal_verified_full_route_open',
    1053: 'ethereum_initial_civ_debit_receipt_verified',
    1201: 'curve_alchemix_pool_debits_and_selected_returns_verified',
    962: 'linked_privacy_pool_deposit_and_selected_return_transactions',
    1059: 'two_ethereum_debits_and_main_72h_flows_reconciled',
    1274: 'escrow_72h_outflows_and_recovery_wallet_verified_routes_open',
    370: 'bywbtc_branch_matched_to_btc_payout_full_incident_open',
    588: 'indexed_proceeds_address_72h_balances_reconciled_full_pool_loss_open',
    32: 'explorer_proceeds_flow_verified_first_debit_open',
    883: 'bsc_receipt_and_block_verified_full_route_unverified',
    291: 'btc_withdrawals_and_partial_72h_route_verified',
    322: 'withdrawal_anchor_linked_partial_logs',
    381: 'btc_utxo_72h_reconciled',
}


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerows(rows)


def main():
    annual = [['year', 'catalog_rows', 'confirmed', 'excluded', 'duplicate', 'insufficient',
               'loss_missing', 'tool_share_n', 'exact_first_use_n', 'observed_intervals_n', 't80_n']]
    all_rows = set()
    review = DECISIONS.copy()
    for year in range(2020, 2027):
        review.update(load_review_decisions(year))
    for p in sorted((ROOT / 'catalog-register').glob('20*.csv')):
        year = p.stem
        counts = Counter()
        decisions = [['row', 'decision', 'reason', 'source', 'loss_status', 'scope_status']]
        for row in csv.DictReader(p.read_text().splitlines()):
            i = int(row['snapshot_row'])
            assert i not in all_rows
            all_rows.add(i)
            status, reason, source = review.get(i, (None, None, None))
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
            counts['t80'] += i in T80
            decisions.append([i, status, reason, source, 'unknown' if missing else 'catalog_estimate',
                              SCOPE.get(i, 'full_route_unverified')])
        write_csv(OUT / f'decisions-{year}.csv', decisions)
        annual.append([year, len(decisions) - 1, *(counts[k] for k in
                       ('confirmed', 'excluded', 'duplicate', 'insufficient', 'missing')),
                       0, 0, counts['interval'], counts['t80']])
    assert len(all_rows) == 1307
    assert (review.keys() | INTERVALS.keys() | T80.keys() | SCOPE.keys()) <= all_rows
    write_csv(OUT / 'annual.csv', annual)
    write_csv(OUT / 'observations.csv',
              [['row', 'observation', 'elapsed_seconds', 'source']] +
              [[i, *value] for i, value in INTERVALS.items()] + [[i, *value] for i, value in T80.items()])
    print(json.dumps(annual))


if __name__ == '__main__':
    main()
