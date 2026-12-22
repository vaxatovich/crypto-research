# Crypto Research Toolkit

Reproducible on-chain research tools initiated by [Vadim Budkov (Вадим Будьков)](AUTHOR.md), a crypto, Web3 and FinTech content marketer and strategist. The first research project studies USDT and USDC freeze events and stablecoin supply. Intended for independent research and articles for Altcoinlog.

Инструменты для воспроизводимых исследований криптовалютного рынка. Первый проект посвящён динамике заморозок USDT и USDC. [Об авторе / About the author](AUTHOR.md) · [Website](https://vadimbudkov.vercel.app/) · [Telegram](https://t.me/borisaguero).

## Status

The January 2020 – October 2026 study is complete. The frozen v1.0 snapshot covers 17,397 events across Ethereum (USDT and USDC) and Tron (USDT). The [replication module](stablecoin-freezes/README.en.md) includes offline checks, calculations and chart generation. The input snapshot is distributed separately for authorized review. The instructions below describe the earlier pilot only.

Исследование за январь 2020 — октябрь 2026 года завершено. В снимке 17 397 событий, из них 13 287 блокировок. Для 12 398 блокировок восстановлены балансы. Оставшиеся 889 пропусков в Tron не приравниваются к нулю. [Расчеты и графики](stablecoin-freezes/README.md) · [Методика](stablecoin-freezes/METHODS.md). Снимок данных предоставляется отдельно для проверки. Ниже описан ранний пилот.

## Run on GitHub Actions

The workflow runs on a push changing its YAML file, or manually via Actions → Stablecoin freeze pilot → Run workflow. Download the `stablecoin-pilot` artifact from the run. The job has read-only repository permissions and does not commit data. GitHub Actions minutes and RPC limits may apply. Public repository visibility is optional for research but needed for public discoverability of the author profile. No paid service is required to attempt the pilot; free archival coverage is not guaranteed.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python collectors/stablecoin_freezes.py --start 2026-10-01 --end 2026-11-01
```

Optional `ETHEREUM_RPC_URLS` / `TRON_RPC_URLS`: comma-separated JSON-RPC endpoints. Optional `TRONGRID_API_KEY` as a GitHub secret or local environment variable; never commit credentials. `--chain ethereum` or `--chain tron` isolates a network. `--balance-limit` controls the number of archive calls per contract (default 10). A nonzero exit code flags a collection or supply failure. Inspect the manifest even if the job succeeds.

## Outputs

- `output/<start>_<end>/raw/`: original log arrays with range, retrieval time and provider host; checkpoints reused on the same filesystem.
- `events.csv`: decoded, deduplicated log records; raw integer token amounts (6 decimals for the specified contracts). An event is not necessarily a state transition.
- `manifest.json`: scope, collection status, coverage and balance probe counts. No silent skipping of failed ranges.
- `supply/`: raw DefiLlama response; schema and historical coverage must be validated before analysis.

Previous-block balance is not exact pre-event balance. Cross-provider validation and same-block balance corrections are mandatory before using the amounts in an article. The prototype does not reconstruct the entire blacklist lifecycle or historical balances from transfers. To establish initial blacklist state, history before 2020 must be collected and reconciled.

[Research methodology](research/01-stablecoin-freezes/methodology.md)

## Source documentation

- [Ethereum JSON-RPC](https://ethereum.org/developers/docs/apis/json-rpc/)
- [TRON eth_getLogs](https://developers.tron.network/reference/eth_getlogs)
- [Tether contract source](https://github.com/tethercoin/USDT)
- [Circle contract source](https://github.com/circlefin/stablecoin-evm)
- [DefiLlama API docs](https://api-docs.defillama.com/)
