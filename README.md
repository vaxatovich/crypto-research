# Crypto Research Toolkit

Reproducible on-chain research tools initiated by [Vadim Budkov (Вадим Будьков)](AUTHOR.md), a crypto, Web3 and FinTech content marketer and strategist. The first research project studies USDT and USDC freeze events and stablecoin supply. Intended for independent research and articles for Altcoinlog.

Инструменты для воспроизводимых исследований криптовалютного рынка. Первый проект посвящён динамике заморозок USDT и USDC. [Об авторе / About the author](AUTHOR.md) · [Website](https://vadimbudkov.vercel.app/) · [Telegram](https://t.me/borisaguero).

## Status

Prototype: offline decoding and checkpoint tests passed. Live RPC calls, chain coverage, ABI history, archival balances and supply schemas have **not** yet been validated. No research dataset or conclusion is claimed. The pilot uses October 2026 UTC, with end date exclusive.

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

## Crypto-hack flow tracer (experimental)

The hack-flow tracer is a separate pipeline and does not change the stablecoin
collector or its outputs. It accepts verified EVM seed transactions, stores raw
RPC responses, extracts transaction and internal-call edges, and records direct
protocol evidence from event topics. It does not infer attacker ownership from
an arbitrary recipient address.

```sh
python -m collectors.hack_flows \
  --incidents examples/hack_incidents.example.json \
  --discover-address-history \
  --out output/hack-flows
```

Optional `EVM_<chain-id>_RPC_URLS` variables override the read-only public RPC
defaults. Address labels are accepted through `--labels`; every label must carry
an explicit category, service and confidence. Current status: transaction-level
MVP with optional Blockscout address-history expansion. Cross-chain continuation
is the next gate before research-wide annual shares are recalculated.
Slow internal call trees are opt-in through `--debug-traces`; receipt logs remain
the default batch mode because public RPC trace support is inconsistent.

[Hack-flow methodology](research/02-hack-flows/methodology.md)

## Source documentation

- [Ethereum JSON-RPC](https://ethereum.org/developers/docs/apis/json-rpc/)
- [TRON eth_getLogs](https://developers.tron.network/reference/eth_getlogs)
- [Tether contract source](https://github.com/tethercoin/USDT)
- [Circle contract source](https://github.com/circlefin/stablecoin-evm)
- [DefiLlama API docs](https://api-docs.defillama.com/)
