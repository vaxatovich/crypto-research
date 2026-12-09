# Historical hack research engine v1

Current authoritative evidence checkpoint: run [48322883140](https://github.com/vaxatovich/crypto-research/actions/runs/48322883140), artifact [16295310274](https://github.com/vaxatovich/crypto-research/actions/runs/48322883140/artifacts/16295310274), name `hack-engine-merged-store`. Snapshot SHA-256: `1e00b69bca1d33adad90302d7ff489cfa6085b5f4fe3ceb1258c3e790f815214`. Scope remains 2020–2026 through 6 December 2026 UTC, working cohort 145; strict scope disputes remain open.

## Pipeline

- `collectors.hack_engine`: migrate canonical JSON and 11 prior artifacts into SQLite; raw calls keyed by chain, method, identity, content digest and source; partition tasks by stable incident hash; read-only workers; verify exact task coverage; merge observations. The existing economic ledger is immutable.
- `collectors.hack_engine_rpc`: resume from a supplied checkpoint, acquire only missing EVM receipts and corresponding blocks. Detect chain ID, adapt batch size, back off on throttling, preserve raw results, record observation history. No automatic economic promotions.
- `collectors.hack_engine_reconcile`: merge raw evidence across independent checkpoints only when schema, source snapshot and economic ledger agree. Revalidate all receipts and retain conflicts rather than overwrite evidence.
- Workflows: `hack-engine.yml` (initial migration and 4-way matrix), `hack-engine-rpc.yml` (explicit checkpoint input), `hack-engine-reconcile.yml` (merge).

## Verified results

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
