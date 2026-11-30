# Targeted Ethereum audit completed

[Run 46464005975](https://github.com/vaxatovich/crypto-research/actions/runs/46464005975), artifact 15398619356, completed successfully. Downloaded and CRC-checked ZIP. Replaced five discrepant token-months with Tenderly eth_getLogs rows after block-hash/time checks. Comparing by tx hash/log index and canonical fields: 18 new logs, zero removed, zero altered among the original common records. 10 USDT freeze logs, 5 USDT destruction logs, 3 USDC freeze logs added. All five September 2025 block-index alternative logs confirmed by both eth_getLogs and canonical receipt from Tenderly; this substantiates excluding the seven incompatible Routescan index claims already quarantined. All 410 monthly count cells now match the published Veriql aggregates (2020–Oct 2026). This is aggregate reconciliation, not full row-level independent verification.

| Segment | Freeze | Unfreeze | Destruction | Total |
|---|---:|---:|---:|---:|
| TRON USDT | 9178 | 990 | 1270 | 11438 |
| Ethereum USDT | 3179 | 346 | 1278 | 4803 |
| Ethereum USDC | 930 | 226 | not collected | 1156 |
| Total observed | 13287 | 1562 | 2548 | 17397 |

Exact destroyed token units: Ethereum 857452060.778127 USDT; TRON 607919394.975080 USDT. These are destruction amounts, not the full freeze balance. USDC destruction not collected, not zero. Canonical identity and ETH block-global index uniqueness passed. All matched-period 2025/26 calculations in [previous note](2026-11-30-independent-reconciliation.md) remain unchanged after correction; USDC unmatched removal count across full history changes from 31 to 30. Local events_aggregate_reconciled.csv, targeted_audit_changes.csv, veriql_monthly_reconciliation_final.csv and comparative reconciled CSVs available in conversation. CSVs are not yet mirrored in repo. Remaining: historical ABI audit including USDC upgrades, independent supply verification, initial-state cohort reconciliation, representative receipt checks beyond October pilot, historical balance reconstruction or explicitly agreed narrower scope. No causal GENIUS Act inference.
