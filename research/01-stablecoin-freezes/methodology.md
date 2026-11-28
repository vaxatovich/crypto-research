# Stablecoin freezes: pilot protocol

Study question: do stablecoin freezes grow faster than the circulating supply? Secondary question: did the observed pattern change after GENIUS Act milestones? Temporal association alone cannot establish causation.

Pilot period: 2026-10-01T00:00:00Z inclusive to 2026-11-01T00:00:00Z exclusive. Scope: USDT on Ethereum and TRON, USDC on Ethereum. Collect emitted blacklist/unblacklist and USDT destroy events. Record raw logs and exact UTC block timestamps. Compare historical ABI implementations and verify topic mappings, contract addresses, chain IDs, and event decoding before interpreting records. Separate repeat logs from genuine state transitions; reconstruct prior blacklist state from contract inception. Use chain + contract + transaction hash + log index as the identity.

Validation gates:
1. Confirm provider coverage and historical log availability. Compare independent provider results or an independent indexed log query by ID; verify discrepancies and all major outliers. Match a seeded random sample of at least 30 events to transaction receipts (or all if fewer).
2. Probe archival balanceOf before freeze blocks. Check same-block and intra-transaction balance changes, including mint/burn and nonstandard balance adjustments. Missing balances remain null. Do not label prior-block snapshots exact. Establish at least 95% reliable balance coverage before publication of total amounts, and investigate missingness.
3. Validate daily circulating supply by token and network, not global denominator. Distinguish gross flow from stock. For year comparisons, use equal-length windows or explicit partial-year labels. Normalize summed freeze-event balances by time-weighted average supply; avoid interpreting this as individual probability of a freeze.
4. Test concentration using medians and upper percentiles, top 1% and outlier sensitivity. Measure unfreeze episodes only with equal follow-up horizons; incomplete histories are censored.
5. Verify legal dates from official sources and distinguish signing, rulemaking and effective dates. Document concurrent policy changes and alternate explanations. Do not claim causality from before/after comparisons alone.

Pilot acceptance is not automatic on successful script execution. A separate reconciliation and historical ABI review are required. No article until these gates are satisfied or scope is explicitly narrowed to independently verified metrics.
