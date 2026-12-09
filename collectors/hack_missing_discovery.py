"""Discovery-only pass for rows missing evidence, from public incident sources.
No exploit code is executed, no wallet ownership or theft timing is inferred.
"""
import csv, hashlib, io, ipaddress, json, re, socket, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, urljoin, unquote
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from collectors.hack_seed_inventory import build, read_csv, R, COHORT

OUT=Path("output/hack-missing-discovery")
ARCHIVES={
"chronicle":"https://codeload.github.com/DeFiHackLabs/DeFi-Hack-Chronicle/zip/refs/heads/main",
"zenodo":"https://zenodo.org/records/24147654/files/vuln-dataset-v3.3.zip?download=1",
"ack3":"https://zenodo.org/records/21906487/files/ack3-h1-2026-defi-incidents-v1.0.json?download=1",
"llama":"https://api.llama.fi/hacks"}
EXPLORERS={"etherscan.io":"ethereum","bscscan.com":"bsc","arbiscan.io":"arbitrum","polygonscan.com":"polygon","optimistic.etherscan.io":"optimism","basescan.org":"base","snowtrace.io":"avalanche","ftmscan.com":"fantom","blastscan.io":"blast","mantlescan.xyz":"mantle","cronoscan.com":"cronos","solscan.io":"solana","explorer.solana.com":"solana","tronscan.org":"tron","mempool.space":"bitcoin","blockstream.info":"bitcoin","blockchain.com":"bitcoin","suiscan.xyz":"sui","suivision.xyz":"sui","nearblocks.io":"near","stellar.expert":"stellar","aptoscan.com":"aptos","explorer.aptoslabs.com":"aptos"}
ALIASES={"ooki":{"bzx"},"creamlending":{"creamfinance","cream"},"binancebridge":{"bnbbridge","bnbchainbridge","bscbridge","bsc token hub"},"inversefinancefrontier":{"inversefinance"},"mangomarketsv3":{"mangomarkets"},"portal":{"wormhole"},"harmonybridge":{"horizonbridge","harmonyhorizon"},"abracadabraspell":{"abracadabra","abracadabramoney"},"corkv1":{"corkprotocol","cork"},"radiantv2":{"radiantcapital","radiant"},"resolvusr":{"resolv","resolvprotocol"},"drifttrade":{"drift","driftprotocol"},"kyberswapelastic":{"kyberswap"},"yearnfinance":{"yearn"},"value defi":{"valuedefi"},"pnetwork":{"pnetwork"}}
def norm(s): return re.sub(r"[^a-z0-9]","",str(s).lower())
def allowed(url):
    p=urlparse(url)
    if p.scheme not in ("http","https") or not p.hostname or p.username or p.password or p.port not in (None,80,443): raise ValueError("unsafe URL")
    for x in socket.getaddrinfo(p.hostname,p.port or 443,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(x[4][0]).is_global: raise ValueError("nonpublic address")
    return url
class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        allowed(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def get(url,limit=20_000_000,timeout=15):
    allowed(url)
    with build_opener(PublicRedirect()).open(Request(url,headers={"User-Agent":"Independent crypto incident research/1.0","Accept":"*/*"}),timeout=timeout) as r:
        b=r.read(limit+1)
        if len(b)>limit: raise ValueError("response size limit")
        return b,r.headers.get("Content-Type",""),r.geturl()
def urls(obj):
    if isinstance(obj,str): return re.findall(r'https?://[^\s<>"\x27]+',obj)
    if isinstance(obj,list): return [u for v in obj for u in urls(v)]
    if isinstance(obj,dict): return [u for v in obj.values() for u in urls(v)]
    return []
def parse_explorer(url):
    u=unquote(url).rstrip(").,;]"); p=urlparse(u); h=(p.hostname or "").lower().removeprefix("www.")
    chain=EXPLORERS.get(h)
    if not chain: return None
    path=p.path+"/"+p.fragment
    m=re.search(r"/(?:tx|transaction|transactions|transaction-info)/([A-Za-z0-9]+)(?:/|$)",path,re.I)
    if not m: return None
    tx=m.group(1)
    if chain in ("solana","sui"):
        valid=re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,100}",tx)
    elif chain in ("near",):
        valid=re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,64}",tx)
    else: valid=re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}",tx)
    if not valid:return None
    return {"chain":chain,"transaction_id":tx if chain in ("solana","sui","near") else tx.lower(),"explorer_url":u}
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.title="";self.in_title=False
    def handle_starttag(self,tag,attrs):
        if tag=="title":self.in_title=True
        if tag=="a":
            a=dict(attrs);u=a.get("href")
            if u:self.links.append(u)
    def handle_endtag(self,tag):
        if tag=="title":self.in_title=False
    def handle_data(self,d):
        if self.in_title:self.title+=d
