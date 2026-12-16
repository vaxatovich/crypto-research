"""Second-pass historical evidence discovery and receipt validation.

Only public incident records and read-only blockchain queries. A successful
receipt is not a theft attribution, and no route metrics are inferred.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from collectors.hack_missing_discovery import get, parse_explorer, norm, ALIASES
from collectors.hack_flows import DEFAULT_RPC
from onchain.rpc import CachedRPC

OUT=Path("output/hack-residual")
ROOT=Path(__file__).resolve().parents[1]
LEADS=ROOT/"research/02-hack-flows/batch-input/source-leads-dec09.json"
CHAINS={"ethereum":1,"bsc":56,"polygon":137,"arbitrum":42161,"optimism":10,"base":8453,
        "avalanche":43114,"fantom":250,"blast":81457,"cronos":25,"mantle":5000}
RPC={**DEFAULT_RPC,43114:"https://api.avax.network/ext/bc/C/rpc",250:"https://rpc.ftm.tools",
     81457:"https://rpc.blast.io",25:"https://evm.cronos.org",5000:"https://rpc.mantle.xyz"}
ALIASES2={"eth":"ethereum","bnb":"bsc","bnbchain":"bsc","bnbsmartchain":"bsc","binancesmartchain":"bsc",
          "arbitrumone":"arbitrum","polygonpos":"polygon","avax":"avalanche","ftm":"fantom","btc":"bitcoin",
          "sol":"solana","trx":"tron","ether":"ethereum","ethereum mainnet":"ethereum"}
NAMES={"ooki":["bzx"],"bunny":["pancakebunny"],"mangomarketsv3":["mangomarkets"],
       "inversefinancefrontier":["inversefinance"],"cryptocom":["cryptocom"],"binancecex":["binance"],
       "htx":["hecoandhtx","htxhecochain","hecobridgeandhtxexchange"],"liquidglobal":["liquid"],
       "abracadabraspell":["abracadabra","abracadabramoney"],"thorchaindex":["thorchain"],
       "tectonic":["tectonicfi"],"resolvusr":["resolv"],"swissborg":["swissborgkilnstaking"],
       "matcha":["matcha"],"rhealend":["rhea"],"somesing":["somesing"]}
DIRECT={"185":["https://official.beosin.com/resources/analysis-of-blast-defi-project-munchables-hack"],
        "930":["https://dn.institute/research/cyberattacks/incidents/2023-11-18-kronos/"],
        "1198":["https://blockmetric.io/security/incidents/56"]}
INDEXES=["https://dn.institute/research/cyberattacks/incidents/"]+[
    f"https://blockmetric.io/security/incidents?year={year}" for year in range(2022,2027)]
class Page(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.current=None;self.parts=[];self.hidden=0
    def handle_starttag(self,t,attrs):
        if t in ("script","style"):self.hidden+=1
        if t=="a":self.current=[dict(attrs).get("href",""),[]]
        if t in ("p","div","li","tr","h1","h2","h3","br"):self.parts.append("\n")
    def handle_endtag(self,t):
        if t in ("script","style"):self.hidden=max(0,self.hidden-1)
        if t=="a" and self.current:self.links.append((self.current[0]," ".join(self.current[1])));self.current=None
        if t in ("p","div","li","tr","h1","h2","h3"):self.parts.append("\n")
    def handle_data(self,t):
        if self.hidden:return
        self.parts.append(t)
        if self.current:self.current[1].append(t)
def fetch(u):
    try:
        b,ct,f=get(u,limit=3_000_000,timeout=12)
        if "html" not in ct.lower():return None,{"url":u,"status":"non_html"}
        p=Page();p.feed(b.decode("utf-8","replace"))
        return p,{"url":u,"final_url":f,"status":"read","sha256":hashlib.sha256(b).hexdigest()}
    except Exception as e:return None,{"url":u,"status":"failed","error":str(e)[:300]}
def chain(s):
    n=norm(s);return ALIASES2.get(n,n)
def names(r):
    n=norm(r["name"])
    return {n,*[norm(x) for x in NAMES.get(n,[])],*[norm(x) for x in ALIASES.get(n,[])]}
def close(a,b):
    try:return abs((date.fromisoformat(a)-date.fromisoformat(b)).days)<=3
    except (ValueError,TypeError):return False
def index_matches(r,u,label):
    d=re.search(r"20\d\d-\d\d-\d\d",u+" "+label)
    if d and not close(d.group(),r["catalog_date"]):return False
    n=norm(label);slug=norm(urlparse(u).path.rsplit("/",2)[-2]) if u.endswith("/") else norm(urlparse(u).path.rsplit("/",1)[-1])
    return any(len(a)>=4 and (a==n or n.startswith(a) or a in slug) for a in names(r))
def txlink(u):
    x=parse_explorer(u)
    if x:return x
    p=urlparse(u)
    if p.hostname in ("blastexplorer.io","explorer.blast.io"):
        m=re.search(r"/tx/(0x[0-9a-fA-F]{64})(?:/|$)",p.path)
        if m:return {"chain":"blast","transaction_id":m.group(1).lower(),"explorer_url":u}
    return None
def rpc_call(url,method,params):
    data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    with urlopen(Request(url,data,{"Content-Type":"application/json"}),timeout=10) as r: x=json.load(r)
    if x.get("error") or x.get("result") is None:raise ValueError(str(x.get("error") or "null result")[:250])
    return x["result"]
def verify(t,day):
    c=chain(t["chain"]);h=t["transaction_id"];out={**t,"chain":c,"verification":"unsupported_network_or_format","date_status":"unknown","economic_role":"unverified"}
    try:
        ts=None
        if c in CHAINS and re.fullmatch(r"0x[0-9a-fA-F]{64}",h):
            rpc=CachedRPC(RPC[CHAINS[c]].split(","),CHAINS[c],OUT/"raw"/str(CHAINS[c]),timeout=8)
            r=rpc.receipt(h)
            if r.get("transactionHash","").lower()!=h.lower():raise ValueError("receipt hash mismatch")
            b=rpc.block(int(r["blockNumber"],16))
            if b["hash"].lower()!=r["blockHash"].lower():raise ValueError("block hash mismatch")
            if int(r["status"],16)!=1:out["verification"]="failed_on_chain";return out
            ts=int(b["timestamp"],16);out.update(verification="confirmed_successful_receipt",block=int(r["blockNumber"],16))
        elif c=="bitcoin" and re.fullmatch(r"[0-9a-fA-F]{64}",h.removeprefix("0x")):
            h=h.removeprefix("0x").lower()
            b,_,_=get("https://blockstream.info/api/tx/"+h+"/status",limit=100_000,timeout=10);r=json.loads(b)
            if not r.get("confirmed"):out["verification"]="not_confirmed";return out
            ts=r["block_time"];out.update(verification="confirmed_transaction",block=r["block_height"])
        elif c=="solana" and re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{80,90}",h):
            errors=[]
            for url in ("https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"):
                try:
                    r=rpc_call(url,"getTransaction",[h,{"encoding":"json","maxSupportedTransactionVersion":0,"commitment":"finalized"}])
                    if h not in r["transaction"]["signatures"]:raise ValueError("signature mismatch")
                    if r.get("meta",{}).get("err") is not None:out["verification"]="failed_on_chain";return out
                    ts=r["blockTime"];out.update(verification="confirmed_successful_receipt",block=r["slot"]);break
                except Exception as e:errors.append(str(e))
            if ts is None:raise ValueError("; ".join(errors)[:250])
        elif c=="tron" and re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}",h):
            h=h.removeprefix("0x");body=json.dumps({"value":h}).encode()
            with urlopen(Request("https://api.trongrid.io/wallet/gettransactioninfobyid",body,{"Content-Type":"application/json"}),timeout=10) as r:x=json.load(r)
            if x.get("id","").lower()!=h.lower():raise ValueError("TRON hash mismatch")
            if x.get("result")=="FAILED" or x.get("receipt",{}).get("result") not in (None,"SUCCESS"):out["verification"]="failed_on_chain";return out
            ts=x["blockTimeStamp"]//1000;out.update(verification="confirmed_successful_receipt",block=x["blockNumber"])
        if ts is not None:
            dt=datetime.fromtimestamp(ts,timezone.utc);out["timestamp_utc"]=dt.isoformat()
            out["date_status"]="within_3_days" if close(dt.date().isoformat(),day) else "outside_3_days"
    except Exception as e:out.update(verification="rpc_unavailable_or_mismatch",error=str(e)[:300])
    return out
def main():
    a=argparse.ArgumentParser();a.add_argument("--previous",type=Path,required=True);args=a.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    d=json.loads(args.previous.read_text());rows={r["row"]:r for r in d["incidents"]}
    manual={x["row"]:x for x in json.loads(LEADS.read_text())["entries"]}
    prior_candidates={r["row"] for r in rows.values() if r["candidates"]}
    manual_ids={k for k,v in manual.items() if v.get("transactions") or v.get("addresses")}
    target=set(rows)-prior_candidates-manual_ids
    assert len(rows)==91 and len(prior_candidates)==20 and len(target)==66, (len(rows),len(prior_candidates),len(target))
    for r in rows.values():
        r["new_sources"]=[];r["new_candidates"]=[];r["manual_lead"]=manual.get(r["row"])
        for t in manual.get(r["row"],{}).get("transactions",[]):
            r["candidates"].append({"chain":t["chain"],"transaction_id":t["hash"],"source":manual[r["row"]]["source_urls"][0],"grade":"prior_manual_source_candidate"})
    index_log=[];queue={}
    for u in INDEXES:
        p,log=fetch(u);index_log.append(log)
        if not p:continue
        for href,label in p.links:
            v=urljoin(u,href);vp=urlparse(v)
            if vp.hostname not in ("dn.institute","blockmetric.io"):continue
            if not re.search(r"/(?:research/cyberattacks/incidents/[^/]+|security/incidents/\d+)",vp.path):continue
            for k in target:
                if index_matches(rows[k],v,label):queue.setdefault(v,set()).add(k)
    for k,us in DIRECT.items():
        if k in target:
            for u in us:queue.setdefault(u,set()).add(k)
    fetched=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        fs={pool.submit(fetch,u):u for u in queue}
        for f in as_completed(fs):
            u=fs[f];p,log=f.result();fetched.append(log)
            for k in queue[u]:
                r=rows[k];r["new_sources"].append(log)
                if not p:continue
                for href,label in p.links:
                    t=txlink(urljoin(u,href))
                    if t:r["new_candidates"].append({**t,"source":u,"grade":"incident_page_link_candidate"})
                # Blockmetric exposes a dedicated on-chain transactions section.
                if urlparse(u).hostname=="blockmetric.io":
                    raw=" ".join(p.parts)
                    m=re.search(r"On-chain transactions(.*?)Sources",raw,re.I|re.S)
                    if m:
                        for name,h in re.findall(r"(Ethereum|Arbitrum|BNB Chain|BSC|Polygon|Optimism|Base|Avalanche|Solana|Bitcoin|Tron)\s+((?:0x)?[a-fA-F0-9]{64}|[1-9A-HJ-NP-Za-km-z]{80,90})",m[1]):
                            r["new_candidates"].append({"chain":chain(name),"transaction_id":h,"source":u,"grade":"incident_page_transaction_field"})
    all_tasks=[];new_rows=set()
    for k,r in rows.items():
        unique={}
        for t in r["candidates"]+r["new_candidates"]:
            h=t["transaction_id"];c=chain(t["chain"])
            if not h:continue
            key=(c,h.lower() if c in CHAINS or c in ("bitcoin","tron") else h)
            if key not in unique:unique[key]={**t,"chain":c,"sources":[]}
            for u in (t.get("sources") or [t.get("source")]):
                if u and u not in unique[key]["sources"]:unique[key]["sources"].append(u)
        r["candidates"]=list(unique.values())
        if k in target and unique:new_rows.add(k)
        r["validation"]=[]
        for t in r["candidates"]:all_tasks.append((k,t))
    with ThreadPoolExecutor(max_workers=8) as pool:
        fs={pool.submit(verify,t,rows[k]["catalog_date"]):k for k,t in all_tasks}
        for f in as_completed(fs):
            k=fs[f];rows[k]["validation"].append(f.result())
    counts=Counter();by_year={};status=Counter()
    for k,r in rows.items():
        confirmed=[t for t in r["validation"] if t["verification"] in ("confirmed_successful_receipt","confirmed_transaction")]
        near=[t for t in confirmed if t["date_status"]=="within_3_days"]
        for t in r["validation"]:status[t["verification"]]+=1
        for c in (counts,by_year.setdefault(str(r["year"]),Counter())):
            c["rows"]+=1;c["original_residual"]+=int(k in target);c["new_residual_rows_with_tx_candidates"]+=int(k in new_rows)
            c["rows_with_candidates"]+=int(bool(r["candidates"]));c["candidate_transactions"]+=len(r["candidates"])
            c["rows_with_confirmed_transactions"]+=int(bool(confirmed));c["confirmed_transactions"]+=len(confirmed)
            c["rows_with_confirmed_near_date"]+=int(bool(near));c["confirmed_near_date"]+=len(near)
            c["residual_rows_without_new_tx_candidates"]+=int(k in target and k not in new_rows)
        r["validation"].sort(key=lambda t:(t["chain"],t["transaction_id"]))
    report={"summary":dict(counts),"by_year":by_year,"validation_status":dict(status),"index_fetches":index_log,"page_fetches":fetched,
            "incidents":list(rows.values()),"notes":["Source links are candidates, not verified theft anchors.","Date proximity does not prove economic attribution.","Original address-only leads retained separately."]}
    (OUT/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:report[k] for k in ("summary","by_year","validation_status")},indent=2))
    print("NEW_ROWS "+json.dumps([{"row":k,"name":rows[k]["name"],"candidates":len(rows[k]["candidates"])} for k in sorted(new_rows)]))
    print("FETCH_STATUS "+json.dumps(dict(Counter(x["status"] for x in fetched))))
if __name__=="__main__":main()
