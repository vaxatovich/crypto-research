"""Audit exact source-linked non-EVM initial withdrawals, forwarding, return and messages.
Scope decisions are independent of transaction attribution and final USD normalization."""
import argparse,json
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,digest,dump
SCOPE=[
("107","Somesing",11580000,"https://singlovers.medium.com/official-statement-regarding-the-delisting-of-ssx-cb47dbc862b3","https://www.theblock.co/news/regulation/2024-01-28-south-koreas-crypto-karaoke-platform-hacked-for-over-11-5-million-274766","730m preexisting SSX from 18 foundation wallets, including 504m undistributed; valuation sensitive, not newly minted."),
("773","AFX Bridge",24150000,"https://www.theblock.co/news/defi/2026-07-22-arbitrum-protocol-afx-trade-exploit-409482","https://www.coindesk.com/tech/2026/07/23/arbitrum-based-afx-trade-drained-of-usd24-million-after-bridge-keys-compromised","Actual USDC bridge drain; request not equivalent to release."),
("1391","CoinDCX",15990000,"https://coindcx.com/blog/coindcx-news/on-chain-wallet-activity-update-21-oct-2026","https://bitquery.io/investigations/coindcx-hack","Operator confirms new October 2026 losses from legacy wallets; linked 2025 compromise, distinct withdrawal episode; avoid counting previously lost assets twice."),
("265","Liquid Network",320000000,"https://blog.liquid.net/liquid-network-security-incident-assessment/","https://www.reuters.com/technology/bitcoin-based-liquid-network-says-320-million-withdrawn-hack-2026-09-07/","Actual BTC reserve withdrawals; unbacked LBTC issuance and later recovery not additive."),
("809","SUPERFORTUNE AI",15180000,"https://www.halborn.com/blog/post/explained-the-superfortune-ai-hack-may-2026","https://hacked.slowmist.io/?c=BSC&page=3","Preexisting unlocked GUA redirected; mark-to-market theft estimate, not realized proceeds."),
]
W_SOURCE="https://medium.com/@wanchain_org/cardano-bnb-chain-bridge-incident-post-mortem-353e465276e7"
W_DETAIL="https://github.com/ptrdsh/cardano-incident-catalogue/blob/main/CID-202603/README.md"
L_SOURCE="https://blog.liquid.net/liquid-network-security-incident-assessment/"
NIGHT=("0691b2fecca1ac4f53cb6dfb00b7013e561d1f34403b957cbb5af1fa","4e49474854")
TREASURY="addr1xyw0kswupwx38ljnvq8pwpvae0x69krywdr7cffg3d84ydp9nvv84g58ykxqh90xx6j8ywgjst0dkt430w9lxgdmzncsw5rzpd"
RECIPIENT="addr1qysj48kpy8qra2g64scvu79n489qrv2uys5ggsrun29v5f5udqxfpr7x0pqfl6khjwv6vm0k8s3spn6h0zfrwszfqgcqeld8kj"
W_HASHES=["0a4861be5dd1cd0a5ccd7d38855ef8fe233563274c22c27adb4f5980535d2ea1","ba4edf844c8dc1289a63660a33a720d24d7dd83825222354b09aee5847132305","e4ff7b122df4bc78dc151089a581eedf7997974eaeb74df011a09a889de6f1d7","fe9e9de054459578dbfaa5507f447ea4453a7525f801b526d9ffebe6753aaf3d"]
REL="8db751a650ae2f12006b7e8c69a75e4df360e8afd6b9e05ae0b9fa6458a7b140"
FWD="85d2ca15bea33a592e73ed40c6a5da887feecf1e77f58ec7f580e00841645043"
RET="a6d697a25266ce3c78774fd1d75f896b7af522ada209b0f6228ea497bc49a46d"
MSG1="c103de95817b43f2df635ec6f35ff126ca26a7c6d20570c4b01866b2b3e69a19"
MSG2="91271efcbb5ab29abfc38ae635f0644e3ba042aad56f92d40136e1dde4742fe8"
def obs(c,row,ch,h):
 x=c.execute("SELECT o.payload FROM observation o JOIN task t ON t.id=o.task_id WHERE t.row=? AND t.chain=? AND t.hash=? AND t.stage='decode_receipt' AND o.status='verified'",(row,ch,h)).fetchone();assert x
 return json.loads(x[0])
def promote(c,row,ch,h,role,z,separate=False):
 t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",(row,ch,h)).fetchone();assert t and t["status"]=="role_unresolved"
 v=json.loads(t["payload"]);rev={**z,"row":row,"chain":ch,"hash":h,"role":role,"prior_payload":v.copy()}
 v["status"]="reviewed_separate_role" if separate else "reviewed_movement"
 v["reviewed_roles"]=sorted(set(v.get("reviewed_roles",[])+[role]))
 v.setdefault("additional_review",[]).append({k:x for k,x in rev.items() if k!="prior_payload"})
 c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(v["status"],encode(v),row,ch,h))
 c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([row,ch,h,"non_evm_role_v1"])),row,ch,h,encode(rev)))
 return rev
def totals(items):
 q=Counter()
 for x in items:
  q["ADA"]+=int(x["value"])
  for a in x["asset_list"]:q[(a["policy_id"],a["asset_name"])]+=int(a["quantity"])
 return q
