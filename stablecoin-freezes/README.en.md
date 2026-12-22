# Stablecoin blocklist analysis

[Vadim Budkov](https://github.com/vaxatovich/crypto-research/blob/main/AUTHOR.md) · [Русский](README.md) · [Sources](SOURCES.md)

Standalone analysis for USDT on Ethereum and Tron and USDC on Ethereum from January 2020 through October 2026 UTC. Python 3.10+ with the standard library is sufficient. Run from the repository root.

~~~sh
python3 stablecoin-freezes/test_release.py
~~~

This offline test generates seven fictional events. It checks missing versus zero values, repeated additions, burns before removals, normalization and detection of corrupted files. Passing the fixture does not validate historical data.

## Replicate with a separately authorized local snapshot

The public module excludes provider datasets. Place the v1.0 snapshot outside the repository. Pass the directory containing data/events.csv, data/supply.csv, SHA256SUMS and expected.json.

~~~sh
python3 stablecoin-freezes/reproduce.py ../stablecoin-freezes
~~~

The command checks hashes and reference values, then writes results/summary.json, results/rates.csv and results/cohort.csv next to the snapshot. Check for PASS before reading existing outputs. The optional prepare.py exporter reads the separate v1.6 audit folder and writes only CSV files.

The main rate divides January–October additions by mean daily circulating value in USD billions. The daily sensitivity sums daily ratios instead. A cohort tracks the first observed addition per chain, token and address for 365 days. The nominal sum can count funds more than once. Neither losses nor individual risk can be inferred. Full archival replay remains outside the scope of this module.

## Article tables and charts

For this optional step install Pillow and DejaVu Sans. Run `python3 stablecoin-freezes/article.py ../stablecoin-freezes` with the snapshot location as the last argument. The script verifies inputs and generates the extended CSV tables and 16 PNG figures in the snapshot results directory. Set FONT_REGULAR and FONT_BOLD to override font paths.
