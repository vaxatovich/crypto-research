# August 2025 Ethereum supply artifact audit

Run 47735599539, head 9eb1e96b6096f2b8333a5c4785b0205be061eb06. Four ZIPs downloaded and SHA256 matched GitHub metadata; CRC checks passed.

| Artifact | SHA256 |
|---|---|
|16025320012|e70ea0136c67f2697a79c9ad2d8b74ba7a72b464cce9e90112d27928016ff466|
|16024900482|fafc2288070b01515259a1ecf724b22dc56444fcb1c87f417b99d7d67145a10f|
|16023928648|d7924d4e25b4653ac405b37eed355d2da275ffe844411fb91b10da31aa53daf6|
|16023797551|bf372251c2de043edc808705f3cc5156572065d12ebb90b3747e2f947641ecd0|

31 unique dates Aug 1–31; 124 observations; 62 token/day pairs match across distinct endpoints on block, block hash, timestamp, next timestamp, raw and atomic value. 124/124 raw values are 32-byte hex and decode to reported integer; 124/124 bracket next UTC midnight; both timestamps conform to Beacon genesis 1606824023 modulo 12. No adjacent daily block height increment exceeds elapsed slots. These are internal consistency checks, not independent canonical block or state verification. No treasury adjustment; totalSupply is not circulating supply. TRON unchanged. Do not repeat these dates for the same RPC checks. Prior reported 35 dates plus 31 August dates gives 66 candidates, subject to prior coverage verification.
