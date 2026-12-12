"""Manual adjudication of already-retained exact public source references.

The archive contexts and canonical observations are rechecked on every run.
Review purpose only; no post-theft tool positives, recipient attribution,
route expansion, or full incident loss estimates.
"""
import argparse,json
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,digest,encode,dump,evm_receipt,decode_evm

# (row, unique existing identifier prefix, source domain substring, context
# phrase, verified UTC date, role, evidence test, corroborating public source)
RULES=[
("1038","0x9e8d4d98","dn.institute","drained from CoinEx","2023-09-12","initial_debit","exact_dai","https://www.theblock.co/news/regulation/2023-09-12-coinex-assures-users-that-funds-are-safe-following-exploit-250472"),
("1305","0x9ae755bf","dn.institute","3,394,823","2022-11-01","initial_debit","exact_usdc","https://insights.deribit.com/exchange-updates/1-november-incident-report-and-next-steps/"),
("426","0x68139cda","dn.institute","USDT being drained","2023-07-22","initial_debit","exact_usdt","https://www.economywatch.com/news/hackers-steal-over-31-trillion-from-alphapo-crypto-platform"),
("1363","0x14cdf1a6","cork.tech","Skewing risk-premium","2025-05-28","initial_exploit_execution","erc20_events",""),
("1363","0xfd89cdd0","cork.tech","draining the entire supply","2025-05-28","initial_exploit_execution","erc20_events",""),
("1363","0x66128def","cork.tech","ability to create new Cork markets was also disabled","2025-05-28","project_mitigation_execution","no_erc20_events",""),
("1363","0xeb4d7c79","cork.tech","pause Cork’s four other remaining markets","2025-05-28","project_mitigation_execution","no_erc20_events",""),
("264","3cBEK257es","dn.institute","funded with 5 million USDC","2022-10-11","preparation_funding","sol_usdc_funding","https://app.midpage.ai/document/united-states-v-eisenberg-1000440607078"),
("264","66AFLig3vs","dn.institute","funded with 5 million USDC","2022-10-11","preparation_funding","sol_usdc_funding","https://www.certik.com/blog/mango-market"),
("338","0xb7a948b2","therecord.media","offering to pay the hacker a bug bounty","2022-01-28","incident_communication","no_erc20_events",""),
("375","0x6040f202","certik.com","granted on Dec-26-2024","2024-12-26","pre_event_control_change","no_erc20_events",""),
("962","0xc310a0af","euler.finance","carries out the first exploit","2023-03-13","initial_exploit_execution","erc20_events",""),
("771","0x20a6dcff","certik.com","to manipulate the price","2022-04-02","preparation","erc20_events",""),
("693","0xcd475564","beosin.com","main attack transaction","2026-01-08","initial_exploit_execution","erc20_events",""),
("856","0x745ddedf","cointelegraph.com","transaction from the exploit","2021-02-13","initial_exploit_execution","erc20_events",""),
("257","0x2fd0aaf0","rekt.news","Reference Transaction","2021-05-07","initial_exploit_execution","erc20_events",""),
("773","0x217c45c1","rekt.news","Withdrawal Creation Transaction","2026-07-22","initial_withdrawal_request","no_erc20_events",""),
]
EXACT={"exact_dai":("0x6b175474e89094c44da98b954eedeac495271d0f",408741569794772462030764),
"exact_usdc":("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",3394823000000),
"exact_usdt":("0xdac17f958d2ee523a2206206994597c13d831ec7",6074170810981)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();c=connect(a.db);out=a.out
    src=json.loads((out/"remaining-role-operator-source-audit.json").read_text())
    selected=[z for z in src if z["source_status_after_operator_domain_review"]=="exact_public_reference"];assert len(selected)==33
    before={(t["row"],t["chain"],t["hash"]):t["status"] for t in c.execute("SELECT * FROM tx")}
    reviewed=[];held=[];covered=set()
    for row,prefix,domain,phrase,day,role,test,corrob in RULES:
        zz=[z for z in selected if z["row"]==row and z["hash"].startswith(prefix)];assert len(zz)==1
        z=zz[0];k=(row,z["chain"],z["hash"]);covered.add(k)
        try:
            reports=z["prior_source_results"]+z["new_source_results"]+z.get("operator_domain_review",[])
            qs=[q for q in reports if q.get("exact_identifier_match") and domain in q["url"] and phrase.casefold() in " ".join(q.get("context",[])).casefold()]
            assert qs,"source context mismatch"
            q=qs[0];assert q.get("body_sha256")
            t=c.execute("SELECT * FROM tx WHERE row=? AND chain=? AND hash=?",k).fetchone();assert t["status"] in {"role_unresolved","source_role_only"}
            prior=json.loads(t["payload"]);assert not prior.get("reviewed_roles"),"existing role requires manual reconciliation"
            r=c.execute("SELECT o.payload,o.status FROM task t JOIN observation o ON o.task_id=t.id WHERE t.row=? AND t.chain=? AND t.hash=? AND t.stage='decode_receipt'",k).fetchone();assert r and r["status"]=="verified"
            o=json.loads(r["payload"]);assert o.get("evidence_sha256")
            assert datetime.fromtimestamp(o["timestamp"],timezone.utc).date().isoformat()==day
            if test=="sol_usdc_funding":
                assert o["execution_success"] is True
                es=o["token_deltas"];assert len(es)==2
                assert all(e["mint"]=="EPjFWdd5AufqSSqeM2qN1zybapC8G4wEGGkZwyTDt1v" and e["decimals"]==6 for e in es)
                ds=[int(e["delta_raw"]) for e in es];assert sum(ds)==0 and 4999998000000<=max(ds)<=5000000000000
                refs=o["evidence_sha256"]
            else:
                data,status,refs=evm_receipt(c,k[1],k[2]);assert status=="verified"
                receipt,ts=data;assert ts==o["timestamp"] and int(receipt["status"],16)==1
                d=decode_evm(k[1],receipt)
                if test=="erc20_events":assert d["transfers"]
                elif test=="no_erc20_events":assert not d["transfers"]
                else:
                    asset,raw=EXACT[test];assert len(d["transfers"])==1
                    e=d["transfers"][0];assert e["asset"]==asset and int(e["raw"])==raw and d["operation"]=="direct_erc20_transfer"
            status="reviewed_movement" if role=="initial_debit" else "reviewed_separate_role"
            rec={"row":row,"chain":k[1],"hash":k[2],"role":role,"status":status,"source":q["url"],"source_body_sha256":q["body_sha256"],"source_context_sha256":digest(encode(q["context"])),"corroborating_incident_source":corrob or None,"receipt_refs":refs,"verified_date_utc":day,"qualification":"Exact published purpose and matching canonical execution/component evidence. Initial debit is a selected token transfer, not full incident loss. Separate roles do not imply zero native or internal movement. No post-theft tool usage or incident-wide time established."}
            v={**prior,"status":status,"reviewed_roles":[role],"additional_review":(prior.get("additional_review") or [])+[rec]}
            c.execute("UPDATE tx SET status=?,payload=? WHERE row=? AND chain=? AND hash=?",(status,encode(v),*k))
            c.execute("INSERT INTO economic_role_revision VALUES(?,?,?,?,?)",(digest(encode([*k,"manual_exact_source_role_dec10_v1"])),*k,encode({**rec,"prior_payload":prior})))
            reviewed.append(rec)
        except (AssertionError,KeyError,TypeError,ValueError) as exc:held.append({"row":row,"reason":str(exc) or type(exc).__name__})
    # Record exact links that demonstrably do not align with the incident or
    # source chronology. Do not silently discard or reattribute them.
    conflicts=[]
    for z in selected:
        k=(z["row"],z["chain"],z["hash"])
        if k in covered:continue
        if z["row"]=="823":conflicts.append({"row":"823","reason":"source example is a 2020 transaction, not the 2022 incident"})
        elif z["row"]=="1043" and z["hash"].startswith("0x63b24335"):conflicts.append({"row":"1043","reason":"source communication date differs from verified block date"})
        elif z["row"]=="532" and z["hash"].startswith("0x194c25c2"):conflicts.append({"row":"532","reason":"source stated time differs from verified block time"})
    changed={(v["row"],v["chain"],v["hash"]) for v in reviewed}
    assert len(before)==c.execute("SELECT count(*) FROM tx").fetchone()[0]
    assert all(t["status"]==before[(t["row"],t["chain"],t["hash"])] for t in c.execute("SELECT row,chain,hash,status FROM tx") if (t["row"],t["chain"],t["hash"]) not in changed)
    c.commit();assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
    dump(out/"manual-exact-source-role-review.json",reviewed);dump(out/"manual-exact-source-role-holds.json",held);dump(out/"manual-exact-source-time-conflicts.json",conflicts)
    print("MANUAL_EXACT_ROLE "+encode({"source_records_reviewed":len(selected),"rules_tested":len(RULES),"confirmed_roles":len(reviewed),"status_counts":dict(Counter(v["status"] for v in reviewed)),"role_counts":dict(Counter(v["role"] for v in reviewed)),"affected_cases":len({v["row"] for v in reviewed}),"holds":held,"chronology_conflicts":conflicts,"remaining_unresolved_in_exact_batch":len(selected)-len(reviewed),"new_post_theft_tool_observations":0,"rpc_requests":0}))
if __name__=="__main__":main()
