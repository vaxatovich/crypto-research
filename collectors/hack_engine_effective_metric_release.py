"""Aggregate publication audit of retained versions, without new chain collection."""
import argparse,json,csv,sqlite3
from collections import Counter,defaultdict
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--db',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();o=a.out
 def read(n):return json.loads((o/n).read_text())
 def dump(n,x):(o/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
 c=sqlite3.connect('file:'+str(a.db.resolve())+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
 inv={v['row']:v for v in read('unified-case-inventory.json')};ledger={(v['stage'],v['unit']):v for v in read('closeout-ledger.json')}
 scope={r['row']:json.loads(r['payload'])['annual_inclusion'] for r in c.execute('SELECT row,payload FROM incident')}
 assert len(inv)==145 and scope=={k:v['scope'] for k,v in inv.items()}
 rr=read('measurement-revision-publication-registry.json');assert len(rr)==1
 r=rr[0];rev=c.execute('SELECT * FROM token_window_revision WHERE id=?',(r['effective_revision_id'],)).fetchone();v=json.loads(rev['payload']);old=v['prior'];new=v['revision']
 assert rev['status']=='reconciled' and rev['window_id']==old['id']==r['previous_window_id'] and new['id']==r['effective_revision_id']
 assert json.loads(c.execute('SELECT payload FROM token_window WHERE id=?',(old['id'],)).fetchone()[0])==old
 assert int(new['opening_raw'])+int(new['incoming_raw'])-int(new['outgoing_raw'])==int(new['closing_raw'])==int(new['metric']['closing_raw'])
 assert int(new['balance_residual_raw'])==0 and new['balance_reconciled'] and new['metric_eligible']
 assert r['planned_anchors_covered']==r['planned_anchor_count']==2 and r['known_initial_records_covered']==r['known_initial_transaction_records']==3
 assert r['verified_event_count']==67 and r['verified_receipt_reference_count']==6
 canon=json.loads(c.execute("SELECT payload FROM source_document WHERE id='canonical'").fetchone()[0]);legacy={w['branch']:w for w in canon['branch_metric_audit']['windows']}
 counts=Counter();old_counts=Counter();case=defaultdict(Counter);branches=Counter();labels=('first','t70','t80','t90','t100');nrev=0;excluded=0
 for table,status in (('token_window','reconciled'),('share_window','reconciled'),('utxo_metric','verified'),('metric_regression','matched')):
  for q in c.execute('SELECT * FROM '+table+' WHERE status=?',(status,)):
   w=json.loads(q['payload']);k=q['row']
   if table!='metric_regression' and (not w.get('metric_eligible') or any(e.get('kind')=='unwrap_weth' for e in w.get('frontier',[]))):excluded+=1;continue
   original=w if table=='utxo_metric' else w['metric']
   if table=='token_window' and q['id']==old['id']:w=new;nrev+=1
   m=w if table=='utxo_metric' else w['metric']
   if table in ('token_window','share_window'):duration=w['end']-w['start']
   elif table=='metric_regression':duration=(canon['ostium_72h_window']['end']-canon['ostium_72h_window']['start']) if q['branch']=='ostium_sequential' else legacy[q['branch']]['observed_seconds']
   else:duration=None
   assert duration is None or 0<=duration<=259200
   branches[k]+=1;prevlo=prevhi=-1
   for label in labels:
    z=m['crossings'][label];st=z['status'];lo=z.get('earliest_seconds');hi=z.get('latest_seconds');old_counts[original['crossings'][label]['status']]+=1
    assert st in {'block_timestamp_exact','same_block','interval','right_censored','crossing_not_proven','fee_excluded_threshold_not_reached'}
    assert all(type(x)==int and 0<=x<=259200 and (duration is None or x<=duration) for x in (lo,hi) if x is not None)
    assert lo is None or hi is None or lo<=hi
    assert lo is None or lo>=prevlo;assert hi is None or hi>=prevhi
    if lo is not None:prevlo=lo
    if hi is not None:prevhi=hi
    if st in ('block_timestamp_exact','same_block'):assert lo is not None and hi==lo
    if st=='same_block':assert lo==0
    if st=='interval':assert lo is not None and hi is not None and lo<hi
    if st=='right_censored':assert lo is None and hi is None and duration is not None
    counts[st]+=1;case[k][st]+=1
 assert nrev==1 and sum(branches.values())==84 and len(branches)==35 and sum(counts.values())==420 and excluded==2
 assert old_counts=={'block_timestamp_exact':248,'same_block':12,'interval':10,'right_censored':144,'crossing_not_proven':4,'fee_excluded_threshold_not_reached':2}
 assert counts=={'block_timestamp_exact':249,'same_block':12,'interval':9,'right_censored':144,'crossing_not_proven':4,'fee_excluded_threshold_not_reached':2}
 checked={(x['row'],x['chain'],x['hash']) for f in ('residual-candidate-rpc.json','final-identifier-provider-results.json') for x in read(f)}
 gaps=[]
 for k in ('252','1242'):
  unmatched=prior_checks=0
  for q in c.execute('SELECT payload FROM candidate WHERE row=?',(k,)):
   v=json.loads(q['payload']);h=v.get('hash',v.get('transaction_id'));ch=v['chain']
   if not c.execute('SELECT 1 FROM tx WHERE row=? AND chain=? AND hash=?',(k,ch,h)).fetchone():
    unmatched+=1;prior_checks+=((k,ch,h) in checked)
  gaps.append({'row':k,'unmatched_candidates':unmatched,'exact_match_in_two_saved_provider_check_logs':prior_checks,'qualification':'No proof of exhausted identifier attempts for these particular candidates. No new retrieval.'})
 assert sum(v['unmatched_candidates'] for v in gaps)==5 and not sum(v['exact_match_in_two_saved_provider_check_logs'] for v in gaps)
 annual=[];coverage=read('current-publication-coverage.json')['annual'];outside={r['year']:r['unadjudicated_outside_registry_rows'] for r in coverage}
 for y in range(2020,2027):
  ks=[k for k,v in inv.items() if v['year']==y and scope[k]=='include_final'];n=len(ks);cc=sum((case[k] for k in ks),Counter());m=sum(branches[k]>0 for k in ks);num=sum(case[k]['block_timestamp_exact']+case[k]['same_block']+case[k]['interval']>0 for k in ks)
  annual.append({'year':y,'primary_N':n,'cases_with_scoped_metrics':m,'cases_without_scoped_metrics':n-m,'cases_with_numeric_branch_metrics':num,'branch_records':sum(branches[k] for k in ks),'exact_entries':cc['block_timestamp_exact']+cc['same_block'],'interval_entries':cc['interval'],'right_censored_entries':cc['right_censored'],'unproven_or_excluded_entries':cc['crossing_not_proven']+cc['fee_excluded_threshold_not_reached'],'outside_registry_scope_rows':outside[y],'incident_wide_speed_established':0,'strict_tool_frequency_comparison':'not_approved'})
 assert sum(x['primary_N'] for x in annual)==139 and sum(x['branch_records'] for x in annual)==84 and sum(x['outside_registry_scope_rows'] for x in annual)==79
 k='799';q=list(c.execute("SELECT payload FROM metric_regression WHERE row=? AND status='matched'",(k,)));assert len(q)==1
 w=json.loads(q[0][0]);assert w['scope']=='downstream_address_token_lot_not_incident' and not w['differences']
 src=[v for v in read('remaining-role-operator-source-audit.json') if v['row']==k];assert len(src)==23 and all(v['source_status_after_operator_domain_review']=='report_retrieved_no_exact_reference' for v in src)
 assert all(any(r.get('status')=='retrieved' and not r.get('exact_identifier_match') and r.get('body_sha256') for r in v.get('prior_source_results',[])+v.get('new_source_results',[])+v.get('operator_domain_review',[])) for v in src)
 assert ledger['roles',k]['status']=='closed_limited' and ledger['roles',k]['attempts_logged']==3
 tool={v['row']:v for v in read('tool-observation-draft.json')};assert all(tool[k]['route_coverage_lower_bound']=='partial_route' and not tool[k]['corroborated_day_positive_categories'] and not tool[k]['other_reviewed_role_labels_pending_reverification'] for k in ('799','590'))
 assert branches['590']==2 and branches['799']==1
 assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not list(c.execute('PRAGMA foreign_key_check'));c.close()
 summary={'working_rows':145,'primary_N':139,'branch_records':84,'incident_cases_with_scoped_metrics':35,'threshold_entries':420,'previous_metric_states':dict(old_counts),'effective_metric_states':dict(counts),'replaced_metric_versions':nrev,'unmatched_candidates_in_two_cases':5,'documented_prior_exact_provider_checks_in_two_logs':0,'kucoin_source_records_rechecked':23,'new_chain_measurements':0,'final_qa_approved':False}
 dump('effective-metric-release-audit.json',{'summary':summary,'annual':annual,'candidate_gaps':gaps,'qualification':'Aggregate release candidate, not final annual comparisons. Previous observations remain archived. No new source retrieval or attribution.'})
 decisions=[]
 def limited(stage,k,reason,impact,attempts):
  assert ledger[stage,k]['status']=='open' and ledger[stage,k]['attempts_logged']==0
  decisions.append({'stage':stage,'unit':k,'status':'closed_limited','reason':reason,'impact':impact,'evidence':['effective-metric-release-audit.json','measurement-revision-publication-registry.json','remaining-role-operator-source-audit.json','tool-observation-draft.json'],'attempts':attempts})
 methods=[{'method':'effective_version_and_threshold_audit','source':'effective-metric-release-audit.json','result':'Reconciled revision replaces a historical metric version once; 84 branch records and 420 threshold entries pass structural checks.'},{'method':'selected_window_coverage_audit','source':'measurement-revision-publication-registry.json','result':'Selected accounting reviewed and two branch records retained; no incident-wide denominator established.'},{'method':'strict_publication_scope_review','source':'tool-observation-draft.json; effective-metric-release-audit.json','result':'Partial coverage; no strict incident-level category occurrence or absence established.'}]
 limited('metrics','590','Two effective selected-scope metric records accepted; old version superseded only in publication view.','Retain component measurements only, no incident-wide speed.',methods)
 limited('routes','590','Partial observation of selected positions; no strict incident-level tool classification established.','Unknown is not absence. No further route inference.',methods)
 methods=[{'method':'retained_role_source_result_audit','source':'remaining-role-operator-source-audit.json','result':'23 record-specific public report retrieval results contain no exact reference establishing attribution; three earlier role methods are documented.'},{'method':'retained_legacy_metric_scope_check','source':'metric_regression in store.sqlite','result':'One matched downstream-only metric; no discrepancy. This is not an original incident denominator.'},{'method':'selected_balance_and_publication_scope_review','source':'unified-case-inventory.json; tool-observation-draft.json; effective-metric-release-audit.json','result':'Selected historical downstream branch retained. Initial components and remaining attribution unmeasured. Strict tool states remain unknown.'}]
 for s,impact in [('windows','Original positions remain unmeasured; retain partial selected evidence.'),('metrics','Downstream component only; do not infer incident-wide timing.'),('routes','Partial scope; unknown categories and unmeasured components retained.')]:limited(s,'799','Bounded study review of retained evidence. One downstream-only measurement, with original-asset coverage unresolved after documented source checks. Additional data may exist.',impact,methods)
 assert len(decisions)==5
 dump('effective-metric-release-decisions.json',{'decisions':decisions})
 with (o/'effective-metric-release-annual.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
 print('EFFECTIVE_METRIC_RELEASE '+json.dumps(summary,sort_keys=True));print('DECISIONS '+json.dumps(dict(Counter(v['stage'] for v in decisions)),sort_keys=True))
if __name__=='__main__':main()
