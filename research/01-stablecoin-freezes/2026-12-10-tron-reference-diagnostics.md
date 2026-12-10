# External TRON balance timing diagnostics and destruction sensitivity — 2026-12-10

Inputs: original consolidated archive 15456853370 (9178 identities), audited external comparison run 48498552495 artifact 16377823594, and reconciled event CSV (17397 rows). Match (transaction hash, transaction-local log index), verify wallet/time. Use Decimal and integer atomic units. Original data unmodified.

TrustSniffer's pinned dataset manifest describes balance_at_freeze as balance when frozen, blank if not recorded; it says old actions were backfilled from chains. The source does not document the precise historical-state retrieval method or provide a per-row observation block: https://github.com/trustsniffer/trustsniffer-security-research/blob/d7b1d253be754cc1651a3e628c7465f016e4c0ab/data/dataset-manifest.json (CC BY 4.0, TrustSniffer attribution https://trustsniffer.com/usdt-freeze-tracker).

## Timing sensitivity
Of 2502 >1 USDT discrepancies, 2473 have original later snapshot_raw available. 2166/2473 (87.586%) external balances match that later snapshot within 1 USDT, 2160 within 0.01. Of 1202 cases with external zero and positive internal candidate (including small differences <=1), 1006 have zero later snapshot. Of 851 missing internal rows with external zero, 834 have zero later snapshot. This is consistent with later-state substitution in historical data; source implementation/timing not proven, and neither source's historical value is established as correct solely by comparison. Thus do not promote external zeros or other values. Coverage unchanged 8289/9178 (90.31%), 431 short of 95%. Local output tron_external_snapshot_diagnostics.csv and diagnose_external_balances.py.

## Destruction amounts (all 2020–Oct 2026)
Exact integer sums, stratified by target address equality with token contract. Not legal adjudication or proof of technical purpose.
| Segment | All count | All USDT | Self count | Self USDT | Other count | Other USDT |
|---|---:|---:|---:|---:|---:|---:|
| Ethereum | 1278 | 857452060.778127 | 40 | 38800155.915300 | 1238 | 818651904.862827 |
| TRON | 1270 | 607919394.975080 | 35 | 21359508.650242 | 1235 | 586559886.324838 |
All destroyed 1465371455.753207 USDT; own-contract-address subset 60159664.565542; other addresses 1405211791.187665. Report separately; retain raw records. No claim all other-address burns are confiscation. Local usdt_destruction_self_address_sensitivity.csv includes annual rows.

## Remaining priorities
848 empty-history unverified, 37 unavailable (22 page cap, 8 ambiguous duplicate, 5 ledger mismatch, 1 negative ledger, 1 special contract), 4 ambiguous freeze boundaries. Next targeted repair: resolve duplicate transfer multiplicity and within-block ordering using actual receipts, not naive deduplication. For large empty cohort, genuinely independent history needed; TronScan previous 401, SQD previous 529, native TRON eth_call docs say historical parameter can still read latest state (https://developers.tron.network/reference/eth_call). Bitquery documents archive access as paid add-on https://docs.bitquery.io/docs/graphql/dataset/archive/; do not purchase. No new candidates credited by this diagnostic. Avoid scope expansion and report conditional bounds if independent coverage is unattainable.
