-- October 2026 pilot; UTC. DuneSQL. Prepared, NOT executed in this session.
-- Extend date range to contract deployment before reconstructing address state.
-- https://docs.dune.com/data-catalog/evm/ethereum/raw/logs
-- https://docs.dune.com/data-catalog/tron/raw/logs
WITH signatures(event_name, token, topic_hash) AS (
 VALUES
 ('AddedBlackList','USDT',keccak(to_utf8('AddedBlackList(address)'))),
 ('RemovedBlackList','USDT',keccak(to_utf8('RemovedBlackList(address)'))),
 ('DestroyedBlackFunds','USDT',keccak(to_utf8('DestroyedBlackFunds(address,uint256)'))),
 ('Blacklisted','USDC',keccak(to_utf8('Blacklisted(address)'))),
 ('UnBlacklisted','USDC',keccak(to_utf8('UnBlacklisted(address)')))
), eth AS (
 SELECT 'ethereum' AS chain, s.token, s.event_name,
 l.block_time,l.block_number,l.block_hash,l.tx_hash,l.tx_index,l."index" AS log_index,
 l.contract_address,l.topic0,l.topic1,l.topic2,l.topic3,l.data
 FROM ethereum.logs l JOIN signatures s ON l.topic0=s.topic_hash
 WHERE l.block_date >= DATE '2026-10-01' AND l.block_date < DATE '2026-11-01'
 AND ((l.contract_address=0xdac17f958d2ee523a2206206994597c13d831ec7 AND s.token='USDT')
 OR (l.contract_address=0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48 AND s.token='USDC'))
), trn AS (
 SELECT 'tron' AS chain, s.token,s.event_name,
 l.block_time,l.block_number,l.block_hash,l.tx_hash,l.tx_index,l."index" AS log_index,
 l.contract_address,l.topic0,l.topic1,l.topic2,l.topic3,l.data
 FROM tron.logs l JOIN signatures s ON l.topic0=s.topic_hash AND s.token='USDT'
 WHERE l.block_date >= DATE '2026-10-01' AND l.block_date < DATE '2026-11-01'
 AND l.contract_address=0xa614f803b6fd780986a42c78ec9c7f77e6ded13c
), raw AS (SELECT * FROM eth UNION ALL SELECT * FROM trn)
SELECT * FROM raw ORDER BY chain,block_number,tx_index,log_index;
-- Retains raw topics/data. Decode after checking ABI at historical block.
-- Freeze/unfreeze logs do not encode the historical balance.
