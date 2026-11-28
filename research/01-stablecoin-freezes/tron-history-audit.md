# TRON USDT — historical collection and audit, 28 November 2026

Status: preliminary research data, not an article or proof of causation.

Source: [GitHub Actions run 46153630034](https://github.com/vaxatovich/crypto-research/actions/runs/46153630034), artifact 15266462405, tron-history.zip. Local SHA-256: e5d7681773eec8c99650f9daf5a01cea16dbb3ceebad50b9e9ea203753bd407f.

Offline audit checked 94 monthly intervals (2019-01 to 2026-10), 313 raw response pages, cursor continuity, date bounds, event addresses, unique transaction/log identifiers, decoded values and exact agreement with processed CSV. 11,438 records. No duplicate identifiers. 22 months returned no events (including all of 2019); this does not independently establish absence.

Receipt reconciliation: 40/40 sampled October 2026 logs matched saved native receipts after handling the omitted empty protobuf JSON data field for indexed address-only events. Previous run reported 12/40 because it indexed l['data'] unconditionally. The other 28 are now reconciled offline. Receipt and event endpoints belong to TronGrid, so independent provider coverage and historical ABI checks remain required.

## Annual results

| Period | Freeze events | Unfreeze events | Destroy events | Destroyed USDT | Mean daily supply USDT | Freeze events per billion mean supply |
|---|---:|---:|---:|---:|---:|---:|
| 2020 | 14 | 0 | 21 | 7896626.465555 | 2955788091.811475 | 4.736469 |
| 2021 | 24 | 2 | 18 | 3025148.096368 | 26413130314.150685 | 0.908639 |
| 2022 | 315 | 3 | 225 | 16950710.598498 | 32542039149.150685 | 9.679787 |
| 2023 | 275 | 17 | 27 | 5265444.356577 | 40827332534.934247 | 6.735684 |
| 2024 | 1225 | 60 | 73 | 61275438.550346 | 56174484863.163934 | 21.807054 |
| 2025 | 3509 | 210 | 455 | 267662709.471514 | 73141398678.580822 | 47.975566 |
| 2025 Jan–Oct | 3151 | 186 | 368 | 205481771.932404 | 72061799248.582237 | 43.726358 |
| 2026 Jan–Oct | 3816 | 698 | 451 | 245843317.436222 | 87756616899.072368 | 43.483901 |

Supply: daily DefiLlama API values, [original run](https://github.com/vaxatovich/crypto-research/actions/runs/46148635424). Mean of daily observations for each period. No independently verified supply values yet. Count metric is events per billion units of mean supply; not wallet risk. Destruction amount is event parameter divided by 10^6 and summed, not freeze balance or net loss. Repeated add events are counted separately.

Comparable Jan–Oct 2026 versus 2025: freeze events +21.10%, supply +21.78%, normalized freeze frequency -0.55%, destruction flow +19.64%, destruction flow relative to supply -1.76%. These are descriptive results, not causal estimates.

Author: [Vadim Budkov / Вадим Будьков](../../AUTHOR.md).