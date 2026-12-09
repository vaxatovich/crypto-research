# Residual discovery and verification, 2026-12-09 UTC

Fixed working cohort: 145. This report does not settle inclusion or infer complete routes.

Baseline: 79 incidents with identifiers or candidate evidence; 48 with successful receipt/block validation (234 transactions); 66 without identifiers.

## Executed runs

- [Residual discovery and receipt validation](https://github.com/vaxatovich/crypto-research/actions/runs/48233286336), [artifact](https://github.com/vaxatovich/crypto-research/actions/runs/48233286336/artifacts/16251775606). 66 residual rows screened, 8 new rows with transaction candidates; 201 candidates checked across 91 rows, 106 successful transaction/receipt validations across 26 rows; 87 date-proximate transactions across 22 rows (±3 days); 94 unavailable/mismatched RPC results and 1 not confirmed.
- [Direct source validation](https://github.com/vaxatovich/crypto-research/actions/runs/48233738993), [artifact](https://github.com/vaxatovich/crypto-research/actions/runs/48233738993/artifacts/16251391203). 11 disjoint residual rows with identifiers (7 with transaction candidates, 4 address-only); 12 candidates, 10 successful receipts across 6 rows, all within ±3 days; 2 unavailable/mismatched RPC results. Disjointness checked by the workflow.

## Cumulative coverage

| Metric | Baseline | Current |
| --- | ---: | ---: |
| Cohort | 145 | 145 |
| Rows with identifiers or candidate evidence | 79 | 98 |
| Rows with transaction/receipt validation | 48 | 80 |
| Validated transaction records | 234 | 350 |
| Rows without identifiers | 66 | 47 |

Remaining without identifiers by year: 2020: 0; 2021: 6; 2022: 4; 2023: 4; 2024: 10; 2025: 9; 2026: 14.

Successful receipts establish existence and execution, not illicit provenance, economic role, first withdrawal, incident-wide completeness, or T80. Address-only leads require independent attribution. The date tolerance is only a screening rule. Do not count preparation, test, minting or recovery transactions as proven stolen-fund transfers. The first residual execution failed due to an omitted dependency installation; workflow was corrected and subsequent runs succeeded. No route metrics were generated. Continue only with residual rows, RPC exceptions, economic-role validation and the existing fixed checklist.
