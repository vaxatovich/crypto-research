"""Independent published-reference comparison, not archive-state verification.
Match freeze event identity across datasets; blanks are never zero.
TrustSniffer balance calculation details need verification before promoting any missing rows."""
import csv, hashlib, io, json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.request import Request, urlopen
OUT=Path("output");OUT.mkdir(exist_ok=True)
SOURCE="https://raw.githubusercontent.com/trustsniffer/trustsniffer-security-research/d7b1d253be754cc1651a3e628c7465f016e4c0ab/data/stablecoin-freeze-events.csv"
BLOB="6d35634dc17f36f56b668688a73a1a9df15747d7"
ALPHABET="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def addr(x):
 x=x.strip()
 h=x.lower().removeprefix("0x")
 if len(h)==42 and h[:2]=="41":h=h[2:]
 if len(h)==40 and all(c in "0123456789abcdef" for c in h):return h
 n=0
 for c in x:n=n*58+ALPHABET.index(c)
 raw=n.to_bytes((n.bit_length()+7)//8,"big")
 if len(raw)!=25 or raw[0]!=65 or hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4]!=raw[-4:]:raise ValueError("invalid address")
 return raw[1:21].hex()
def tx(x):
 h=x.strip().lower().removeprefix("0x")
 assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
 return h
def stamp(x):
 d=datetime.fromisoformat(x.replace("Z","+00:00"))
 assert d.tzinfo is not None
 return d.astimezone(timezone.utc)
def read(f):
 with f.open(newline="") as s:return list(csv.DictReader(s))
def write(path,rr):
 if not rr:return
 with path.open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def source_balance(s):
 if not s.strip():return None
 d=Decimal(s)
 assert d.is_finite() and d>=0
 return d
def key(r):return (tx(r["tx"]),int(r["index"]))
def main():
 with urlopen(Request(SOURCE,headers={"User-Agent":"stablecoin-research/1.0"}),timeout=90) as r:raw=r.read(15_000_000)
 assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==BLOB
 (OUT/"trustsniffer_source.csv").write_bytes(raw)
 ext=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
 files=list(Path("input/consolidated").rglob("balances_consolidated.csv"));assert len(files)==1
 rr=read(files[0]);assert len(rr)==9178
 original={key(r):r for r in rr};assert len(original)==9178
 for r in rr:r["provenance"]="forward_ledger" if r["status"]=="candidate_ledger_reconciled" else "missing"
 for folder,want in [("pilot",21),("mass",118)]:
  n=0
  for f in Path("input/"+folder).rglob("results.json"):
   for r in json.loads(f.read_text()):
    if r["original_status"]!="unavailable" or r["status"]!="conditional_reverse_candidate":continue
    o=original[key(r)];assert o["provenance"]=="missing" and addr(o["wallet"])==addr(r["wallet"]) and int(r["balance_raw"])>=0
    o.update(balance_raw=r["balance_raw"],provenance=folder);n+=1
  assert n==want,(folder,n)
 assert sum(r["provenance"]!="missing" for r in rr)==8289
 lookup=defaultdict(list);other=Counter()
 for r in ext:
  if r["network"].lower()!="tron" or r["token"].upper()!="USDT" or r["action"].lower()!="frozen":continue
  t=stamp(r["time_utc"])
  if not datetime(2020,1,1,tzinfo=timezone.utc)<=t<datetime(2026,11,1,tzinfo=timezone.utc):continue
  try:lookup[(tx(r["tx_hash"]),addr(r["address"]),int(r["block"]),t)].append(r)
  except Exception as e:other["invalid_source_identity"]+=1
 report=[];matched_keys=set()
 for r in rr:
  k=(tx(r["tx"]),addr(r["wallet"]),int(r["block_number"]),stamp(r["freeze_utc"]))
  refs=lookup.get(k,[])
  source=None
  match="absent" if not refs else "ambiguous_duplicate" if len(refs)!=1 else "identity_matched"
  if len(refs)==1:
   matched_keys.add(k)
   try:source=source_balance(refs[0]["balance_at_freeze"])
   except (InvalidOperation,AssertionError):match="invalid_external_balance"
  prior=Decimal(int(r["balance_raw"]))/1_000_000 if r["provenance"]!="missing" else None
  if match!="identity_matched":verdict=match
  elif source is None:verdict="source_blank"
  elif prior is None:verdict="external_zero_only" if source==0 else "external_positive_only"
  elif source==prior:verdict="exact_agreement"
  elif abs(source-prior)<=Decimal("0.01"):verdict="within_one_cent"
  elif abs(source-prior)<=Decimal("1"):verdict="within_one_token"
  else:verdict="disagreement"
  report.append({"wallet":r["wallet"],"tx":r["tx"],"index":r["index"],"freeze_utc":r["freeze_utc"],"block_number":r["block_number"],"original_status":r["status"],"provenance":r["provenance"],"candidate_usdt":str(prior) if prior is not None else "","external_usdt":str(source) if source is not None else "","external_rows":len(refs),"verdict":verdict,"difference_usdt":str(source-prior) if source is not None and prior is not None else ""})
 groups={"all":report,"existing_candidates":[r for r in report if r["provenance"]!="missing"],"missing":[r for r in report if r["provenance"]=="missing"],"july12_empty":[r for r in report if r["original_status"]=="empty_history_unverified" and r["freeze_utc"].startswith("2025-07-12")],"july12_controls":[r for r in report if r["original_status"]=="candidate_ledger_reconciled" and r["freeze_utc"].startswith("2025-07-12")]}
 summary={"source_url":SOURCE,"source_git_blob":BLOB,"source_sha256":hashlib.sha256(raw).hexdigest(),"source_rows":len(ext),"source_target_rows":sum(map(len,lookup.values())),"source_duplicate_keys":sum(len(v)>1 for v in lookup.values()),"source_unmatched_keys":len(set(lookup)-matched_keys),"source_issues":dict(other),"groups":{},"promoted_candidates":0}
 for name,group in groups.items():
  summary["groups"][name]={"rows":len(group),"counts":dict(Counter(r["verdict"] for r in group))}
  if name=="july12_empty":assert len(group)==679
  if name=="july12_controls":assert len(group)==111
 write(OUT/"comparison.csv",report)
 (OUT/"summary.json").write_text(json.dumps(summary,indent=2))
 print("EXTERNAL_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
