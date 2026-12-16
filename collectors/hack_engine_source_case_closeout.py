"""Bounded disposition of the four independently reviewed source cases.

The status is limited only when all remaining relevant records were covered
by the actual retained source and chain-evidence checks. Original economic
roles, scope decisions and tool observations remain unchanged.
"""
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from collectors.hack_engine import connect,dump,encode
from collectors.hack_engine_closeout import ROLE_OK
from collectors.hack_seed_inventory import R

CASES={"436","1301","977","1243"}
SOURCE=R/"batch-input/official-role-source-review-dec10.json"
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    out=a.out;c=connect(a.db,True)
    u={(v["stage"],str(v["unit"])):v for v in json.loads((out/"closeout-ledger.json").read_text())}
    reports=json.loads(SOURCE.read_text())
    refs={v["row"]:v for v in reports["reports"]+reports["incident_corroboration"]}
    assert set(refs)==CASES
    audited=json.loads((out/"source-role-reconciliation.json").read_text())
    bykey={(v["row"],v["chain"],v["hash"]):v for v in audited}
    assert len(bykey)==59
    review=json.loads((out/"official-execution-role-summary.json").read_text())
    assert review["records_in_source_batch"]==59 and review["rpc_requests"]==0
    cross=json.loads((out/"bounded-role-crosscheck.json").read_text())
    crossholds=json.loads((out/"bounded-role-crosscheck-holds.json").read_text())
    assert not cross and not crossholds
    diagnostic=json.loads((out/"remaining-role-diagnostic.json").read_text())
    previous={(v["row"],v["chain"],v["hash"]):v for v in diagnostic}
    # Cross-check actually operated on the same relevant queue before this
    # source review. Do not treat a generic absence of a record as a source
    # or an additional retrieval attempt.
    outside={(v["row"],v["chain"],v["hash"]) for v in c.execute("SELECT row,chain,hash FROM research_time_scope WHERE status='definitely_after_72h'")}
    verified={(v["row"],v["chain"],v["hash"]) for v in c.execute("SELECT row,chain,hash FROM task WHERE stage='decode_receipt' AND state='verified'")}
    pending=defaultdict(list)
    for t in c.execute("SELECT row,chain,hash,status FROM tx"):
        k=(t["row"],t["chain"],t["hash"])
        if t["status"] not in ROLE_OK and k not in outside:pending[t["row"]].append(k)
    decisions=[];rows=[]
    for row in sorted(CASES):
        keys=pending[row];unit=u["roles",row];ref=refs[row]
        done=all(k in bykey and k in previous and k in verified for k in keys)
        counts=Counter(bykey[k]["outcome"] for k in keys if k in bykey)
        z={"row":row,"remaining_records":len(keys),"covered_by_all_evidence_checks":done,"public_reference_outcomes":dict(counts),"prior_status":unit["status"],"decision":"hold"}
        if unit["status"]!="open" or not keys or not done or unit.get("attempts_logged")!=0:
            rows.append(z);continue
        assert sum(counts.values())==len(keys)
        # The three methods are actual completed runs / an independently
        # read additional report; they are not repeated guesses at a role.
        attempts=[
           {"method":"canonical_existing_branch_role_crosscheck","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48531621727; bounded-role-crosscheck.json","result":"All "+str(len(keys))+" remaining records were in the verified, relevant role queue; the crosscheck established no exact reconciled branch movement for the remaining records."},
           {"method":"recorded_public_reference_reconciliation","source":"https://github.com/vaxatovich/crypto-research/actions/runs/48534408677; source-role-reconciliation.json","result":"All remaining records were screened; exact public-reference mentions: "+str(counts["public_source_exact_identifier"])+". Identifier mentions alone do not determine economic role."},
           {"method":"independent_operator_or_incident_report_review","source":ref["source"]+"; https://github.com/vaxatovich/crypto-research/actions/runs/48536260296","result":ref.get("source_note",ref.get("finding",""))+" The unresolved roles were not independently established by this additional review; no unsupported promotion."}
        ]
        decisions.append({"stage":"roles","unit":row,"status":"closed_limited",
            "reason":"All remaining relevant transaction records are covered by the three bounded checks. Their economic purpose or asset provenance is not established sufficiently for a positive movement or tool observation.",
            "impact":"Preserve the existing classified records, all unresolved transaction statuses and uncertainty. No absence of tool use, no zero movement and no inferred incident-wide metric.",
            "evidence":["source-role-reconciliation.json","remaining-role-diagnostic.json","official-execution-role-summary.json",ref["source"],"research-time-scope.json"],"attempts":attempts})
        z["decision"]="closed_limited";rows.append(z)
    dump(out/"official-source-case-review.json",rows);dump(out/"official-source-case-decisions.json",{"decisions":decisions})
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.close()
    print("BOUNDED_SOURCE_CASES "+encode({"cases_reviewed":len(rows),"limited_decisions":len(decisions),"unresolved_records_preserved":sum(z["remaining_records"] for z in rows if z["decision"]=="closed_limited"),"rows":rows}))
if __name__=="__main__":main()
