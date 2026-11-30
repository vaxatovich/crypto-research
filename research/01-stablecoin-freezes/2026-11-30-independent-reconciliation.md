# Ethereum external reconciliation and cross-segment comparison — 30 November 2026

Author: [Vadim Budkov](../../AUTHOR.md). Input: consolidated provisional dataset (see [previous note](2026-11-30-consolidated-provisional.md)), 17,379 events. No claim of full historical balance coverage.

## Independent aggregate comparison

References: [Veriql USDT monthly statistics](https://huggingface.co/datasets/veriql/usdt-freeze-stats), snapshot 27 November 2026; [Veriql USDC monthly statistics](https://huggingface.co/datasets/veriql/usdc-blacklist-stats), snapshot 28 November 2026. Both use on-chain logs; USDC authors report two independent Ethereum extraction runs. This is comparison to published aggregates, not independent reproduction of their procedure. Restrict both to Jan 2020–Oct 2026, same token and chain. Explicit zero for absent rows according to reference definition. Compare all 246 USDT and 164 USDC monthly count cells. 404/410 match. Six nonzero differences (reference minus ours):
| Token | Month | Type | Ours | Reference |
|---|---|---|---:|---:|
| USDT | 2020-10 | freeze | 124 | 125 |
| USDT | 2021-04 | freeze | 18 | 20 |
| USDT | 2023-08 | freeze | 15 | 16 |
| USDT | 2024-09 | freeze | 39 | 45 |
| USDT | 2024-09 | destruction | 10 | 15 |
| USDC | 2024-09 | freeze | 5 | 8 |

Total net difference 18 events (13 freezes, 5 destructions); all 2026 Jan–Oct count cells match. No implication that all matching counts contain identical event IDs. Targeted independent Tenderly RPC [PR #13](https://github.com/vaxatovich/crypto-research/pull/13), [run 46464005975](https://github.com/vaxatovich/crypto-research/actions/runs/46464005975) queries five affected token-months plus five block-index collisions from Sep 2025. Do not adjust individual event rows based only on reference counts.

## Matched Jan–Oct comparisons (provisional)

| Segment | Year | Freeze logs | Distinct addresses | Events/billion mean token supply | Share on top 5 days | Events/billion excluding top 5 days |
|---|---:|---:|---:|---:|---:|---:|
| USDT TRON | 2025 | 3151 | 3148 | 43.7264 | 38.24% | 27.0478 |
| USDT TRON | 2026 | 3816 | 3795 | 43.4839 | 19.00% | 35.2057 |
| USDT Ethereum | 2025 | 563 | 563 | 8.2575 | 14.92% | 7.0262 |
| USDT Ethereum | 2026 | 533 | 531 | 6.7645 | 23.08% | 5.2019 |
| USDC Ethereum | 2025 | 115 | 101 | 3.2447 | 43.48% | 1.8351 |
| USDC Ethereum | 2026 | 450 | 444 | 9.7193 | 68.67% | 3.0466 |

Remove top five days separately in each segment/year, remove corresponding supply observations, recalculate. USDC rise persists under trimming, but is less pronounced. Supply from previously documented DefiLlama data, independent supply reconciliation outstanding. USDT destroyed 383,221,796.262996 (ETH 2025 Jan–Oct) vs 144,192,949.744483 (ETH 2026); TRON 205,481,771.932404 vs 245,843,317.436222. Destruction is not amount frozen; not comparable with USDC wipe absent ABI verification.

## 90-day observed episode outcomes

Use observed events from 2020, not a verified initial state. By wallet, block/global index for ETH; exclude two TRON wallets with multiple transactions in same block. Freeze opens observed episode unless active; removal closes; destruction does not close. Exclude episodes without complete follow-up. Equal entry window Jan 1–Aug 2, fixed 90 days. Sensitivity excludes outcomes on largest release day while retaining denominator; not causal counterfactual.

| Segment | 2025 released / eligible | 2026 released / eligible | 2026 without largest release day |
|---|---:|---:|---:|
| USDT TRON | 76/2411 (3.15%) | 593/2553 (23.23%) | 146/2553 (5.72%) |
| USDT Ethereum | 11/376 (2.93%) | 72/395 (18.23%) | 22/395 (5.57%) |
| USDC Ethereum | 1/53 (1.89%) | 80/314 (25.48%) | 38/314 (12.10%) |

Largest release day USDT both chains 14 May 2026 (447/50 outcomes), USDC 12 May (42). Ethereum pre-2020 state not reconstructed; USDC 31 unmatched removals and 54 redundant additions in candidate dataset, must investigate before publication. No survival prediction.

## Address-level overlap on Ethereum

Jan–Oct 2025: 20 identical hex addresses among 563 USDT / 101 USDC unique freeze targets (union 644, Jaccard 3.11%). Jan–Oct 2026: 119 among 531 / 444 (union 856, Jaccard 13.90%). This is same-address overlap, not unique persons, common legal cause or coordinated timing.

Local reproducible CSVs and scripts produced in this conversation: veriql_monthly_reconciliation.csv, reconcile_veriql.py, comparative_matched_periods.csv, comparative_90d_cohorts.csv, ethereum_address_overlap.csv, compare_segments.py. Files not yet mirrored to repo. Targeted audit results not yet established. Remaining: resolve discrepancy logs, verify coverage and historical ABI, verify supply, reconstruct historical balances or agree narrower article scope. Do not confuse event frequency with probability that a user gets frozen or infer regulatory causation.
