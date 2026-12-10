# Historical blacklist ABI and state transitions — 2026-12-10

## Source audit
- [Tether reference source](https://github.com/tethercoin/USDT/blob/main/TetherToken.sol): AddedBlackList and RemovedBlackList set the mapping without requiring a state transition. DestroyedBlackFunds explicitly sets the blocked account balance to zero and decreases total supply. Issue/Redeem affect issuer balance; deprecation forwards calls. Reference code alone does not certify every deployed historical implementation.
- [Circle Blacklistable](https://github.com/circlefin/stablecoin-evm/blob/master/contracts/v1/Blacklistable.sol): blacklist/unBlacklist emit events even when the state is already the requested state; no transition precondition.
- [FiatTokenV2_1](https://github.com/circlefin/stablecoin-evm/blob/master/contracts/v2/FiatTokenV2_1.sol): initializer internally blacklists the token contract itself, without public blacklist event.
- [FiatTokenV2_2](https://github.com/circlefin/stablecoin-evm/blob/master/contracts/v2/FiatTokenV2_2.sol): initializer migrates existing blacklist flags and internally blacklists self without emitting Blacklisted for those calls. Do not count migration as new external enforcement. Contract self-blacklisting existed already in v2.1; do not attribute it uniquely to v2.2.
- [FiatTokenV1](https://github.com/circlefin/stablecoin-evm/blob/master/contracts/v1/FiatTokenV1.sol): ordinary Burn is a minter burning its own funds, not equivalent to Tether DestroyedBlackFunds. No equivalent arbitrary-account destruction method established in reviewed source. Do not report zero historical USDC confiscations based on absence of a collected signature.
- [Circle v2.2 announcement](https://www.circle.com/blog/announcing-usdc-v2-2) documents changes to blocklisting implementation and gas costs. Actual upgrade receipt and historical state remain to be independently checked.

## Local observed-state replay
Input: events_aggregate_reconciled.csv, 1156 USDC Ethereum logs, sorted by block-global log index. Initialize observed wallet state false (assumption; not proven pre-2020 state). Set state to true for Blacklisted, false for UnBlacklisted; retain every raw log. No same-wallet same-block multiple observed events. 930 additions, 226 removals. 54 additions (45 in 2025, 9 in 2026) and 30 removals (all in 2025, same wallet) do not change the reconstructed observed flag. All 84 are apparent no-ops pending actual historical state validation. 206 observed active addresses before 2024-01-08 upgrade. Contract self address absent in the collected add/remove logs. Local output regulatory_analysis/usdc_observed_transitions.csv.

| January–October | 2025 | 2026 |
|---|---:|---:|
| USDC freeze logs | 115 | 450 |
| Observed transitions to blacklisted | 101 | 441 |
| Apparent repeated additions | 14 | 9 |

Raw count increases 291.3%; observed transitions increase 336.6%. With previously used DefiLlama mean supply, normalized observed transition counts ~2.85 to 9.52 per billion (conditional). Direction of increase survives this sensitivity test; not a validated causal effect. Maintain event counts as primary comparable measure; label transition sensitivity separately. No silent deletion or modification to raw dataset.

## On-chain verification launched
[PR #22](https://github.com/vaxatovich/crypto-research/pull/22), [run 48467508729](https://github.com/vaxatovich/crypto-research/actions/runs/48467508729), head 51ac9bc48c5a904d31bab948da4f5a320c31b8d2, in progress at time of this note. Reconstruct existing USDC event inputs from saved artifacts, assert 1156 unique logs and 84 anomalies. Check 3 published upgrade transaction identities against two archive RPCs, read implementation slot and code hashes, self flags before/after each known upgrade; audit all observed pre-v2.2 active addresses at migration and all 84 apparent no-op events with receipts, block logs and historical flags. Representative Tether code/deprecation snapshots included. Known-upgrade verification is not an exhaustive discovery of all upgrades; need distinguish incomplete coverage and failed state reads. No on-chain results credited yet.

TRON balance coverage unchanged at 8150/9178 candidates; SQD 529 external overload. Circulating supply independent verification remains outstanding. No article started, no new hypothesis or chain added.
