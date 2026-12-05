# Six-date Ethereum supply retry audit

Run 47462095925, artifact 15908715185, head d878a7a4fb98fb870c57fd0cfdd578f0e9d908b6. ZIP SHA256 84d4ac4da61c710e2008a5274eecefc925619dfdd1ae4d7c45248901e1dddb4f matches GitHub; CRC passes. Six JSON files, 24 observations, 12 paired values. For each token/date, dRPC and Tenderly agree on block, hash, timestamp, next_timestamp, raw and decimal atomic value. Python integer decoding matches raw; timestamp < next UTC midnight <= next_timestamp. No errors in this batch.

Date | Block | USDT atomic | USDC atomic
---|---:|---:|---:
2021-06-30 | 12738508 | 30912401959975130 | 24333051840039550
2021-07-31 | 12936339 | 30910372128832284 | 26523087906759550
2021-08-31 | 13136426 | 33873006368948501 | 26127432220169550
2021-09-30 | 13330089 | 33861598607967472 | 28707404615519550
2021-10-31 | 13527858 | 33833766415899222 | 30237102516049550
2021-11-30 | 13717846 | 37828710009874796 | 34560319015459550

These are contract totalSupply, not circulating supply. RPC backend independence not established; next-block timestamps are reported by the collection script, not independently re-queried in this audit. Prior 42/164 count implies 54/164 if all six dates are distinct from prior successful dates; deduplicate before final consolidation. Remaining work: 55 previously failed dates, daily supply, treasury adjustment, TRON balance recovery and independent audit. No scope change.
