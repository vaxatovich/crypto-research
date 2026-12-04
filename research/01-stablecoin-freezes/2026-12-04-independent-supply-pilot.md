# Independent supply pilot — 2026-12-04

Run [47382234118](https://github.com/vaxatovich/crypto-research/actions/runs/47382234118), [artifact 15864810833](https://github.com/vaxatovich/crypto-research/actions/runs/47382234118/artifacts/15864810833).
ZIP downloaded and inspected; 10 JSON files; SHA-256 1730d2a0c6e019e06c735fa958949a6a50b67ed2b8cb5bfd925b76c67da529ae matches GitHub.

Ethereum dRPC returned 10 candidate totalSupply values (atomic units, 6 decimals):
| UTC date | Block | USDT | USDC |
|---|---:|---:|---:|
|2020-01-31|9393153|2298550510565395|440729790000000|
|2022-12-31|16308189|32297366521996886|41470745677489550|
|2025-06-30|22820673|73812341693005909|41169901632419757|
|2025-07-31|23042513|79788546909523734|41622805924803213|
|2026-10-31|26316188|88301265725970534|47775422797780108|

PublicNode and Flashbots returned error 4444 for the binary search midpoint around block 13279073, earliest available 15500000. This is a block-location failure, not evidence that later target states are unavailable. Reuse dRPC boundary blocks and hashes for independent queries instead of repeating genesis-to-head search.
TRON PublicNode returned null during block lookup; TronGrid HTTP 429. Neither proves historical supply is zero or unavailable from all sources.
These are single-provider totalSupply candidates, not independently confirmed circulating supply. The original series already uses DefiLlama. Treasury exclusions and date alignment must be reconciled before validating the denominator. No extrapolation to other days; no change to balance coverage.
