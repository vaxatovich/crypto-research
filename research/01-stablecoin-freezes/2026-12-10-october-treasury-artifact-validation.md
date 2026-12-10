# October 2026 Ethereum treasury artifact validation

Run 48492804706, artifact 16375691074, head a2ece984ec9a08ab6d6313743672cbe2377912d5. Downloaded ZIP SHA256 4b418e0552a94c1e1d24a3be486dd6ff420c5f0296185eb940c6dd22c3b2c616 matches GitHub metadata; ZIP CRC test passed. Both JSON members inspected. All 62 unique date/token pairs (31 blocks per token) pass exact integer checks: provider block hashes equal recorded hash, raw hex decodes to recorded treasury integer for both providers, and (totalSupply_raw - treasury_raw)/1e6 equals reported native less configured treasury. Both date residual calculations independently recomputed with Decimal.

| Token | Same-date treasury vs reported unreleased MAE | Next UTC date MAE | Next-date matches within 1 token | Next-date circulation residual range |
|---|---:|---:|---:|---:|
| USDT | 182540009.78 | 1209677.60 | 30/31 | 12571474395.15–13030598643.66 |
| USDC | 16846151.77 | 3051232.67 | 0/31 | 3406418917.09–3633656187.30 |

Next UTC date substantially improves treasury alignment, but does not establish timestamp convention for all historical data. Mean next-date residual native less treasury minus reported circulation: USDT 12822038932.09; USDC 3519350940.64. These residuals are not independently attributed to bridges; bridge allocation, other excluded balances and date conventions require separate evidence. Native totalSupply minus one configured treasury address is not chain circulating supply. Artifact contains no explicit block timestamp field; this check validates internal block hash agreement, not independent timestamp retrieval or full historical coverage. Do not substitute these values as verified circulation denominators. No change to TRON coverage or H1–H6 scope.

Reproduction: read results.json; assert unique (date,token); for each provider compare block_hash and int(raw,16) with int(balance_raw) and int(treasury_raw); recompute all differences with Decimal; group by token and date convention, compute mean absolute treasury-minus-reported-unreleased and min/max circulation residual.
