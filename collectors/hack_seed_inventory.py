"""Normalize existing research evidence, without querying live APIs.

Run: python -m collectors.hack_seed_inventory
Output is per cohort row; every hash is keyed by chain and source.
An observed transaction is not necessarily the first theft transaction.
"""
import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "research/02-hack-flows"
COHORT = R / "final-audit/crypto-hacks-strict-subset.csv"
OUTPUT = R / "batch-input/seed-inventory.json"
PILOT_ROWS = {"H-137":"533","H-149":"1122","H-154":"248","H-144":"7","H-143":"623","H-145":"278","H-153":"1360","H-159":"590"}
ANCHORS = {"1018","1066","306","962","540","1204"}
CHAINS = {"ethereum":1,"ether":1,"bsc":56,"polygon":137,"arbitrum":42161,"optimism":10,"base":8453,"avalanche":43114,"mantle":5000}
SUPPORTED = {1,56,137,42161,10,8453}
RANK = {"catalog_candidate":0,"rpc_matched_candidate":1,"saved_observation":2,"saved_receipt":3,"pilot_seed":3,"registry_anchor":4}
PREFIX = {"lendf":"269","eminence":"736","pickle":"1226","harvest":"319","kucoin":"799","furucombo":"188","xtoken":"866","popsicle":"1256","bitmart":"1224","ascendex":"1384","monox":"94","uranium":"86","spartan":"730","wintermute":"902","ftx":"1170","beanstalk":"306","stake":"100","poloniex":"276","lifi":"590","balancer":"337","rari":"373","kelp":"1204","truebit":"693","chainflip":"416"}
LABELED = [
"large-hacks-2020-receipts.json","large-hacks-2020-kucoin.json",
"large-hacks-2021-initial-receipts.json","large-hacks-2021-additional-receipts.json",
"large-hacks-2021-evidence-bsc.json","large-hacks-2021-evidence-eth.json","large-hacks-2021-evidence-polygon.json",
"large-hacks-2022-wintermute-ftx-beanstalk.json","large-hacks-2023-stake-poloniex.json",
"large-hacks-2024-lifi-receipts.json","large-hacks-2025-balancer-receipt.json","large-hacks-recheck-2026-receipts.json"]
def read_csv(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))
def hash_ok(h):
    return isinstance(h,str) and re.fullmatch(r"0x[0-9a-fA-F]{64}",h) is not None
def address_ok(h):
    return isinstance(h,str) and re.fullmatch(r"0x[0-9a-fA-F]{40}",h) is not None
def iso(x):
    return datetime.fromtimestamp(x,timezone.utc).isoformat() if isinstance(x,int) else x if isinstance(x,str) and x else None
def success(x):
    return x in (1,"0x1","ok","1")
