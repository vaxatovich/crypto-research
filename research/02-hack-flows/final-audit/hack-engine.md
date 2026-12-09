# Historical hack research engine v1

Current authoritative evidence checkpoint: run [48327979504](https://github.com/vaxatovich/crypto-research/actions/runs/48327979504), artifact [16295973327](https://github.com/vaxatovich/crypto-research/actions/runs/48327979504/artifacts/16295973327), name `hack-engine-metric-store`. The previous EVM-only checkpoint is historical. Snapshot SHA-256: `1e00b69bca1d33adad90302d7ff489cfa6085b5f4fe3ceb1258c3e790f815214`. Scope remains 2020–2026 through 6 December 2026 UTC, working cohort 145; strict scope disputes remain open.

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

Resume from the current checkpoint above. Next: durable backup and checkpoint selection, NEAR adapter, generic window acquisition, event-level provenance graph expansion with reviewed seed lots, factory/deployment registry, and batch attribution. Artifact expires 2027-03-09 14:46:30 UTC; export before expiry. Avoid re-running initial migrations to resume current work.
