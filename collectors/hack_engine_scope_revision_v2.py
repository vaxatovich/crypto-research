"""Material scope revision, preserving the fixed 145-row working registry.

Only retrospective incident-type and threshold review. No chain collection,
new routes, economic-role promotion, or deletion of historical evidence.
"""
import argparse,json,csv
from pathlib import Path
from collections import Counter
from collectors.hack_engine import connect,encode,dump,digest

SOURCES={
"1289":[{"url":"https://www.halborn.com/blog/post/explained-the-stablemagnet-rugpull-june-2021","finding":"Published 2021-07-03; explicitly attributes the theft to the project team."},{"url":"https://revoke.cash/exploits/stablemagnet?chainId=56","finding":"Incident dated 2021-06-23; explicitly classifies the event as an insider exit scam, with recovery proceedings reported."}],
"413":[{"url":"https://www.theblock.co/news/ecosystems/2026-07-06-bonkdao-loses-20-million-following-malicious-governance-proposal-attack-407343","finding":"2026-07-06 report quotes operator describing approximately USD 20m treasury loss."},{"url":"https://www.quillaudits.com/blog/hack-analysis/bonk-dao-governance-takeover-exploit","finding":"Security analysis reports execution under existing governance rules, without a smart-contract vulnerability or stolen private key; actor attribution unconfirmed."}],
"1349":[{"url":"https://lemma.frame00.com/critical/briefs/111-wanchain-cardano-bridge-signature-encoding-reuse/","finding":"Reports approximate USD 9m–13m valuation range, depending on valuation point."},{"url":"https://crypto.news/wanchain-cardano-bridge-exploit-drains-515m-night-worth-9m/","finding":"2026-07-21 reporting estimates around USD 9m–10m at then-current price; not exact event-time valuation."}]
}
REASONS={
"1289":"Project-team exit scam as explicitly described by two security sources, inconsistent with the strict technical-compromise/social-engineering theft criterion and existing insider-exclusion precedent. Preserve all original ledger and incomplete windows; not applicable to strict-cohort measurements.",
"413":"Reported malicious treasury governance action; the retained sources do not establish that it satisfies the technical-compromise/social-engineering criterion rather than ordinary governance authorization. Scope uncertain; neither legal authorization nor absence of harm asserted.",
"1349":"The theft is documented but published USD estimates straddle USD 10m; the previously selected prior-day price proxy is not an independently established event-time valuation. Keep the proxy as a sensitivity scenario, not strict threshold proof."
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;c=connect(a.db)
 before={r["row"]:json.loads(r["payload"]) for r in c.execute("SELECT row,payload FROM incident")}
 assert len(before)==145 and sum(v.get("annual_inclusion")=="include_final" for v in before.values())==143
 ledger={(v["stage"],v["unit"]):v for v in json.loads((o/"closeout-ledger.json").read_text())}
 decisions=[];revisions=[]
 c.execute("CREATE TABLE IF NOT EXISTS publication_scope_revision_v2(row TEXT PRIMARY KEY,payload TEXT NOT NULL)")
 for k in SOURCES:
  old=before[k];assert old["annual_inclusion"]=="include_final"
  assert all(ledger[s,k]["status"]=="open" for s in ("windows","metrics","routes"))
  new="exclude_final" if k=="1289" else "pending"
  v={"row":k,"old_inclusion":"include_final","new_inclusion":new,"reason":REASONS[k],"sources":SOURCES[k],"prior_payload":old,"qualification":"Editorial review of retrieved web excerpts on 2026-12-11; full report bodies not archived. Original catalog amounts and chain evidence unchanged."}
  c.execute("INSERT INTO publication_scope_revision_v2 VALUES(?,?)",(k,encode(v)))
  c.execute("UPDATE incident SET payload=? WHERE row=?",(encode({**old,"annual_inclusion":new,"publication_scope_revision_v2":{x:y for x,y in v.items() if x!="prior_payload"}}),k))
  revisions.append(v)
  if new=="exclude_final":continue
  if k=="1349":
   attempts=[json.loads(r[0]) for r in c.execute("SELECT payload FROM closeout_attempt WHERE stage='scope' AND unit=? ORDER BY method",(k,))]
   assert len(attempts)==3
  else:
   assert ledger["scope",k]["attempts_logged"]==0
   attempts=[
    {"method":"incident_loss_source_review","source":SOURCES[k][0]["url"],"result":SOURCES[k][0]["finding"]},
    {"method":"independent_incident_type_review","source":SOURCES[k][1]["url"],"result":SOURCES[k][1]["finding"]},
    {"method":"strict_scope_criterion_reconciliation","source":"research/02-hack-flows/final-audit/README.md; publication-scope-revision-v2.json","result":"Technical compromise or social engineering must be established; current evidence does not settle eligibility under the existing definition."}]
  decisions.append({"stage":"scope","unit":k,"status":"closed_limited","reason":REASONS[k],"impact":"Outside strict primary denominator, retained in sensitivity analysis.","evidence":[q["url"] for q in SOURCES[k]]+["publication-scope-revision-v2.json"],"attempts":attempts})
  for s,impact in (("windows","Existing initial-position records remain archived; no selected balance estimate is added."),("metrics","No new timing measurement; unknown remains unknown."),("routes","No new tool occurrence or verified absence; retain all original records.")):
   assert ledger[s,k]["attempts_logged"]==0
   blocker="Eligibility of this case for the strict primary cohort remains unresolved after bounded scope review. No further measurement is required to describe the confirmed cohort; this does not assert that balances are technically unavailable."
   decisions.append({"stage":s,"unit":k,"status":"closed_limited","reason":blocker,"impact":impact,"evidence":["publication-scope-revision-v2.json"]+[q["url"] for q in SOURCES[k]],"structural_blocker":blocker,"attempts":[{"method":"scope_eligibility_prerequisite_review","source":"publication-scope-revision-v2.json","result":REASONS[k]}]})
 after={r["row"]:json.loads(r["payload"]) for r in c.execute("SELECT row,payload FROM incident")}
 assert set(before)==set(after) and sum(v.get("annual_inclusion")=="include_final" for v in after.values())==140
 assert c.execute("SELECT count(*) FROM tx").fetchone()[0]==537
 assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(c.execute("PRAGMA foreign_key_check"));c.commit();c.close()
 dump(o/"publication-scope-revision-v2.json",revisions);dump(o/"publication-scope-revision-decisions.json",{"decisions":decisions})
 print("SCOPE_REVISION_V2 "+encode({"working_rows":145,"strict_primary_before":143,"strict_primary_after":140,"new_exclusions":1,"new_scope_holds":2,"limited_stage_decisions":dict(Counter(v["stage"] for v in decisions)),"new_chain_measurements":0,"ledger_records":537}))
if __name__=="__main__":main()
