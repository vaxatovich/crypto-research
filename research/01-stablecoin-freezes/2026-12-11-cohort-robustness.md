# Cohort robustness — 2026-12-11

Source: [observed 90-day cohorts](2026-11-30-independent-reconciliation.md). Aggregate sensitivity, not a new event-level replay. Equal entry windows and 90-day follow-up. Largest 2026 release day removed from numerator only.

| Segment | Raw rate ratio 2026/2025 | Trimmed rate ratio | Trimmed difference pp | Additional 2025 releases needed to erase trimmed difference (fixed denominator) |
|---|---:|---:|---:|---:|
| USDT TRON | 7.369 | 1.814 | 2.567 | 62 |
| USDT ETH | 6.231 | 1.904 | 2.644 | 10 |
| USDC ETH | 13.503 | 6.414 | 10.215 | 6 |

Formula: RR=(b/m)/(a/n), trimmed RR=(c/m)/(a/n), difference=100*(c/m-a/n), threshold=ceil(c*n/m-a). Threshold is a hypothetical outcome reclassification, not an estimate of missing releases. For USDC the threshold is small; the 84 verified no-op logs cannot be assumed to map one-to-one to cohort changes. Replaying observed transitions with upgrade state and exact event order is still required before definitive cohort claims. No independent supply data or new balances acquired. No change to raw events or study scope.
