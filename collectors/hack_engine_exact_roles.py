"""Source-linked adjudication of previously unresolved economic roles.
Exact evidence checks; no economic promotion from address overlap alone."""
import argparse,json
from collections import Counter
from pathlib import Path
from collectors.hack_engine import connect,encode,digest,dump,evm_receipt,decode_evm,cached

CASHIO="https://www.certik.com/blog/cashio-app-incident-analysis"
CASHIO_ACTOR="6D7fgzpPZXtDB6Zqg3xRwfbohzerbytB2U5pFchnVuzw"
CASH="CASHVDm2wsJXfhj6VWxb7GiMdoLc17Du7paH4bNr5woT"
LP="GoSK6XvdKquQwVYokYz8sKhFgkJAYwjq4i8ttjeukBmp"
ARROW="GCnK63zpqfGwpmikGBWRSMJLGLW8dsW97N4VAXKaUSSC"
USDC_SOL="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
UST_SOL="9vMJfxuKxXBoEa7rM12mYLMwTacLMLDJqHozw96WQL8i"
POLY="https://www.merklescience.com/blog/hack-track-an-analysis-of-poly-network-hack-and-latest-related-events"
POLY_ACTOR="0xc8a65fadf0e0ddaf421f28feab69bf6e2e589963"
POOL="0xbebc44782c7db0a1a60cb6fe97d0b483032ff1c7"
POLY_LOCK="0x250e76987d838a75310c34bf422ea9f1ac4cc906"
USDC="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
DAI="0x6b175474e89094c44da98b954eedeac495271d0f"
APPROVAL="0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"
CASHIO_CASES=[
("2X1TKidhbocN5HRLVWRUk8W1YSQH9b6VH7biAm1ad5jwTZNrPSxajz2cyorrvqtUbWUAmCb52Yqk8VxYF2P6H5tP","preparation_fake_pool","reviewed_separate_role",{LP:2000000000000000}),
("9Qw5uU4dq5Gn9RnnjbFtyeK4EZ5DAQsKNxq88sSRhTN96YmVrARuNTV7gAG2FWxqyY5AWY7yzNTmk2viJG6AAkq","preparation_account_initialization","reviewed_separate_role",{}),
("fad83BqAwEXGGyqY6FEGdgptUXt6YVowa6vmaCbfP9NEY7dRoBUAJ6TDsj1L5mK8rXKJ3LPZPPnQqGMuPVYxDNN","preparation_fake_collateral","reviewed_separate_role",{LP:-2000000000000000,ARROW:2000000000000000}),
("4fgL8D6QXKH1q3Gt9GPzeRDpTgq4cE5hxf1hNDUWrJVUe4qDJ1xmUZE7KJWDANT99jD8UvwNeBb1imvujz3Pz2K5","unauthorized_issuance","reviewed_separate_role",{ARROW:-2000000000000000,CASH:2000000000000000}),
("3qeUYN3sjxxhZFTEGoDYEe4YNwqqQH8tpaa4UGdAqfVNWautK9fQ5JRoo4W1YKZ6ouVkk3sC51WQiwmxbpuinXm3","initial_extraction_swap","reviewed_movement",{CASH:-1972506869919436,USDC_SOL:17041006502517,UST_SOL:8646022048146})]
def obs(c,row,ch,h):
 r=c.execute("SELECT o.payload FROM observation o JOIN task t ON t.id=o.task_id WHERE t.row=? AND t.chain=? AND t.hash=? AND t.stage='decode_receipt' AND o.status='verified'",(row,ch,h)).fetchone()
 assert r,(row,h);return json.loads(r[0])
