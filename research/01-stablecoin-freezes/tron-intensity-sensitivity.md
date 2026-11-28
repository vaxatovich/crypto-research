# Sensitivity of normalized TRON freeze frequency to event clustering

Preliminary analysis of the [historical event dataset](tron-history-audit.md), by [Vadim Budkov](../../AUTHOR.md). Windows: 2025-01-01 to 2025-10-31 and 2026-01-01 to 2026-10-31, UTC. Each has 304 days. Counts are AddedBlackList logs, not distinct users. Denominator: daily circulating USDT supply from the DefiLlama extraction already documented.

| Metric | 2025 | 2026 |
|---|---:|---:|
| Freeze events | 3151 | 3816 |
| Days with events | 209 | 264 |
| Median daily count including zero days | 3 | 7 |
| Maximum daily count | 790 (July 12) | 179 (March 26) |
| Top five days, share of events | 38.2418% | 18.9990% |
| Events / billion mean supply, all days | 43.726358 | 43.483901 |
| Same metric excluding top day of each window | 32.776351 | 41.439322 |
| Same metric excluding top five days of each window | 27.047798 | 35.205732 |
| Median monthly events / billion monthly mean supply | 3.244636 | 4.198726 |

Removing days removes their events AND their daily supply observations. Ties ranked by date. The trimmed statistic describes equal-length remaining periods (303 or 299 days); it is not a replacement for the complete-period measure. Median monthly measure is based on ten monthly observations per year. A day with many events is not necessarily a single coordinated operation; actor and intent are not established. Complete-period normalized intensity is nearly flat; typical-month and trimmed intensity rose. No causal attribution to legislation.

Reproduction: group UTC events by day; left-join onto full daily supply calendar and fill absent event counts with zero. Group by calendar month for monthly sums and arithmetic mean daily supply. Rank daily event counts separately in each window, then recompute normalized metrics after excluding the top 1/5 days and corresponding supply observations. No independent supply validation beyond previous audit.