def build():
    rows=read_csv(COHORT)
    items={r["snapshot_row"]:{"row":r["snapshot_row"],"year":int(r["year"]),"name":r["name"],"catalog_date":r["date_utc"],"catalog_chains":r["chains"],"transactions":{},"explicit_seed_addresses":[],"non_evm":[],"unresolved_leads":[]} for r in rows}
    if len(items)!=len(rows): raise ValueError("duplicate cohort keys")
    skipped=[]; sources=[]
    def load(p):
        sources.append(p)
        return json.loads((R/p).read_text())
    def tab(p):
        sources.append(p)
        return read_csv(R/p)
    def add(row,chain,h,role,grade,source,meta=None):
        if str(row) not in items: return
        if not hash_ok(h) or not isinstance(chain,int):
            skipped.append({"row":str(row),"source":source,"role":role,"reason":"invalid_hash_or_chain"});return
        meta=meta or {}; h=h.lower(); key=f"{chain}:{h}"
        tx=items[str(row)]["transactions"].setdefault(key,{"chain_id":chain,"hash":h,"grade":grade,"observations":[]})
        if RANK[grade]>RANK[tx["grade"]]: tx["grade"]=grade
        sender=meta.get("sender") or meta.get("from")
        receiver=meta.get("recipient") or meta.get("to") or meta.get("destination") or meta.get("receiver")
        obs={"role":role,"grade":grade,"source":source,"timestamp_utc":iso(meta.get("timestamp") or meta.get("time") or meta.get("utc")),"sender":sender.lower() if address_ok(sender) else None,"recipient":receiver.lower() if address_ok(receiver) else None}
        if obs not in tx["observations"]: tx["observations"].append(obs)
    for r in rows:
        k=r["snapshot_row"]
        if k in ANCHORS and r.get("verified_withdrawal_anchor"):
            add(k,1,r["verified_withdrawal_anchor"],"registry_anchor","registry_anchor",str(COHORT.relative_to(R)))
            for h in r.get("related_rpc_seeds","").split("|"):
                if h: add(k,1,h,"registry_related_transaction","saved_observation",str(COHORT.relative_to(R)))
    p="examples/2024-ethereum-pilot.json"; sources.append(p)
    for x in json.loads((ROOT/p).read_text()):
        k=PILOT_ROWS.get(x["incident_id"])
        if k not in items: continue
        for h in x["seed_transactions"]: add(k,x["chain_id"],h,"prior_pilot_seed","pilot_seed",p)
        for a in x.get("seed_addresses",[]):
            if address_ok(a): items[k]["explicit_seed_addresses"].append({"chain_id":x["chain_id"],"address":a.lower(),"source":p,"status":"prior_pilot_attribution_requires_revalidation"})
    for name in LABELED+["../final-audit/final-evidence/final-chainflip-receipt.json"]:
        p="synthesis-dec07/"+name if not name.startswith("../") else name[3:]
        d=load(p)
        for x in d.get("transactions",[]):
            k=PREFIX.get(x.get("label","").split("_")[0])
            if k and success(x.get("status")): add(k,d["chain_id"],x.get("tx"),x["label"],"saved_receipt",p,x)
    p="synthesis-dec07/large-hacks-2022-bridge-receipts.json"
    for x in load(p):
        k="580" if x["label"].startswith("wormhole") else "516" if x["label"].startswith("horizon") else None
        for v in x.get("receipts",[x.get("receipt")]):
            if v and success(v.get("status")): add(k,1,v.get("transactionHash") or x.get("tx"),x["label"],"saved_receipt",p,{**v,"timestamp":x.get("timestamp")})
    p="synthesis-dec07/heco-htx-2023-withdrawals.json"
    for x in load(p)["receipts"]:
        k={"heco":"414","htx":"509"}.get(x["kind"])
        if k and success(x.get("status")): add(k,1,x["hash"],x["kind"]+"_withdrawal_evidence","saved_receipt",p,x)
    p="synthesis-dec07/curve-alchemix-2023-evidence.json"
    for x in load(p)["transactions"]:
        if success(x.get("status")): add("1201",1,x["hash"],"curve_alchemix_record_"+x["label"],"saved_receipt",p,x)
    p="synthesis-dec07/penpie-2024-evidence.json"
    for x in load(p):
        if success(x.get("status")): add("278",CHAINS.get(x["chain"]),x["hash"],"penpie_receipt","saved_receipt",p,x)
    p="synthesis-dec07/ronin-2022-72h.json"; d=load(p)
    for key in ("source_receipts","swap_receipts"):
        for x in d[key]:
            if success(x.get("status")): add("1059",1,x["transactionHash"],key,"saved_receipt",p,x)
    p="synthesis-dec07/nomad-2022-first-block.json"; d=load(p)
    for x in d["receipts"]:
        if success(x.get("status")): add("1274",1,x["transactionHash"],"first_verified_block_receipt","saved_receipt",p,{**x,"time":d["timestamp"]})
    p="synthesis-dec07/indexed-2021-72h.json"; d=load(p)
    for h in d["pool_transfers"]: add("588",1,h,"pool_transfer_evidence","saved_observation",p)
    for x in d["post_outflow_transactions"]:
        if success(x.get("status")): add("588",1,x["hash"],"post_outflow_observation","saved_observation",p,x)
    p="synthesis-dec07/badger-2021-btc-branch.json"; d=load(p)
    for key in ("receipts","withdrawal_receipts"):
        for h,x in d[key].items():
            if isinstance(x,dict) and success(x.get("status")): add("370",1,h,key,"saved_receipt",p,x)
    p="final-audit/verified-token-branches.csv"
    for x in tab(p):
        add(x["row"],1,x["receipt_tx"],"verified_branch_receipt","saved_observation",p,{"timestamp":x["receipt_utc"],"recipient":x["receiver"]})
        if x["first_out_tx"]: add(x["row"],1,x["first_out_tx"],"verified_branch_first_out","saved_observation",p,{"timestamp":x["first_out_utc"],"sender":x["receiver"]})
    p="final-audit/final-evidence/garden-ethereum-branches.json"
    for x in load(p)["mayan_credits"]: add("343",1,x["hash"],"documented_branch_credit","saved_observation",p,x)
    p="final-audit/final-evidence/infini-native-transfers.json"
    for x in load(p): add("1365",1,x["tx"],"native_transfer_observation","saved_observation",p,x)
    p="final-audit/final-evidence/infini-withdrawal-events.json"
    for x in load(p): add("1365",1,x["tx"],"withdrawal_event_observation","saved_observation",p)
    p="route-audit-dec07/dmm-72h.json"; d=load(p)
    if "381" in items: items["381"]["non_evm"].append({"chain":"bitcoin","role":"existing_72h_evidence","anchor":d["anchor"],"source":p})
    p="synthesis-dec07/2024-2025-case-receipts.json"; d=load(p)
    for x in d["sui_first_transaction_details"]:
        t=x.get("data",{}).get("transaction",{})
        if t.get("digest") and "1382" in items: items["1382"]["non_evm"].append({"chain":"sui","transaction_id":t["digest"],"role":"existing_transaction_details","source":p})
    p="route-audit-dec07/ethereum-incident-joins.csv"
    for x in tab(p):
        if x["rpc_status"]=="matched" and x["same_date"].lower()=="true": add(x["catalog_row"],1,x["hash"],"catalog_rpc_matched_economic_role_open","rpc_matched_candidate",p,{"timestamp":x["timestamp_utc"]})
    p="catalog-crosscheck/matches.csv"
    for x in tab(p):
        k=x["catalog_row"]
        if k not in items or x["match"]!="unique_metadata_candidate": continue
        ch=x["shared_chains"].split("|")
        for h in x["external_hashes"].split("|"):
            if not hash_ok(h): continue
            if len(ch)==1 and ch[0] in CHAINS: add(k,CHAINS[ch[0]],h,"external_catalog_only","catalog_candidate",p)
            else: items[k]["unresolved_leads"].append({"hash":h,"possible_chains":ch,"source":p,"reason":"network_not_uniquely_established"})
    summary=Counter(); by_year={}
    for r in items.values():
        r["transactions"]=sorted(r["transactions"].values(),key=lambda x:(x["chain_id"],x["hash"]))
        run=any(x["chain_id"] in SUPPORTED and RANK[x["grade"]]>=1 for x in r["transactions"])
        saved=any(RANK[x["grade"]]>=2 for x in r["transactions"]) or bool(r["non_evm"])
        any_evidence=bool(r["transactions"] or r["non_evm"] or r["unresolved_leads"])
        y=by_year.setdefault(r["year"],Counter())
        for c in (summary,y):
            c["cohort_rows"]+=1;c["rows_with_any_evidence"]+=int(any_evidence);c["rows_with_evm_runnable"]+=int(run);c["rows_with_saved_or_pilot_evidence"]+=int(saved);c["rows_only_candidate"]+=int(any_evidence and not saved);c["rows_with_non_evm"]+=int(bool(r["non_evm"]));c["missing_all"]+=int(not any_evidence);c["unique_case_chain_hashes"]+=len(r["transactions"])
        r["status"]="evm_inputs_available" if run else "saved_evidence_adapter_needed" if saved else "candidate_only" if any_evidence else "missing"
    return {"schema_version":1,"source_files":sorted(set(sources+[str(COHORT.relative_to(R))])),"summary":dict(summary),"by_year":by_year,"incidents":sorted(items.values(),key=lambda r:(r["year"],int(r["row"]))),"skipped":skipped}
def main():
    result=build();OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"summary":result["summary"],"by_year":result["by_year"],"skipped":len(result["skipped"])},indent=2))
if __name__=="__main__": main()
