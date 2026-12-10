# Regulation and AML: matched event windows and balance-distribution sensitivity — 10 December 2026

## Scope and inputs
Tether and Circle are equal study objects. USDT TRON, USDT Ethereum, USDC Ethereum, 2020-01-01 to 2026-10-31 UTC. Existing consolidated event dataset contains 17,397 logs (13,287 additions, 1,562 removals, 2,548 USDT destruction logs). DefiLlama daily circulating supply: 7,488 observations; independent reconciliation still outstanding. Ethereum balances: 4,109 candidates, independent sample 97/97 boundary matches. TRON consolidated archive 15456853370 (run 46586116032), 9,178 records, 8,150 candidate_ledger_reconciled; 848 empty_history_unverified, 176 unavailable, 4 ambiguous. Archive CRC verified in this cycle. These are candidate-state estimates, not certified exact balances throughout the population.

## Documented milestones
| Date UTC | Type | Source and interpretation |
|---|---|---|
| 2022-08-08 | Sanctions | [OFAC Tornado Cash designation](https://home.treasury.gov/news/press-releases/jy0916); Circle and Tether have different public responses. |
| 2023-12-01 | Tether policy | [Voluntary secondary-market SDN controls decision](https://tether.io/news/tether-introduces-new-policy-to-strengthen-ecosystem-security/). Decision date, not announcement date. |
| 2024-05-02 | Tether AML infrastructure | [Chainalysis monitoring announcement](https://tether.io/news/tether-enhances-compliance-measures-with-chainalysis-ecosystem-monitoring-solution/). Operational deployment date not independently established. |
| 2024-06-30 | EU regulation | [MiCA titles III/IV apply](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng). |
| 2024-07-01 | Circle policy | [MiCA compliance and French issuance announcement](https://www.circle.com/fr/pressroom/circle-is-first-global-stablecoin-issuer-to-comply-with-mica-eus-landmark-crypto-law); adjacent to MiCA, not a separate identifiable shock. |
| 2024-09-10 | TRON AML infrastructure | [T3 FCU public announcement](https://tether.io/news/tether-tron-and-trm-labs-establish-first-ever-private-sector-financial-crime-unit-to-combat-crypto-crime/). Actual operational start may precede announcement. |
| 2025-03-21 | Sanctions | [Treasury removes Tornado Cash sanctions](https://home.treasury.gov/news/press-releases/sb0057). |
| 2025-07-18 | US legislation | [GENIUS Act enactment](https://www.govinfo.gov/content/pkg/PLAW-119publ27/html/PLAW-119publ27.htm). Not the general effective date. |

## Calculations executed locally
216 rows = eight milestones x three token-chain segments x three matched window sizes (90/180/365 days) x three trims (none, exclude top 1/top 5 freeze-count days per side). Day of event excluded. Zero-event calendar days retained. Normalization: number of freeze logs divided by mean daily circulating supply in billions; equal-duration comparisons. Trim removes matching supply observations and events, ties broken by date. Undefined ratio if pre-window rate is zero; no arbitrary pseudocount. No causal identification or statistical significance claim; windows overlap, secular trends, case mix, enforcement operations and supply shifts are confounders. Selected known milestones motivated by prior research, not prospectively registered. 

| Milestone | Segment | 90d change % | 180d change % | 365d change % | 365d trimmed top 5 change % |
|---|---|---:|---:|---:|---:|
| T3 | USDT TRON | 55.3 | 72.8 | 197.3 | 149.87 |
| T3 | USDT ETH | -13.2 | -43.7 | -47.3 | -27.15 |
| T3 | USDC ETH | 746.5 | 4.7 | 35.6 | 142.51 |
| GENIUS | USDT TRON | -59.7 | -53.7 | -10.0 | 11.11 |
| GENIUS | USDT ETH | 23.5 | 2.1 | -13.7 | -11.28 |
| GENIUS | USDC ETH | 89.9 | 183.1 | 323.0 | 95.91 |
| Tether SDN policy | USDT ETH | 141.3 | 188.3 | 204.5 | 186.21 |

T3 association with higher normalized TRON USDT activity persists at all three untrimmed horizons and after annual trimming. USDT Ethereum moves in the opposite direction. GENIUS enactment association is heterogeneous: annual USDC increase persists with trimming, TRON sign reverses, ETH USDT direction depends on horizon. Do not claim law caused any increase. T3 USDC 90d change is from only 2 to 18 events, unstable low baseline.

## H3: small balance distribution, matched Jan-Oct 2025 and 2026
Fixed thresholds 0/100/1000/10000/100000 token units. Bounds on share at or below threshold = observed qualifying candidates / all freeze logs, and (observed qualifying + all missing)/all freeze logs. Not confidence intervals; conditional on candidate correctness. TRON unverified empty histories are missing, never treated as confirmed zeros. Repeated freeze logs counted as events, not people. Results:
| Segment | Year | Coverage | Share <=1000 (bounds) | Median positive candidate balance |
|---|---|---:|---:|---:|
| USDC ETH | 2025 | 115/115 | 47.83% | 52629.13 |
| USDC ETH | 2026 | 450/450 | 77.78% | 67354.63 |
| USDT ETH | 2025 | 563/563 | 12.79% | 53499.88 |
| USDT ETH | 2026 | 533/533 | 23.64% | 63004.70 |
| USDT TRON | 2025 | 2314/3151 | 28.21–54.78% | 50049.95 |
| USDT TRON | 2026 | 3674/3816 | 20.83–24.55% | 80418.45 |

USDC zero candidate share increased 41.74% to 74.22%; USDT ETH 6.22% to 13.70%. Positive-balance medians increased, so do not conflate more empty-wallet restrictions with targeting smaller funded wallets. TRON conditional worst-case bounds for <=1000 do not overlap; the share decreased, not increased. H3 uniform expansion to smaller wallets not supported. Denominator is freeze events, not at-risk wallets.

## Next fixed tasks
Consolidate and independently validate TRON candidates; resolve missing coverage or explicitly publish bounds. Independent supply and historical ABI checks remain outstanding. H1/H2/H4/H5 existing comparative analyses remain preliminary; H6 event-window descriptive analysis completed, causal claim unsupported. No expansion into tracing entire money flows. Local scripts and CSV results produced in chat /mnt/data/regulatory_analysis/ (not mirrored in repo by this commit). 
