"""Reconcile explicitly reviewed historical transaction roles to consolidated ledger.

Never infer economic purpose from address ownership, protocol signatures, or date.
Saved source observations are reported separately from ledger-confirmed roles.
No reconstruction of additional downstream routes or incident-level timing.
"""
import csv,json,re
from collections import Counter,defaultdict
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collectors.hack_seed_inventory import R,COHORT,read_csv
from collectors.hack_incremental_qc import retry

OUT=Path("output/role-review")
BASE=R/"synthesis-dec07"
GOOD={"confirmed_successful_receipt","confirmed_transaction"}
MOV={"initial_debit","return","post_event_transfer","post_theft_bridge"}
def read(p):return json.loads(Path(p).read_text())
def exact(x):return int(x,16) if isinstance(x,str) and x.startswith("0x") else int(x)
def main():
    d=read("input/prior/result.json")
    cohort={r["snapshot_row"]:r for r in read_csv(COHORT)}
    rows={(str(t["row"]),t["chain"],t["transaction_id"].lower() if t["transaction_id"].startswith("0x") else t["transaction_id"]):t for t in d["transactions"]}
    assert len(rows)==430
    candidates={}
    def add(row,chain,h,role,src,report,block=None,grade="saved_reviewed_economic_component"):
        if not isinstance(h,str) or not h:return
        assert row in cohort,row
        k=(row,chain,h.lower() if h.startswith("0x") else h)
        item={"role":role,"source":src,"review":report,"block":exact(block) if block is not None else None,"grade":grade}
        if k in candidates:assert candidates[k]["role"]==role,k
        candidates[k]=item
    f="indexed-2021-asset-balances.csv"
    for x in read_csv(BASE/f):
        if int(x["to_incident_recipient_raw"])>0 and int(x["pool_net_out_raw"])>0:
            add("588","ethereum",x["withdrawal_hash"],"initial_debit",f,"2021-onchain-reconciliation.md")
    f="badger-2021-btc-branch.json";z=read(BASE/f)
    for h,t in z["withdrawal_receipts"].items():
        if isinstance(t,dict) and t.get("status")=="0x1":
            add("370","ethereum",h,"initial_debit",f,"2021-onchain-reconciliation.md",t["block"])
    for h,t in z["receipts"].items():
        if t.get("status")=="0x1":
            add("370","ethereum",h,"post_theft_bridge",f,"2021-onchain-reconciliation.md",t["block"])
    f="large-hacks-2022-bridge-receipts.json"
    for x in read(BASE/f):
        if x["label"].startswith("wormhole"):
            for t in x["receipts"]:
                if t.get("status")=="0x1":
                    add("580","ethereum",t["transactionHash"],"initial_debit",f,"large-hacks-2022-start.md",t["blockNumber"])
        elif x["label"]=="horizon_erc20":
            t=x["receipt"]
            if t.get("status")=="0x1":
                add("516","ethereum",t["transactionHash"],"initial_debit",f,"large-hacks-2022-start.md",t["blockNumber"])
    f="heco-htx-2023-withdrawals.json";htx="0xd773f61db2bd693d15b09e790a7c257b48ec926865be68a5f88f451242edbeda"
    for t in read(BASE/f)["receipts"]:
        if t.get("status")!="0x1":continue
        # Explicit case report identifies the HTX receipt as separate from HECO,
        # overriding the incorrectly copied 'kind' field in the raw saved record.
        row="509" if t["hash"].lower()==htx else "414"
        add(row,"ethereum",t["hash"],"initial_debit",f,"2023-onchain-closeout.md",t["block"],"saved_review_plus_explorer_native" if t["hash"].lower() in (htx,"0xbb6fe88427c2f3bc179075109d47a805dcfedab0e475eaca0d979311873e131b") else "saved_reviewed_economic_component")
    f="curve-alchemix-2023-evidence.json"
    for t in read(BASE/f)["transactions"]:
        if t["status"]!="0x1":continue
        roles={"17":"protective_withdrawal","18":"initial_debit","19":"arbitrage_recipient_separate"}
        if t["label"] in roles:
            add("1201","ethereum",t["hash"],roles[t["label"]],f,"2023-onchain-closeout.md",t["block"])
        elif t["label"] in {str(n) for n in range(35,43)}:
            add("1201","ethereum",t["hash"],"return_outside_72h",f,"2023-onchain-closeout.md",t["block"])
    f="2023-2025-onchain-gaps.json"
    allowed={
        ("orbit","USDT withdrawal"):("430","initial_debit"),
        ("orbit","DAI withdrawal"):("430","initial_debit"),
        ("orbit","USDC withdrawal"):("430","initial_debit"),
        ("orbit","WBTC withdrawal"):("430","initial_debit"),
        ("orbit","ETH withdrawal"):("430","initial_debit"),
        ("prisma","pre-incident funding"):("1122","preparation"),
        ("prisma","pre-incident deployment"):("1122","preparation"),
        ("prisma","copycat withdrawal 2"):("1122","copycat_withdrawal"),
        ("prisma","copycat withdrawal 3"):("1122","copycat_withdrawal"),
        ("kyber","Ethereum pool withdrawal"):("992","initial_debit"),
        ("kyber","recovery of locked assets"):("992","recovery_outside_72h"),
        ("lifi","first detected withdrawal"):("590","initial_debit"),
        ("bybit","token withdrawal"):("540","initial_debit"),
    }
    chains={"eth":"ethereum","arb":"arbitrum","opt":"optimism"}
    for t in read(BASE/f)["transactions"]:
        key=(t["case"],t["source_role"])
        if t["status"]!="ok" or key not in allowed:continue
        row,role=allowed[key]
        add(row,chains[t["chain"]],t["hash"],role,f,"2023-2025-onchain-followup.md",t["block_number"])
    # Exact labels from the case report; not every transaction in the wallet.
    f="large-hacks-2020-kucoin.json"
    for t in read(BASE/f)["transactions"]:
        if t["label"] in ("kucoin_1","kucoin_2","kucoin_3") and t["status"]==1:
            # Direction observed, but the incident origin of the entire amount
            # is not fully reconstructed. Do not infer a theft debit.
            add("799","ethereum",t["tx"],"source_linked_transfer_provenance_open",f,"large-hacks-2020-routes.md",t["block"])
    # Recheck receipt and saved block; don't elevate candidate-only records.
    def check(item):
        k,e=item;row,chain,h=k
        try:
            v=retry({"chain":chain,"transaction_id":h,"source":e["source"]},cohort[row]["date_utc"])
            if v["verification"] in GOOD and e["block"] is not None:
                actual=v.get("block",v.get("block_number"))
                if actual is None or exact(actual)!=e["block"]:
                    v["verification"]="saved_block_mismatch"
        except Exception as exc:v={"verification":"rpc_error","error":str(exc)[:250]}
        return k,e,v
    with ThreadPoolExecutor(max_workers=6) as pool:checks=list(pool.map(check,candidates.items()))
    prior_movement={k[0] for k,t in rows.items() if t["status"] in ("reviewed_movement","branch_movement_bound_verified")}
    changes=Counter();collisions=[];results=[]
    for k,e,v in checks:
        row,chain,h=k
        results.append({"row":row,"chain":chain,"transaction_id":h,"evidence":e,"check":v})
        if v["verification"] not in GOOD:continue
        other=[x for x in rows if x[1:]==k[1:] and x[0]!=row]
        if other:
            # One reviewed, exact collision correction; retain former attribution
            # in history. Any other cross-case collision stays pending.
            if row=="509" and h==htx and other==[("414","ethereum",htx)] and rows[other[0]]["status"]=="role_unresolved":
                old=rows.pop(other[0]);old.update(row=row,name=cohort[row]["name"],previous_catalog_row="414");rows[k]=old
                changes["heco_htx_corrected"]+=1
            else:
                collisions.append({"row":row,"other_rows":[x[0] for x in other],"reason":"cross_incident_hash_overlap"});continue
        t=rows.get(k)
        if t is None:
            t={"row":row,"year":int(cohort[row]["year"]),"name":cohort[row]["name"],"chain":chain,"transaction_id":h,"status":"role_unresolved","reviewed_roles":[],"receipt":v}
            rows[k]=t;changes["new_receipt_records"]+=1
        t.setdefault("additional_review",[]).append(e)
        role=e["role"]
        if t["status"]!="role_unresolved":continue
        # External explorer-only native sums are not independently validated by
        # receipt status, so keep them distinct from reviewed ledger movements.
        if role in MOV and e["grade"]=="saved_reviewed_economic_component":
            t["status"]="reviewed_movement";t["reviewed_roles"]=[role];changes["new_movement_roles"]+=1
        elif role in ("preparation","protective_withdrawal","arbitrage_recipient_separate","copycat_withdrawal","return_outside_72h","recovery_outside_72h"):
            t["status"]="reviewed_separate_role";t["reviewed_roles"]=[role];changes["separate_roles"]+=1
        else:
            t["status"]="source_role_only";t["reviewed_roles"]=[role];changes["source_only_roles"]+=1
    source=read(R/"batch-input/source-review-dec09-v5.json")
    missing=set(d["remaining_rows"])
    for s in source["entries"]:
        assert s["row"] in cohort
        if s.get("identifiers_present"):missing.discard(s["row"])
    states=Counter(t["status"] for t in rows.values())
    movement={k[0] for k,t in rows.items() if t["status"] in ("reviewed_movement","branch_movement_bound_verified")}
    total={"cohort_rows":len(cohort),"transactions":len(rows),"receipt_checks":len(checks),"receipt_check_status":dict(Counter(v["verification"] for _,_,v in checks)),"changes":dict(changes),"statuses":dict(states),"movement_records":states["reviewed_movement"]+states["branch_movement_bound_verified"],"movement_incidents":len(movement),"new_movement_incidents":len(movement-prior_movement),"remaining_without_identifiers":len(missing),"source_reviewed_rows":len(source["entries"]),"source_only_tool_observation_rows":sum(bool(s["observations"]) for s in source["entries"]),"scope_flags":sum(bool(s.get("scope_flag")) for s in source["entries"]),"collisions_held":len(collisions),"complete_routes":0}
    OUT.mkdir(parents=True,exist_ok=True)
    report={"summary":total,"transactions":list(rows.values()),"checks":results,"source_review":source,"remaining_rows":sorted(missing),"collisions":collisions,"note":"Source-only observations not pooled with independent route metrics; scope flags do not change frozen working cohort. Outside-72h recovery kept separately."}
    (OUT/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    with (OUT/"transactions.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields=["row","year","name","chain","transaction_id","status","reviewed_roles"]
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader()
        for t in rows.values():w.writerow({**t,"reviewed_roles":"|".join(t.get("reviewed_roles",[]))})
    print(json.dumps(total,indent=2))
    print("NEW_MOVEMENT_ROWS "+json.dumps(sorted(movement-prior_movement)))
if __name__=="__main__":main()
