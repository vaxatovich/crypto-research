# Historical hack research engine v1

Current authoritative evidence checkpoint: run [48337872151](https://github.com/vaxatovich/crypto-research/actions/runs/48337872151), artifact [16302018084](https://github.com/vaxatovich/crypto-research/actions/runs/48337872151/artifacts/16302018084), name `hack-engine-forward-store`. The scoped-retry checkpoint is historical. The earlier downstream checkpoint is historical. The frontier-only checkpoint is historical. The previous metric-only checkpoint is historical. The previous EVM-only checkpoint is historical. Snapshot SHA-256: `1e00b69bca1d33adad90302d7ff489cfa6085b5f4fe3ceb1258c3e790f815214`. Scope remains 2020–2026 through 6 December 2026 UTC, working cohort 145; strict scope disputes remain open.

## Pipeline

- `collectors.hack_engine`: migrate canonical JSON and 11 prior artifacts into SQLite; raw calls keyed by chain, method, identity, content digest and source; partition tasks by stable incident hash; read-only workers; verify exact task coverage; merge observations. The existing economic ledger is immutable.
- `collectors.hack_engine_rpc`: resume from a supplied checkpoint, acquire only missing EVM receipts and corresponding blocks. Detect chain ID, adapt batch size, back off on throttling, preserve raw results, record observation history. No automatic economic promotions.
- `collectors.hack_engine_reconcile`: merge raw evidence across independent checkpoints only when schema, source snapshot and economic ledger agree. Revalidate all receipts and retain conflicts rather than overwrite evidence.
- Workflows: `hack-engine.yml` (initial migration and 4-way matrix), `hack-engine-rpc.yml` (explicit checkpoint input), `hack-engine-reconcile.yml` (merge).

## Verified results (first EVM-only checkpoint, historical)

| Metric | Value |
|---|---:|
| Incidents | 145 |
| Transaction records | 533 |
| Full EVM receipt/block pairs | 470/470 |
| Other chain adapters pending | 63 |
| Unique raw evidence blobs | 1,288 |
| Reviewed economic movement records (unchanged) | 228 |
| Ostium regression cases | 7/7 |

Raw receipt classification: 103 direct token transfers, 6 KyberSwap swaps, 255 token transfer event sets, 106 other/native trace needed. These are operation observations, not 470 attributed theft-related movements. Initial migration 0.368 s compute; 682 tasks processed in four shards; 261 missing Ethereum receipts completed in 81.931 s script wall time in the adaptive RPC run. Merge 0.49 s, zero network requests. No equivalent manual timing benchmark yet.

## Resume and safeguards

Download the latest successful merged store artifact and retain the complete `store.sqlite`, not just CSV reports. GitHub Actions artifacts expire: export a durable copy before expiry, or maintain a verified external archive; the repo currently stores the manifest and code, not the binary database. Use explicit checkpoint run/artifact IDs for future runs. Do not rerun historical migration to continue a later checkpoint. Do not equate a successful canonical receipt with ownership, proceeds provenance, full path or final disposition.

Next: add Solana/Bitcoin and remaining chain adapters (63 records), expand vetted protocol registry, generalize balance-window acquisition and event-level graph provenance, then benchmark multiple previously reviewed incidents. The 169 role-unresolved and 51 source-role-only records remain in the review queue. No full route has yet been established. The original eight research tasks and cohort inclusion rules are unchanged.


## Incremental non-EVM, graph and metric checkpoint

- 532/533 receipt or transaction observations verified under chain-specific criteria: 470 EVM, 34 Solana, 20 Bitcoin, 4 Cardano, 3 Stellar, 1 TRON; NEAR remains adapter_pending. Cardano execution outcome and multiasset conservation remain open; Stellar Soroban internal movements remain open. Bitcoin verifies indexed block inclusion via Merkle proof and UTXO sums, not independent proof of canonical chain selection. Solana validates finalized transaction, slot/time and membership in finalized block signatures. Retry honors provider pacing and retains all partial raw evidence.
- Event graph: 8,465 positive ERC20-like events (7,529 transfers, 563 mint, 373 burn), 78 incidents, 62 non-EVM transaction observations stored without inventing pairwise edges. Graph is observed events, not a provenance-complete theft route.
- ABI-compatible swap observations: 74 V2, 290 V3 exact pool delta matches, 6 registered KyberSwap router events, across 109 transactions and 27 incidents. 379 additional signals remain unconfirmed. Factory identity and stolen-fund provenance not inferred from ABI alone.
- Generic first-exit bounds regression: 16/16 eligible saved branches matched, 6/6 synthetic tests, 43 cached block timestamps, zero new block queries, 0.351 s compute. This is a reproducibility test, not 16 newly discovered branches. No new economic promotions.
- Source ledger remains 533 transactions, 228 reviewed movements, 169 unresolved roles, 51 source-role-only. No fully classified routes.

The metric-only artifact expires 2027-03-09 14:46:30 UTC. Do not resume this historical checkpoint when a newer verified checkpoint exists.


## Parallel token-window and conservative frontier checkpoint

- `collectors.hack_engine_windows`: selected 20 simple, previously reviewed debit-event lots across 11 incidents; full scoped logs, receipt/block agreement, exact opening and closing historical balances; 17/20 reconciled in 54.259 s script wall time (8 distinct incidents, none among the previously measured 10). The 17 newly measured components are disjoint from the previous 16 branches. Total: 40 reconciled windows, 33 metric-eligible branches, 18 distinct incidents with measured branches. The new lot windows start at the particular reviewed credit, not necessarily the start of an entire incident; do not aggregate their durations as incident-wide values.
- 103 reconciled events, 28 outbound events. `collectors.hack_engine_frontier` computes conservative per-event first-exit bounds. Of 28 exits, 19 have exact full first-exit amounts, 8 have intervals, 1 cannot be a fresh exit. Fourteen simple direct transfer events become downstream window tasks pending destination review. Five exact exits require other operation classification. The downstream task retains the parent lot horizon; it does not start a new 72-hour period.
- Exceptions: Matcha (Base log-page access failure), Bybit stETH and Portal WETH (balance residual; asset-specific accounting or data gap to be investigated). Failed windows and raw responses remain in the evidence store. Do not automatically treat residuals as explained.
- Ledger still has 533 historical transaction rows, 228 economically reviewed movement records, 169 role-unresolved, 51 source-role-only, 532 chain-specific verified observations. New window events and frontier observations are in separate tables; no automatic economic promotions or claim of a complete multi-hop route.
- Frontier checkpoint expiration: 2027-03-09 14:53:36 UTC. Next: execute 14 downstream tasks with original horizon and loop/duplicate guards, resolve three incomplete windows, classify exact exits, verify protocol identity, extend reviewed anchor selection to the remaining cohort. Durable backup and NEAR adapter remain open.


## Downstream window checkpoint

- `collectors.hack_engine_downstream` groups the 14 frontier tasks into 11 same-asset, same-parent recipient windows, with overlap, physical-event identity and ancestor checks. The original lot end timestamp is retained. 9/11 windows reconciled, covering 12/14 tasks in 29.825 s script wall time; 146 scoped events and 134 fully bounded first exits at downstream addresses (not distinct new theft amounts). Three incidents: Heco, Stake.com and Ronin. Keep downstream metrics separate from root branch counts.
- 2 tasks incomplete: Harmony WETH balance residual and Heco HBTC 163 events vs 160 event budget. Historical Portal WETH root balance residual also remains. WETH9 Deposit/Withdrawal accounting is implemented in the window engine for the canonical Ethereum contract; conversion is labeled as such and the zero address is an accounting sentinel, not a receiver. Native ETH continuation requires separate traces. Sources: https://repo.sourcify.dev/1/0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2 (verified address), https://github.com/gnosis/canonical-weth/blob/master/contracts/WETH9.sol. Retry workflow run 48332967473 must succeed before any new windows are counted.
- Bybit stETH residual must be resolved in shares, not by rounding tolerance (https://docs.lido.fi/guides/steth-integration-guide/). Matcha Base logs remain unavailable. Source ledger and root metric count unchanged: 533 transactions, 228 movement records, 40 root/address windows in previous cumulative tally, 33 previously measured branches across 18 incidents; 9 newly reconciled second-level windows are separate. No complete incident routes claimed. Artifact expiry: 2027-03-09 15:08:08 UTC.


## Scoped retry checkpoint

All 14 original downstream tasks now reconciled in 11 grouped windows. Second level: 311 scoped event observations (146+165), 297 fully bounded first-exit events from the local token position (134+163; not distinct theft amounts or necessarily address exits). Harmony WETH conversion and Heco HBTC high-activity window closed. Portal root WETH window reconciled, 80,000 WETH left the token position through unwrapping 1,211 seconds after credit. Harmony downstream WETH lot of 43 WETH unwrapped after 165 seconds from recipient credit. Both are conversion timings, not native ETH address-exit timings; do not combine with root address-exit statistics. Heco HBTC T80 at second address: 3,948 seconds from recipient credit; T100 4,464 seconds. Previous 33 root branch metrics unchanged; add one separately scoped root conversion metric. Cumulative reconciled window observations: 52 (40 prior + 11 downstream + 1 Portal); 2 original token windows remain incomplete (Matcha and Bybit). No new economic ledger promotions. Artifact expiry: 2027-03-09 15:10:35 UTC. Next: classify second-level receipts and implement safe third-level planning, expand explicit anchor extraction, resolve stETH shares and Base availability, native ETH traces and durable backup.


## Downstream classification and reviewed complex debit expansion

- Run 48334750702, artifact 16300369335: 297 second-level exit events, 260 unique canonical receipts; 63 exact matched pool inputs, 167 complex transfers co-occurring with verified swap signals, 66 unclassified complex transfers, 1 WETH conversion. No simple direct transfer eligible for third-level expansion; pool output attribution and named factory identity remain open. 0.575 s, zero RPC requests, no economic promotions.
- Orbit's four apparent additional anchor lots were already present among the original measured branches; not counted again. Exact Balancer five Vault transfer components and Furucombo LINK/USDC two source-documented components were added to the anchor plan (27 planned root lots, 25 reconciled, 2 incomplete). Sources: synthesis-dec07/large-hacks-2025-scope-review.md and synthesis-dec07/large-hacks-2021-followup.md. Seven additional reconciled root windows, two incidents not in previous eligible branch set, 37 event observations, 10 scoped exits, 24.511 s compute. Furucombo LINK interval previously documented without a full 72h window is now reproduced by reconciled balances. Four new T80 exact, three right-censored after 72h. Total 59 reconciled window observations (23 original + 25 root + 11 second-level); 40 root address/asset branch metrics across 20 incidents plus Portal conversion metric; downstream metrics separate. Balancer WETH observed no exits in window, so does not contribute a conversion time. No full routes, no automatic economic ledger promotion. Artifact expiry 2027-03-09 15:20:40 UTC.
- Next: implement source/output conservation in complex swaps before any next-hop expansion; add additional source-reviewed component anchors and reconcile two outstanding windows (Matcha, Bybit). The downstream classifier is not proof of an incident-wide tool share. Preserve the prior evidence ledger and avoid resetting to stale checkpoint.


## Pool settlement and research progress baseline

- 63/63 bounded pool input events paired with 63 unique output events across 34 receipts and 3 incidents; 12 single equal-forward candidates, 51 aggregate/retained output holds. Exact pool settlement is not evidence of recipient ownership or onward provenance. Zero additional RPC queries; 4/4 synthetic tests, 0.504 seconds. No new economic ledger promotions, full routes, or additional root metric branches.
- Fixed eight-task coverage index v1: **38.04%** (first comparable baseline; earlier subjective estimates cannot be compared). Equal weight per task. Components: final cohort flags 0/145; identifiers not flagged missing 130/145; root window coverage 21/145; economically reviewed source ledger records 313/533; measured root branches at incident level 20/145; separate/nonmovement decisions against those plus unresolved/source-only 85/305; chain-specific transaction evidence 532/533; approved annual statistics 0/7. This is a coverage index, not an estimate of effort or absolute completion; a change in denominator can reduce the score. Final annual statistics require explicit approval; current gate is zero. The 63 new settlement observations are a separate progress indicator, not additional reviewed ledger records. Report: research-progress.json in current checkpoint. Re-run collectors.hack_engine_progress after each future successful checkpoint (current schema requires settlement table).
- Current artifact expires 2027-03-09 15:27:51 UTC. Next priority: transaction-local output forwarding verification, including aggregated multi-pool settlements and native conversion, plus expansion of root window plan. Matcha and Bybit remain unresolved; no complete incident-wide routes.


## Block-level forwarding and Wintermute windows

- 12/12 single equal-forward candidates independently verified using complete scoped block logs, canonical receipts, opening/closing historical USDC balances and zero pre-credit balance. No intervening scoped events. 12 exact forward links to a second pool, whose WETH output event was uniquely matched. Eight Stake.com and four Heco receipts. This is transaction-local settlement, not proof of recipient ownership or further WETH/ETH disposition. The other 51 settlement continuation holds remain open. Script wall time 6.722 seconds.
- Three additional root windows for Wintermute (DAI, USDC, USDT) based on reviewed debit components at indices 32, 33, 34 of the documented source receipt. All three reconciled; nine scoped events, three exit events. Each selected lot fully exited the initial address after 1,656 seconds, including the DAI lot mixed with other funds. Earlier dossier documents the Curve liquidity deposit and separate LP issuance; do not count LP tokens as an additional loss or classify liquidity provision as a swap. Source: synthesis-dec07/large-hacks-2022-followup.md. Script wall time 10.789 seconds.
- Cumulative 62 reconciled windows (23 historical + 28 root + 11 downstream); 43 root branch metrics across 21 incidents, plus separately scoped Portal conversion. 75 pool settlement observations (63 previous + 12 additional next-pool matches, not necessarily distinct economic swaps). No changes to source ledger 533 rows, 228 reviewed movements; no complete incident routes. Fixed coverage index 38.21%, +0.17 percentage points from 38.04%, window coverage 22/145, root metric coverage 21/145; remaining components unchanged. Current artifact expiry 2027-03-09 15:33:44 UTC. Next priority: expand reviewed root anchors and improve coverage of unresolved economic roles, aggregate settlement review, NEAR and historical native traces. Do not reset to older checkpoints.
