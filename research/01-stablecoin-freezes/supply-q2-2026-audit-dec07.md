# Q2 2026 Ethereum totalSupply artifact audit

2026-12-07. Run https://github.com/vaxatovich/crypto-research/actions/runs/47811452851; head 2244c1241556c764195c9089474fe5edd7267b22.

Downloaded all 12 ZIPs; locally computed SHA256 matched GitHub digest 12/12; ZIP CRC test passed 12/12. Artifact IDs: 16055697687, 16056213415, 16056273033, 16056621964, 16056925079, 16056995800, 16057036503, 16057050549, 16057411615, 16057670526, 16057761012, 16058105565.

Parsed JSON: 91 distinct dates April 1–June 30 inclusive, 364 observations, 4 per date. For each date and token (USDT/USDC), 182/182 pairs have distinct endpoint URLs and identical block, block_hash, timestamp, next_timestamp, raw and total_supply_atomic. 364/364 raw values match 64 hex digits and decode to reported integer; timestamp < next UTC midnight <= next_timestamp; both timestamps congruent to Beacon genesis 1606824023 modulo 12. No duplicate dates or missing dates. This is an internal consistency audit, not independent canonical block verification. RPC backend independence unproven. Treasury balances and circulating supply not established. Prior reported 278 dates plus 91 = 369 candidate dates (14.78% of 2496); prior dates not reaudited. No TRON progress in this cycle.
