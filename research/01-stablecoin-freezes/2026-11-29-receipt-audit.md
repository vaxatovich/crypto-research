# Ethereum receipt audit — 2026-11-29

[Run 46177949241](https://github.com/vaxatovich/crypto-research/actions/runs/46177949241) failed: USDT 0/37 and USDC 0/30 verified. All reported failures occurred at receipt retrieval through PublicNode/LlamaRPC; no evidence of a decoded event mismatch. Artifact 15276840562 contains failure results. This does not validate Routescan or establish completeness.

PR #7 updated at 7cfa0553b1d4522f19e6a5eb649882aac9ce878c to test dRPC, Flashbots and 1RPC as independent receipt endpoints, preserve explicit JSON-RPC errors and retain original receipt/block checks. No successful verification claimed pending new results. Full historical collection and balance coverage remain outstanding.
