# Independent October supply audit and TRON diagnostic — 2026-12-10

## October Ethereum totalSupply
Downloaded artifacts 16098741172, 16098440568, 16097428385, 16098381439 from run 47904440718. All four ZIP CRC checks passed. Offline validated all 31 dates, both tokens and both providers (124 observations, 62 pairs). Each pair agrees on block number/hash, last block timestamp and next timestamp (bracket UTC end of day), raw uint256 and decoded decimal quantity. No duplicates or missing dates. Compare exact six-decimal token units against existing DefiLlama circulating supply rows.

| Token | Mean daily totalSupply | Mean daily circulating supply | Gap as % of totalSupply |
|---|---:|---:|---:|
| USDT Ethereum | 88302230926.2726591 | 73048884023.8387097 | 17.2740 |
| USDC Ethereum | 48218070082.7867641 | 44684750618.0967742 | 7.3278 |

Using totalSupply instead of circulating supply reduces October normalized freeze counts by 17.274% USDT and 7.328% USDC. These quantities are distinct estimands; the gap does not establish the exact treasury balance or correctness of either circulating estimate. All 62 paired October totalSupply values reconcile across the two recorded RPC responses, not full 2020–2026 circulating supply. Local output regulatory_analysis/october_supply_reconciliation.csv and october_supply_archive_checksums.csv. Files not mirrored here.

## TRON
Existing consolidated status unchanged: 8150/9178 candidates, 848 empty history unverified, 176 unavailable, 4 ambiguous. Of 790 July 12 2025 freezes, 679 have unverified empty history and 111 positive controls. New bounded pilot [PR #21](https://github.com/vaxatovich/crypto-research/pull/21), [run 48466690476](https://github.com/vaxatovich/crypto-research/actions/runs/48466690476), tests independent SQD archival logs with six unknown and six positive-control wallets. SQD documents historical coverage and a free development endpoint: https://sqd.dev/chains/tron/ and https://sqd.dev/learn/usdt-on-tron/. Pilot checks freeze tx identities, explicitly continues filtered stream until terminal block, compares pre-freeze transfer sums. Non-transfer mutations and prior destructions must still be considered; never classify incomplete history as zero. No new TRON candidate count yet. No full money-trail investigation or new scope.

### SQD pilot outcome
Run 48466690476 completed with failure. Artifact 16363338803 downloaded, ZIP CRC passed. The first request (known freeze control block range 73880787–73882857) returned HTTP 529, provider code `overloaded`, message `Service is overloaded, please try again later`. No freeze controls or transfer histories returned. Zero newly validated balances. Do not repeatedly query the overloaded endpoint or treat failure as empty history. A later bounded single-block health/control check with backoff is reasonable if the public service is available; further full-history queries require a successful pilot and compliance with provider limits. Existing TRON coverage remains 8150/9178 candidates (88.8%).
