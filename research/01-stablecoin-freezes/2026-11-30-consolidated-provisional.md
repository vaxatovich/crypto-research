# Consolidated provisional event dataset — 30 November 2026

Author: [Vadim Budkov / Вадим Будьков](../../AUTHOR.md).

Actual offline merge completed from 14 Ethereum annual archives and the audited TRON event CSV. Input artifacts:
- Original history run 46227585031: USDT 2020=15296477401, 2022=15296239803; USDC 2020=15296428578, 2021=15296284627.
- Recovery run 46293217110: USDT 2021=15322942208, 2023=15322957330, 2024=15322384964, 2025=15322438026, 2026=15322513072; USDC 2022=15322049133, 2023=15323081968, 2024=15323196504, 2025=15323037045, 2026=15323385331.
- Disputed receipt audit run 46367859701, artifact 15352119454; TRON artifact 15266462405, audited supply artifact 15264578291.

Archive CRC integrity checked; monthly manifest counts and date boundaries validated. Recovery archives' merged CSVs include prior successful months. Five remaining incomplete monthly CSVs reconstructed provisionally from partial_events.csv plus four relevant logs decoded from audited receipts and matching block headers, with tx membership checked. Seven no-relevant-log index claims quarantined, not silently counted as zero or declared independently disproven. All 246 token-chain-months have records or an explicit zero-event month. Ethereum uniqueness checked by (transaction hash, log index) AND (block number, log index). No duplicate identities in merged candidate. Coverage of index not established independently. Supply remains structurally validated but not independently reconciled.

| Segment | Freeze | Unfreeze | Destruction | Total |
|---|---:|---:|---:|---:|
| USDT TRON | 9178 | 990 | 1270 | 11438 |
| USDT Ethereum | 3169 | 346 | 1273 | 4788 |
| USDC Ethereum | 927 | 226 | not collected | 1153 |
| Total observed events | 13274 | 1562 | 2543 | 17379 |

## Matched January–October periods
| Segment | 2025 freezes | 2026 freezes | 2025 freezes per billion mean supply | 2026 freezes per billion mean supply |
|---|---:|---:|---:|---:|
| USDT TRON | 3151 | 3816 | 43.73 | 43.48 |
| USDT Ethereum | 563 | 533 | 8.26 | 6.76 |
| USDC Ethereum | 115 | 450 | 3.24 | 9.72 |

Provisional descriptive results only; not publication-ready until coverage verified. Destruction is not amount frozen. USDC destruction/wipe ABI not collected or established absent. Historical balance coverage remains unresolved.

## September 2025 index anomalies
All seven quarantined malformed entries collide with five distinct, correctly decodable candidate logs at exactly the same block-wide index. dRPC receipts for the seven claims have no relevant USDT log; five receipts contain no logs at all. Independently check the five alternative transactions and their block headers/log positions rather than rescan the entire history.
| Block | Log index | Alternative transaction |
|---:|---:|---|
| 23286682 | 458 | 0x7dae7f618260a6519990cc77629c45b320017545a91c035abfd07d50447fd8be |
| 23286683 | 1130 | 0x814e93da177d8d757658063b7858ff73dbfdd85831ce1794107463381c0fbb5c |
| 23286683 | 1133 | 0x0d0f195dd323968cd1b8c01bc30f0220c431da8cd039c8a964d8cd1c4612cbd7 |
| 23286685 | 1526 | 0xdc5f20264d2ededc7c1a67a7b0db2b20ee5f17b6ebc47fbac6e6701fb21ccff0 |
| 23286685 | 1529 | 0x760e2b6855ac9941e10523b5531a4747cfd1b29492125ba1fb10491f544de908 |

Next: independently reconcile Ethereum coverage, especially these five logs; do not repeat full Routescan collection. Local provisional merged CSV, month coverage, checksums, dispute table, collision table, analysis CSV and reproducible merge script produced in conversation; not yet uploaded to GitHub. No claim of complete historical balances or causality.
