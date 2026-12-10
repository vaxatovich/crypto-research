# TRON external balance reference and updated economic bounds — 2026-12-10

## Updated internal balance coverage

Joined original consolidated 9,178 freeze records to the 21 pilot and 118 mass reverse-ledger candidates by (transaction hash, log index), checking wallet, timestamp, nonnegative integer balance and non-overlap. Candidate total remains 8,289/9,178 (90.31%), not independently verified historical states. The 139 additions contribute 120,409,695.669231 USDT to the sum of known candidate event balances, not a new count of unique capital.

Matched January–October:
| Metric | 2025 | 2026 |
|---|---:|---:|
| Freeze events | 3151 | 3816 |
| Candidates | 2329 | 3768 |
| Missing | 822 | 48 |
| Coverage % | 73.91 | 98.74 |
| Sum of candidate balances, USDT | 736180798.179044 | 2582972397.511218 |
| Positive candidate median, USDT | 50049.949488 | 81153.8832665 |
| At most 1000 USDT: conditional lower and upper share % | 28.34–54.43 | 21.41–22.67 |

Bounds use all event rows as denominator and assign all missing records first above, then at/below the threshold. Conditional on candidate balances being correct, not statistical confidence intervals. The two intervals do not overlap. Total candidate sums cannot be compared as full population amounts because of different coverage; repeated freezes can double count capital. Local reproducible update_tron_bounds.py and tron_updated_balance_bounds.csv.

## External published dataset comparison

Source: [TrustSniffer Security Research](https://trustsniffer.github.io/trustsniffer-security-research/data/stablecoin-freezes.html), CC BY 4.0, [pinned source](https://github.com/trustsniffer/trustsniffer-security-research/blob/d7b1d253be754cc1651a3e628c7465f016e4c0ab/data/stablecoin-freeze-events.csv). Attribution: TrustSniffer, https://trustsniffer.com/usdt-freeze-tracker. Source blob 6d35634dc17f36f56b668688a73a1a9df15747d7; SHA256 d08ceb2645ac19e971cc77b32b1630a3587a7f2606f72f61e0cff770ea6d3c78. Source CSV 12,650 rows across networks/actions. 7,265 valid TRON USDT freeze identities in study window, 36 external rows with invalid identity excluded. Match by tx hash, normalized address with Base58 checksum, block number and UTC timestamp, not approximate date or wallet alone. All 7,265 valid identities matched; no duplicate keys. [Run 48498552495](https://github.com/vaxatovich/crypto-research/actions/runs/48498552495), artifact 16377823594. ZIP SHA256 01254d65dd4c80f10925db7f7c8fd0175c0d0c998b5149ac9fe84494f46bb154. Downloaded archive, CRC pass and independent local recomputation of all 9,178 comparisons from original consolidated records, audited reverse candidates and pinned external CSV. Local audit_tron_external_reference.py and tron_external_reference_comparison.csv.

| Group | Count |
|---|---:|
| Existing internal candidates with external counterpart | 6407 |
| Exact balance agreement | 1472 |
| Nonexact difference <=0.01 USDT | 2236 |
| Difference >0.01 and <=1 USDT | 197 |
| Difference >1 USDT | 2502 |
| Existing internal candidates absent externally | 1882 |
| Internally missing, external value zero | 851 |
| Internally missing, external positive | 7 |
| Internally missing, absent externally | 31 |

3,905/6,407 overlapping candidate balances agree within one token (60.95%). Of 2,502 discrepancies, 1,149 external zeros correspond to nonzero internal candidates; median absolute difference 22,671.369511 USDT. Do not assume either source correct in discrepancies. On July 12, 2025, 675/679 internal empty-history cases have external zero, 4 absent. Of 111 same-day positive controls, 90 exact, 4 <=0.01 nonexact, 6 <=1 (above 0.01), 11 >1; four of these discrepancies have external zero with internal positive candidate. External balance provenance and zero semantics not sufficiently established; publication's column description says empty when not recorded, but independently establishing method and historical state is still necessary. This is external corroboration, not independent confirmation of exact historical balance; no automatic promotion. New validated candidates in this cycle: 0. Keep 8,289/9,178 and 431 short of 95%.

Next priority: resolve external zero semantics and test a small targeted sample of the 7 externally positive but internally missing values and disagreement controls with a genuinely independent historical transfer index/receipt-based evidence. TRON native eth_call documentation says historical block identifiers can still execute against latest state, so do not mistake old-block reads for archived balance: https://developers.tron.network/reference/eth_call. If no independent free source is accessible, document blocker and report conditional bounds rather than claiming completion. No expansion of scope.