def date_str(x):
    if isinstance(x,(int,float)):
        from datetime import datetime,timezone
        return datetime.fromtimestamp(x,timezone.utc).date().isoformat()
    m=re.search(r"20\d\d-\d\d-\d\d",str(x))
    return m.group(0) if m else None
def match(row,name,day):
    if not day:return False
    aliases={norm(row["name"])}|{norm(x) for x in ALIASES.get(norm(row["name"]),set())}
    if norm(name) not in aliases:return False
    try:return abs((date.fromisoformat(day)-date.fromisoformat(row["catalog_date"])).days)<=3
    except ValueError:return False
def crawl(url):
    direct=parse_explorer(url)
    if direct:return {"url":url,"status":"direct_explorer","links":[direct]}
    p=urlparse(url)
    if p.path.lower().endswith(".pdf") or p.hostname in ("x.com","twitter.com","www.x.com","www.twitter.com"):
        return {"url":url,"status":"manual_source_type","links":[]}
    try:
        b,ct,final=get(url,limit=2_500_000,timeout=10)
        if "html" not in ct.lower():return {"url":url,"status":"non_html","links":[]}
        parser=Links();parser.feed(b.decode("utf-8","replace"))
        links={}
        for href in parser.links:
            v=parse_explorer(urljoin(final,href))
            if v:links[(v["chain"],v["transaction_id"])]=v
        return {"url":url,"final_url":final,"title":parser.title[:300],"status":"read","sha256":hashlib.sha256(b).hexdigest(),"links":list(links.values())}
    except Exception as e:return {"url":url,"status":"failed","error":str(e)[:300],"links":[]}
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[r for r in build()["incidents"] if r["status"]=="missing"]
    byid={r["row"]:r for r in rows}
    result={r["row"]:{**r,"source_urls":[],"matches":[],"candidates":[]} for r in rows}
    provenance={}; records=[]
    for key,url in ARCHIVES.items():
        try:
            b,ct,final=get(url);provenance[key]={"url":url,"sha256":hashlib.sha256(b).hexdigest(),"status":"read"}
            if key=="zenodo":
                for field in ("attack_transaction_hash","attack_transaction_hashes","attack_transactions","attack_tx","attack_txs","tx_hash","tx_hashes","transaction_hash","transaction_hashes","transactions","exploit_tx","exploit_txs"):
                    value=d.get(field)
                    for t in value if isinstance(value,list) else [value]:
                        if not t:continue
                        h=t.get("hash") or t.get("tx_hash") or t.get("transaction_hash") if isinstance(t,dict) else t
                        ch=(t.get("chain") or t.get("network")) if isinstance(t,dict) else None
                        ch=ch or d.get("chain") or d.get("network") or d.get("chains") or d.get("blockchain")
                        if isinstance(ch,list):ch=ch[0] if len(ch)==1 else None
                        if isinstance(h,str) and isinstance(ch,str) and re.fullmatch(r"0x[0-9a-fA-F]{64}",h):
                            entry["candidates"].append({"chain":ch,"transaction_id":h.lower(),"source":source,"grade":"dataset_metadata_match"})
            if key=="chronicle":
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    for f in z.namelist():
                        if "/public/data/hacks/" not in f or not f.endswith(".json"):continue
                        try:
                            d=json.loads(z.read(f));m=re.search(r"(20\d{6})-",f.rsplit("/",1)[-1]);day=f"{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}" if m else None
                            records.append((key,d.get("protocol"),day,d,"https://github.com/DeFiHackLabs/DeFi-Hack-Chronicle/blob/main/"+f.split("/",1)[1]))
                        except (ValueError,KeyError,AttributeError):continue
            elif key=="zenodo":
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    provenance[key]["members"]=[f for f in z.namelist() if f.endswith((".csv",".json",".jsonl"))][:80]
                    for f in z.namelist():
                        if not f.endswith((".csv","/incidents.jsonl")) or "incident" not in f.lower():continue
                        try:
                            raw=z.read(f).decode("utf-8-sig")
                            rr=[json.loads(line) for line in raw.splitlines() if line.strip()] if f.endswith(".jsonl") else list(csv.DictReader(io.StringIO(raw)))
                            if not rr:continue
                            provenance[key].setdefault("schemas",{})[f]=list(rr[0])
                            provenance[key].setdefault("record_counts",{})[f]=len(rr)
                            for d in rr:
                                name=next((d.get(k) for k in ("protocol","protocol_name","project","project_name","name","incident_name","target","title") if d.get(k)),None)
                                day=next((date_str(d.get(k)) for k in ("date","incident_date","attack_date","occurrence_date","hack_date","exploit_date","timestamp") if date_str(d.get(k))),None)
                                if name and day:records.append((key,name,day,d,url+"#"+f))
                        except (ValueError,UnicodeError):continue
            else:
                d=json.loads(b);rr=d.get("incidents",[]) if isinstance(d,dict) else d
                for x in rr:
                    records.append((key,x.get("protocol") or x.get("name"),date_str(x.get("hack_date") or x.get("date")),x,url))
        except Exception as e:provenance[key]={"url":url,"status":"failed","error":str(e)[:300]}
    for r in rows:
        entry=result[r["row"]]
        for key,name,day,d,source in records:
            if not match(r,name,day):continue
            entry["matches"].append({"dataset":key,"name":name,"date":day,"source":source})
            for u in urls(d):
                entry["source_urls"].append(u)
                v=parse_explorer(u)
                if v:entry["candidates"].append({**v,"source":source,"grade":"dataset_metadata_match"})
            # Only designated transaction fields from structured records; no
            # parsing of exploit instructions or arbitrary 32-byte values.
            if key=="chronicle":
                for t in d.get("transactions",[]) or []:
                    if not isinstance(t,dict):continue
                    h=t.get("hash") or t.get("txHash") or t.get("transactionHash") or t.get("signature")
                    ch=t.get("chain") or t.get("blockchain")
                    if not ch and len(d.get("blockchain",[]))==1:ch=d["blockchain"][0]
                    if h and ch and isinstance(h,str) and re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}|[1-9A-HJ-NP-Za-km-z]{32,100}",h):
                        entry["candidates"].append({"chain":ch,"transaction_id":h,"source":source,"grade":"dataset_metadata_match"})
    # Source links already attached to exact cohort rows by prior researchers.
    for p in [COHORT]+list((R/"synthesis-dec07").glob("*source-screen.csv"))+list((R/"synthesis-dec07").glob("*scope-audit.csv"))+list((R/"synthesis-dec07").glob("decisions-20*.csv")):
        for x in read_csv(p):
            k=x.get("row") or x.get("snapshot_row")
            if k not in result:continue
            for col in ("source","broad_source","catalog_source","supplemental_source","search_lead_1","search_lead_2"):
                result[k]["source_urls"].extend(urls(x.get(col,"")))
    queue={}
    for k,e in result.items():
        e["source_urls"]=list(dict.fromkeys(u.rstrip(").,;]") for u in e["source_urls"] if u.startswith("http")))
        for u in e["source_urls"][:8]:queue.setdefault(u,[]).append(k)
    fetched={}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures={pool.submit(crawl,u):u for u in queue}
        for future in as_completed(futures):
            u=futures[future]
            try:fetched[u]=future.result()
            except Exception as e:fetched[u]={"url":u,"status":"failed","error":str(e),"links":[]}
            for k in queue[u]:
                for v in fetched[u]["links"]:result[k]["candidates"].append({**v,"source":u,"grade":"source_link_candidate"})
    from collections import Counter
    summary=Counter();by_year={}
    for e in result.values():
        unique={}
        for t in e["candidates"]:
            k=(str(t["chain"]).lower(),t["transaction_id"])
            if k not in unique:unique[k]={**t,"sources":[]}
            if t["source"] not in unique[k]["sources"]:unique[k]["sources"].append(t["source"])
        e["candidates"]=list(unique.values())
        for c in (summary,by_year.setdefault(e["year"],Counter())):
            c["target_rows"]+=1;c["rows_with_new_candidates"]+=int(bool(unique));c["candidate_transactions"]+=len(unique);c["rows_with_source_urls"]+=int(bool(e["source_urls"]));c["rows_with_catalog_match"]+=int(bool(e["matches"]));c["remaining_without_candidates"]+=int(not unique)
    manifest={"summary":summary,"by_year":by_year,"source_fetch_status":Counter(x["status"] for x in fetched.values()),"datasets":provenance,"incidents":list(result.values()),"fetches":list(fetched.values()),"warning":"Candidates require independent economic-role validation; no candidate is a verified theft anchor."}
    (OUT/"discovery.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    with (OUT/"queue.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["row","year","name","candidates","source_urls","catalog_matches","status"])
        for e in result.values():w.writerow([e["row"],e["year"],e["name"],len(e["candidates"]),len(e["source_urls"]),len(e["matches"]),"candidate" if e["candidates"] else "missing"])
    print(json.dumps({k:manifest[k] for k in ("summary","by_year","source_fetch_status","datasets")},indent=2))
    print("MISSING_QUEUE "+json.dumps([{"row":e["row"],"year":e["year"],"name":e["name"],"date":e["catalog_date"],"chains":e["catalog_chains"]} for e in result.values() if not e["candidates"]],ensure_ascii=False))
    print("CANDIDATE_ROWS "+json.dumps([{"row":e["row"],"year":e["year"],"name":e["name"],"count":len(e["candidates"])} for e in result.values() if e["candidates"]],ensure_ascii=False))
if __name__=="__main__":main()
