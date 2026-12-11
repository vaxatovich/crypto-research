# Disputed Ethereum USDT receipts, 2026-11-30

Source: https://github.com/vaxatovich/crypto-research/actions/runs/46367859701/artifacts/15352119454 . Inspected all 11 dRPC receipt files. Event signatures computed using legacy Keccak-256 (empty-string and Transfer known-answer checks passed), not SHA3-256. Contract 0xdac17f958d2ee523a2206206994597c13d831ec7.

| Transaction | Event | logIndex | Address | Raw amount |
|---|---|---|---|---|
| 0x76cfbaee388a001b6893338190f72f7c1c5c3b030871ef958189ec2d8e6e0f07 | AddedBlackList | 0x138 | 0xa077a605ddd0fddb85891f745a48e2bfa8634dee | not applicable |
| 0xe4d3b43414f6338abbe518ab4d26807f82af653f613713fae5ccca6433fd5a6f | AddedBlackList | 0x1bc | 0x90e16e6fbaafd644ea9020b7b49df08da90118b8 | not applicable |
| 0xfdf1bfc70456361f7f54e3b557d080fa6f7176836cec1beec750c43ce056e806 | DestroyedBlackFunds | 0x255 | 0x5313466d94678524dc877aa78056cddecf3ae53d | 0x746a528800 |
| 0x83e75691af1740e2f9ca2bf664463f7c9e0371dc4d0bf7e9b71f0ce90240f1f2 | DestroyedBlackFunds | 0x2e7 | 0x623d5a267930d1173400b9695ba5e1ad255ea17c | 0x746a528ec34 |

AddedBlackList(address) topic 0x42e160154868087d6bfdc0ca23d96a1c1cfa32f1b72ba9ba27b69b98a0d819dc; DestroyedBlackFunds(address,uint256) topic 0x61e6e66b0d6339b2980aecc6ccc0039736791f0ccde9ed512e789a7fbdd698c6. Both layouts have one topic and non-indexed data words (one and two respectively).

Five receipts contain no USDT logs (prefixes 1e966fa4, 209357c0, 19bdef5c, 27eadcaa, 6157e4f4); two contain Transfer only (c9a22760, da9e87dc). These seven are candidate false positives, not independently corroborated exclusions. Full monthly merge, verified ABI source comparison, independent provider coverage and historical balances remain outstanding. No claim of complete history or causal effect. Original and repair jobs checked: 10/20 and 7/10 successful; audit job successful. No reruns initiated.
