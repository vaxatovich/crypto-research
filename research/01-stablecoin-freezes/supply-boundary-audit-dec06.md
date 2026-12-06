# Ethereum supply boundary audit — 2026-12-06 UTC

Run 47663771406, artifact 15993043329, head b84e51c512ef762b3afa44cba9a180563a2c900d. Downloaded ZIP SHA256 40d24ea903109c45d8f6d21442f1b08360cabc478bc44ccb3eb7ab872cebb9ee matches GitHub digest; all five ZIP CRC checks pass.

Parsed five JSON files, 20 observations, ten token/date pairs (dRPC and Tenderly). For each pair compared block, block_hash, timestamp, next_timestamp, raw and total_supply_atomic: all ten match. For each date computed next midnight UTC and checked timestamp < midnight <= next_timestamp: all ten pass. Parsed raw hex as integer and compared to decimal atomic amount: all ten pass. These are consistency checks on artifact contents, not independent proof of RPC backend provenance or successor block identity.

| UTC date | block | USDT atomic | USDC atomic |
|---|---:|---:|---:|
|2020-01-31|9393153|2298550510565395|440729790000000|
|2022-12-31|16308189|32297366521996886|41470745677489550|
|2025-06-30|22820673|73812341693005909|41169901632419757|
|2025-07-31|23042513|79788546909523734|41622805924803213|
|2026-10-31|26316188|88301265725970534|47775422797780108|

These are repaired control dates, not ten additional unique dates/tokens. Do not treat totalSupply as circulating supply; treasury balances, daily coverage, independent TRON supply, TRON balance repair and independent validation remain open. Next: expand verified boundary method to daily dates in bounded batches, preserve successor block evidence and compare treasury-adjusted measures. No causal inference about GENIUS Act.