def promote(c,row,ch,h,role,status,source,evidence,qualification):
 t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",(row,ch,h)).fetchone()
 assert t and t["status"] in ("role_unresolved","source_role_only"),(row,h)
 v=json.loads(t["payload"]);z={"row":row,"chain":ch,"hash":h,"role":role,"status":status,"source":source,"evidence":evidence,"qualification":qualification,"prior_payload":v.copy()}
 v["status"]=status;v["reviewed_roles"]=sorted(set((v.get("reviewed_roles") or [])+[role]))
 v["additional_review"]=(v.get("additional_review") or [])+[{k:x for k,x in z.items() if k!="prior_payload"}]
 c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(status,encode(v),row,ch,h))
 c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([row,ch,h,"batch_exact_v1"])),row,ch,h,encode(z)))
 return z
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 reviews=[]
 for h,role,st,expected in CASHIO_CASES:
  o=obs(c,"857","solana",h);assert o["execution_success"]
  actor=Counter();all_delta=Counter()
  for e in o["token_deltas"]:
   q=int(e["delta_raw"]);all_delta[e["mint"]]+=q
   if q>0 and e["owner_after"]==CASHIO_ACTOR or q<0 and e["owner_before"]==CASHIO_ACTOR:actor[e["mint"]]+=q
  assert {k:v for k,v in actor.items() if v}==expected,(h,actor)
  if role=="initial_extraction_swap":
   assert all_delta[USDC_SOL]==all_delta[UST_SOL]==all_delta[CASH]==0
  reviews.append(promote(c,"857","solana",h,role,st,CASHIO,{"verified_observation":o,"actor_net_raw":{k:str(v) for k,v in expected.items()}},"Exact transaction linked by CertiK; account-owner deltas agree. Fake collateral and nominal CASH issuance are not additional stolen value. Native fees/account rent are not modeled as proceeds. Extraction is selected swap only."))
 h="0x5a8b2152ec7d5538030b53347ac82e263c58fe7455695543055a2356f3ad4998"
 data,st,refs=evm_receipt(c,"ethereum",h);assert st=="verified";r,ts=data;assert int(r["status"],16)==1
 d=decode_evm("ethereum",r);assert d["transfers"]==[{"asset":USDC,"from":POLY_LOCK,"to":POLY_ACTOR,"raw":"96389444229984","index":474}]
 reviews.append(promote(c,"1018","ethereum",h,"initial_debit","reviewed_movement",POLY,{"transfer":d["transfers"][0],"receipt_refs":refs,"timestamp":ts},"Exact source table hash, lock contract, recipient, token and amount; no inferred ownership beyond published attribution."))
 for h,asset in [("0x6c0b80ddb2d706a1e4bfcdb1815e6d5999443f863a7e96b37460bde75b99683d",DAI),("0xa51979f54f6c9a2883712f5e694d9c23cf11394982cce4119b70c254624b52ea",USDC)]:
  data,st,refs=evm_receipt(c,"ethereum",h);assert st=="verified";r,ts=data;assert int(r["status"],16)==1 and len(r["logs"])==1
  txs=cached(c,"ethereum","eth_getTransactionByHash",h);assert txs
  txrefs=[]
  for sha,t in txs:
   assert t["hash"].lower()==h and t["blockHash"].lower()==r["blockHash"].lower() and t["from"].lower()==POLY_ACTOR and t["to"].lower()==asset and int(t["value"],16)==0
   assert t["input"].lower()=="0x095ea7b3"+POOL[2:].rjust(64,"0")+"f"*64
   txrefs.append(sha)
  l=r["logs"][0];assert l["address"].lower()==asset and l["topics"]==[APPROVAL,"0x"+POLY_ACTOR[2:].rjust(64,"0"),"0x"+POOL[2:].rjust(64,"0")] and l["data"]=="0x"+"f"*64
  reviews.append(promote(c,"1018","ethereum",h,"approval_only","reviewed_nonmovement",POLY,{"approval_event":l,"receipt_refs":refs,"tx_refs":txrefs,"timestamp":ts},"Zero native value, exact ERC20 approve calldata and matching sole Approval event for documented Curve pool; no ERC20 transfer or proceeds movement in this call."))
 h="0xf0ba46c8a20e1e75ad382e42c509bf71393e1b3b90326165c747a5d3cc5d967c"
 data,st,refs=evm_receipt(c,"bsc",h);assert st=="verified";r,ts=data;assert int(r["status"],16)==1
 d=decode_evm("bsc",r);es=d["transfers"]
 assert [(e["index"],e["raw"]) for e in es]==[(212,"8056507109393378705335851"),(213,"7230261657857865128342654"),(214,"7028946529054985512114762")]
 assert all(e["from"]=="0xb89e9365cb5bacfcf4a4b0386dfad45c3b4d3258" and e["to"]=="0x8bea99d414c9c50beb456c3c971e8936b151cb39" for e in es)
 assert {e["asset"] for e in es}=={"0x55d398326f99059ff775485246999027b3197955","0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d","0xe9e7cea3dedca5984780bafc599bd69add087d56"}
 reviews.append(promote(c,"1289","bsc",h,"initial_debit","reviewed_movement","https://rekt.news/stablemagnet-rekt",{"transfers":es,"receipt_refs":refs,"timestamp":ts,"corroboration":"https://www.halborn.com/blog/post/explained-the-stablemagnet-rugpull-june-2021"},"Exact linked initial pool drain; separate scope sensitivity for insider technical theft, not full incident amount."))
 h="5tPU1srcRcnmibB7KJi2WQ7cK4zuq5iKTMrSCLjq7hvGjuK4KUTmaHfwicixkJa5jZJmp3y98T7r2qecKV5mWw8P"
 o=obs(c,"413","solana",h);assert o["execution_success"] and len(o["token_deltas"])==2
 es=o["token_deltas"];q=442610445030596600
 assert {(e["account"],int(e["delta_raw"])) for e in es}=={("28AymsqjJ6p312raqaNUNn8DADT4kyRAwT2nJ87scmPy",q),("F8FqZuUKfoy58aHLW6bfeEhfW9sTtJyqFTqnxVmGZ6dU",-q)}
 assert all(e["mint"]=="DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263" and e["decimals"]==5 for e in es)
 reviews.append(promote(c,"413","solana",h,"initial_debit","reviewed_movement","https://www.quillaudits.com/blog/hack-analysis/bonk-dao-governance-takeover-exploit",{"verified_observation":o,"corroboration":"https://www.coindesk.com/markets/2026/07/07/bonk-faces-usd20-million-treasury-drain-after-attacker-spends-usd4-million-to-pass-malicious-proposal"},"Source identifies exact governance treasury transfer and source token account; verified deltas conserve 442610445030596600 raw BONK. Governance classification distinct from contract vulnerability."))
 assert len(reviews)==10
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"reviewed":len(reviews),"status_counts":dict(Counter(z["status"] for z in reviews)),"remaining":c.execute("SELECT count(*) FROM tx WHERE status IN ('role_unresolved','source_role_only')").fetchone()[0]}
 dump(a.out/"batch-exact-role-reviews.json",reviews);print("BATCH_EXACT "+encode(info));c.close()
if __name__=="__main__":main()