def night(items,address):
 return sum(int(a["quantity"]) for x in items if x["payment_addr"]["bech32"]==address for a in x["asset_list"] if (a["policy_id"],a["asset_name"])==NIGHT)
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
 decisions=[];reviews=[];w=[]
 for row,name,amount,source,other,basis in SCOPE:
  t=c.execute("SELECT * FROM incident WHERE row=?",(row,)).fetchone();assert t and t["name"]==name
  v=json.loads(t["payload"]);assert v["annual_inclusion"]=="pending" and v["strict_review"]=="include" and v["broad_decision"]=="confirmed" and not v["same_key_rows"]
  z={"row":row,"name":name,"source":source,"corroboration":other,"source_threshold_estimate_usd":amount,"basis":basis,"decision":"include_final","scope":"identity and approximate threshold; normalized USD value open","prior_payload":v.copy()}
  v["annual_inclusion"]="include_final";c.execute("UPDATE incident SET payload=? WHERE row=?",(encode(v),row));c.execute("INSERT INTO scope_decision VALUES(?,?)",(row,encode(z)));decisions.append(z)
  hold=c.execute("SELECT payload FROM scope_hold WHERE row=?",(row,)).fetchone()
  if hold:c.execute("UPDATE scope_hold SET payload=? WHERE row=?",(encode({**json.loads(hold[0]),"resolution":"source_reviewed_threshold_inclusion","resolution_source":source}),row))
 spent=set()
 for h in W_HASHES:
  o=obs(c,"1349","cardano",h)
  r=c.execute("SELECT b.payload FROM raw_call q JOIN raw_blob b USING(sha) WHERE q.chain='cardano' AND q.method='cardano_tx_info' AND q.identity=?",(h,)).fetchone();assert r
  v=json.loads(r[0])["result"][0];assert v["tx_hash"]==h and v["inputs"]==o["inputs"] and v["outputs"]==o["outputs"]
  assert not v.get("assets_minted") and not v.get("withdrawals") and int(v["deposit"])==0 and int(v["treasury_donation"])==0 and v["collateral_output"] is None
  before,after=totals(v["inputs"]),totals(v["outputs"])
  assert before==after+Counter({"ADA":int(v["fee"])})
  assert all((x["tx_hash"],x["tx_index"]) not in spent for x in v["inputs"])
  spent.update((x["tx_hash"],x["tx_index"]) for x in v["inputs"])
  loss=night(v["inputs"],TREASURY)-night(v["outputs"],TREASURY)
  gain=night(v["outputs"],RECIPIENT)-night(v["inputs"],RECIPIENT)
  assert loss==gain and loss>0
  assert before[NIGHT]==night(v["inputs"],TREASURY)
  z={"source":W_SOURCE,"corroboration":W_DETAIL,"timestamp":o["timestamp"],"asset_policy":NIGHT[0],"asset_name_hex":NIGHT[1],"quantity_raw":str(loss),"decimals":6,"fee_lovelace":v["fee"],"receipt_refs":o["evidence_sha256"],"scope":"exact indexed UTXO treasury debit and recipient net credit; all assets reconcile, no mint; script execution not independently replayed; incident USD threshold remains disputed"}
  w.append(z);reviews.append(promote(c,"1349","cardano",h,"initial_debit",z))
 a0,b0=obs(c,"265","bitcoin",REL),obs(c,"265","bitcoin",FWD)
 assert a0["block"]==b0["block"]==965783 and len(b0["inputs"])==1
 inp=b0["inputs"][0];out=next(x for x in a0["outputs"] if x["vout"]==0)
 assert inp["txid"]==REL and inp["vout"]==0 and inp["satoshis"]==out["satoshis"]=="399601834922"
 assert b0["outputs"][0]["satoshis"]=="399599999857" and sum(int(x["satoshis"]) for x in b0["outputs"])+int(b0["fee_satoshis"])==int(inp["satoshis"])
 rr=obs(c,"265","bitcoin",RET);assert rr["block"]==965950
 assert rr["outputs"][1]["satoshis"]=="340000000000" and rr["outputs"][1]["scriptpubkey"]==a0["outputs"][3]["scriptpubkey"]
 for h,role,q in [(REL,"initial_pegout_release",out["satoshis"]),(FWD,"pegout_forwarding",b0["outputs"][0]["satoshis"]),(RET,"return","340000000000"),(MSG1,"incident_communication",None),(MSG2,"incident_communication",None)]:
  o=obs(c,"265","bitcoin",h)
  if q is None:assert any(x["scriptpubkey"].startswith("6a") and int(x["satoshis"])==0 for x in o["outputs"])
  z={"source":L_SOURCE,"source_transaction_link":"https://blockstream.info/tx/"+h,"timestamp":o["timestamp"],"block":o["block"],"amount_raw":q,"receipt_refs":o["evidence_sha256"],"scope":"source-linked purpose plus verified Bitcoin inclusion and UTXO accounting; communication may consolidate funds; release and forwarding are the same lot and must not be summed"}
  reviews.append(promote(c,"265","bitcoin",h,role,z,q is None))
 c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
 info={"new_scope":len(decisions),"roles":len(reviews),"movement_promotions":7,"separate_promotions":2,"wanchain_night_raw":str(sum(int(x["quantity_raw"]) for x in w)),"wanchain_extraction_span_seconds":max(x["timestamp"] for x in w)-min(x["timestamp"] for x in w),"liquid_release_to_forward":"same_block","liquid_return_satoshis":"340000000000","scope_remaining":145-c.execute("SELECT count(*) FROM scope_decision").fetchone()[0]}
 dump(a.out/"scope-batch8.json",decisions);dump(a.out/"non-evm-role-audit.json",reviews);dump(a.out/"non-evm-role-audit-summary.json",info);print("AUDIT8 "+encode(info));c.close()
if __name__=="__main__":main()
