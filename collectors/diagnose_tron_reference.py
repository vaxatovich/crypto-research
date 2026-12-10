"""Reproduce timing diagnostics and self-contract destruction sensitivity from saved audit inputs.
Usage: python collectors/diagnose_tron_reference.py CONSOLIDATED_ZIP COMPARISON_CSV RECONCILED_EVENTS_CSV OUTDIR
"""
import argparse,csv,io,json,zipfile
from collections import Counter,defaultdict
from decimal import Decimal
from pathlib import Path
def read(p):
    with p.open(newline="") as f:return list(csv.DictReader(f))
def write(p,rows):
    with p.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def key(r):return r["tx"],int(r["index"])
def number(s):return Decimal(s) if s else None
def main():
    p=argparse.ArgumentParser()
    for n in ("consolidated","comparison","events","out"):p.add_argument(n,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.consolidated) as z:
        assert z.testzip() is None
        b={key(r):r for r in csv.DictReader(io.TextIOWrapper(z.open("balances_consolidated.csv")))}
    c=read(a.comparison);assert len(b)==len(c)==len({key(r) for r in c})==9178
    report=[];groups=defaultdict(Counter)
    for r in c:
        old=b[key(r)];assert old["wallet"]==r["wallet"] and old["freeze_utc"]==r["freeze_utc"]
        e=number(r["external_usdt"]);v=number(r["candidate_usdt"]);s=number(old["snapshot_raw"])
        s=s/1000000 if s is not None else None
        disagree=e is not None and v is not None and abs(e-v)>1
        assert disagree==(r["verdict"]=="disagreement")
        flags={"overlap":int(e is not None and v is not None),
               "disagreement":int(disagree),
               "disagreement_with_snapshot":int(disagree and s is not None),
               "disagreement_external_matches_snapshot":int(disagree and s is not None and abs(e-s)<=1),
               "disagreement_external_matches_snapshot_cent":int(disagree and s is not None and abs(e-s)<=Decimal(".01")),
               "external_zero_internal_positive":int(e==0 and v is not None and v>0),
               "external_zero_internal_positive_snapshot_zero":int(e==0 and v is not None and v>0 and s==0),
               "missing_external_zero":int(r["provenance"]=="missing" and e==0),
               "missing_external_zero_snapshot_zero":int(r["provenance"]=="missing" and e==0 and s==0)}
        for g in ("all",r["freeze_utc"][:4]):groups[g].update(flags)
        report.append({**r,"later_snapshot_usdt":str(s) if s is not None else "",**flags})
    write(a.out/"tron_external_snapshot_diagnostics.csv",report)
    h=read(a.events);assert len(h)==17397
    burn=defaultdict(Counter)
    for r in h:
        if r["event"]!="DestroyedBlackFunds(address,uint256)":continue
        assert r["token"]=="USDT"
        n=int(r["destroyed_units_raw"]);assert n>=0
        kind="contract_self" if r["wallet_hex"].lower()==r["contract"].lower() else "other_address"
        for y in ("all",r["timestamp_utc"][:4]):
            burn[(r["chain"],y)].update({kind+"_count":1,kind+"_raw":n,"total_count":1,"total_raw":n})
    result=[]
    for (chain,year),g in sorted(burn.items()):
        result.append({"chain":chain,"year":year,**{k+"_count":g[k+"_count"] for k in ("total","contract_self","other_address")},**{k+"_usdt":str(Decimal(g[k+"_raw"])/1000000) for k in ("total","contract_self","other_address")}})
    write(a.out/"usdt_destruction_self_address_sensitivity.csv",result)
    summary={k:dict(v) for k,v in groups.items()}
    (a.out/"timing_diagnostic_summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
