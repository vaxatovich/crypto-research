# TRON USDT: external reconciliation and 90-day cohort outcomes

Preliminary, as of 28 November 2026. Author: [Vadim Budkov / Вадим Будьков](../../AUTHOR.md).

Input: 11,438 events from [TronGrid run 46153630034](https://github.com/vaxatovich/crypto-research/actions/runs/46153630034), artifact 15266462405. See [history audit](tron-history-audit.md).

## External checks

- [TRON Checker monthly reports](https://usdt.chikocorp.com/usdt-blacklist-tracker/reports): all 77 published month-level AddedBlackList counts from June 2020 through October 2026 match our own extraction; five earlier 2020 months are zero in our extraction but not published in the external archive.
- [TronNRG](https://tronnrg.com/en/blog/usdt-freeze-statistics-tron/) reports using Google BigQuery TRON logs. Its reported destruction counts (1,270) and approximate amount (607.9 million USDT) match ours; its observation cutoff is later (2 November), and its distinct-address metric is not identical to an event count. This is an external aggregate check, not an independent row-by-row reexecution of BigQuery.
- [FreezeCheck](https://freezecheck.org/research/) documents the 447-release cluster on 14 May 2026; the same 447 events appear in our eligible cohort.

## Episode method

Group events by wallet; sort by block and transaction-local index. Exclude two wallets with multiple transactions in the same block because transaction ordering is not available. A freeze opens an episode unless already active; unfreeze closes it. Destruction does not close the blacklist episode. There are 26 redundant additions and one unmatched removal. 9,150 observed episodes. Use a 90-day fixed follow-up, with end exclusive at 2026-11-01 UTC; omit episodes without complete follow-up. Rates are descriptive, not predictive.

| Start year | Episodes | Eligible for 90d | Unfreeze within 90d | Destruction within 90d | Unfreeze share |
|---|---:|---:|---:|---:|---:|
| 2020 | 14 | 14 | 0 | 11 | 0% |
| 2021 | 21 | 21 | 0 | 11 | 0% |
| 2022 | 311 | 311 | 2 | 215 | 0.64% |
| 2023 | 271 | 271 | 11 | 13 | 4.06% |
| 2024 | 1223 | 1223 | 19 | 7 | 1.55% |
| 2025 | 3507 | 3507 | 116 | 14 | 3.31% |
| 2026 | 3803 | 2553 | 593 | 1 | 23.23% |

Matched start windows January 1–August 2: 2025: 76/2411 = 3.15%; 2026: 593/2553 = 23.23%. Sensitivity check counting May 14, 2026 mass releases as omitted outcomes (denominator unchanged): 146/2553 = 5.72%. This is not a counterfactual causal estimate.

## Balance reconstruction

[Run 46155086459](https://github.com/vaxatovich/crypto-research/actions/runs/46155086459), artifact 15267795053: 14 selected freeze→destruction pairs across years yielded conditional estimates, all with zero transfers reported between events. Candidate population: 275 pairs with destruction within 14 days. Selection is not representative. Need nonzero transfer positive controls, independent transfer index verification and historical ABI review before using these as reliable freeze balances.

Ethereum collection still incomplete at time of writing. No claim of verified entire stablecoin market coverage or causal regulatory impact.
