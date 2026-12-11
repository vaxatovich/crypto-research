# H3 USDC no-op exclusion sensitivity — 2026-12-11

Inputs: regulatory report commit 06cbec8b4e70f8dc97e66efedfb0622428cb7133, matched Jan–Oct 2025/2026 counts 115/450 and <=1000 shares 47.83%/77.78%, uniquely implying integer counts 55/350. Verified no-op correction reported in commit 1b258efae9157bdfb78f36e1ae726f086ed54916 gives matched transitions 101/441 (14/9 exclusions). Conditional on these being the identical cohort windows and exclusions being subsets of the original freeze logs, the qualifying count after removing k logs lies in [max(0,a-k),min(a,n-k)]. Divide by n-k. No assumptions about which balances were excluded.

2025: 41/101 to 55/101 = 40.5941–54.4554%. 2026: 341/441 to 350/441 = 77.3243–79.3651%. Minimum increase 22.8689 percentage points. This is a conservative deterministic bound, not a confidence interval. It establishes robustness to no-op removal alone, not independent balance validity, unique-wallet targeting, or causality. Exact post-exclusion shares require row joins. Raw events retained. No new blockchain data or change to TRON coverage. The calculation is reproducible with Python: for n,a,k in [(115,55,14),(450,350,9)]: print(max(0,a-k)/(n-k),min(a,n-k)/(n-k)).

The previous H3 TRON bounds remain conditional on candidate validity. No scope changes. No new Actions on the previous H3 report push were returned by GitHub.
