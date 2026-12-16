"""Recover previously verified historical identifiers without re-fetching routes.

The source-linked archive tier verifies the identifier, not a new canonical
receipt, economic role, or 72h metric. Never promote these records to tx.
"""
import argparse,json,re
from pathlib import Path
from datetime import datetime
from collectors.hack_engine import connect,encode,digest,dump
from collectors.hack_seed_inventory import R

BSC="synthesis-dec07/large-hacks-2021-evidence-bsc.json"
SUI="synthesis-dec07/2024-2025-case-receipts.json"
CASES=[
 ("86","uranium","0x5a504fe72ef7fc76dfeb4d979e533af4e23fe37e90b5516186d5787893c37991","2021-04-28","https://slowmist.medium.com/slowmist-analysis-of-uranium-finances-hacked-event-9c9d11af7b2b"),
 ("730","spartan","0xb64ae25b0d836c25d115a9368319902c972a0215bd108ae17b1b9617dfb93af8","2021-05-01","https://itokenly.com/hacks/spartan-protocol")]
CETUS="DVMG3B2kocLEnVMDuQzTYRgjwuuFSfciawPvXXheB3x"
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=connect(a.db)
    old=[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    bsc=json.loads((R/BSC).read_text());assert bsc["chain_id"]==56
    results=[]
    for row,label,h,day,source in CASES:
        xs=[x for x in bsc["transactions"] if x["label"]==label and x["tx"].lower()==h];assert len(xs)==1
        x=xs[0];assert x["status"]==1 and x["block"]>0 and re.fullmatch("0x[0-9a-fA-F]{64}",x["block_hash"])
        assert datetime.fromisoformat(x["timestamp"]).date().isoformat()==day and len(x["transfers"])>0
        results.append({"row":row,"chain":"bsc","hash":h,"status":"archive_identifier_verified","archive":BSC,"archive_sha256":digest((R/BSC).read_bytes()),"external_source":source,"source_match":"exact transaction hash in independently published incident report","timestamp":x["timestamp"],"block":x["block"],"qualification":"Prior successful receipt summary agrees with exact incident-linked identifier. Not a fresh canonical receipt check; no new movement classification."})
    f=json.loads((R/SUI).read_text());i=f["sui_graphql_index"];assert i["source"]=="https://graphql.mainnet.sui.io/graphql"
    nodes=[n for n in i["result"]["data"]["transactions"]["nodes"] if n["digest"]==CETUS];assert len(nodes)==1
    n=nodes[0];e=n["effects"];assert e["status"]=="SUCCESS" and e["timestamp"].startswith("2025-05-22") and e["checkpoint"]["sequenceNumber"]>0
    ds=[d["data"]["transaction"] for d in f["sui_first_transaction_details"] if d["data"]["transaction"]["digest"]==CETUS];assert len(ds)==1
    assert ds[0]["effects"]["balanceChanges"]["nodes"]
    results.append({"row":"1382","chain":"sui","hash":CETUS,"status":"archive_identifier_verified","archive":SUI,"archive_sha256":digest((R/SUI).read_bytes()),"external_source":"https://slowmist.medium.com/slowmist-analysis-of-the-230-million-cetus-hack-ee569af040f2","source_match":"exact transaction digest in independent published incident report","timestamp":e["timestamp"],"checkpoint":e["checkpoint"]["sequenceNumber"],"qualification":"Prior Sui GraphQL success and checkpoint with matching digest and archived balance changes. Not a new canonical receipt or movement classification."})
    c.execute("CREATE TABLE IF NOT EXISTS archived_identifier_evidence(row TEXT NOT NULL REFERENCES incident(row),chain TEXT NOT NULL,hash TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(row,chain,hash))")
    for z in results:
        row=z["row"];assert c.execute("SELECT 1 FROM incident WHERE row=?",(row,)).fetchone()
        assert not c.execute("SELECT 1 FROM tx WHERE chain=? AND hash=? AND row!=?",(z["chain"],z["hash"],row)).fetchone()
        assert not c.execute("SELECT 1 FROM archived_identifier_evidence WHERE chain=? AND hash=? AND row!=?",(z["chain"],z["hash"],row)).fetchone()
        c.execute("INSERT OR IGNORE INTO archived_identifier_evidence VALUES(?,?,?,?,?)",(row,z["chain"],z["hash"],z["status"],encode(z)))
    assert old==[tuple(r) for r in c.execute("SELECT * FROM tx ORDER BY row,chain,hash")]
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert not list(c.execute("PRAGMA foreign_key_check"))
    dump(a.out/"archived-identifier-evidence.json",results);print("ARCHIVE_RECOVERY "+encode({"recovered":len(results),"rows":[z["row"] for z in results],"new_ledger_transactions":0,"economic_promotions":0,"rpc_requests":0}));c.close()
if __name__=="__main__":main()
