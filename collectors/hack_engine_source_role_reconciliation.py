"""Finite source reconciliation for existing receipt-linked role records.

Checks archived narrative references and the already-recorded public source
URLs. An identifier match is not a role decision. No new transaction discovery,
wallet searches or expansion of the observation window.
"""
import argparse,json,re,hashlib,html,ipaddress,socket
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
from urllib.request import Request,urlopen,HTTPRedirectHandler,build_opener
from collectors.hack_engine import connect,encode,dump,digest
from collectors.hack_priority_queue import classify_queue
from collectors.hack_seed_inventory import R

TARGET="source_link_requires_event_reconciliation"
URL=re.compile(r'https://[^\s<>"\'\]\[)]+')
EXPLORERS=("etherscan.io","bscscan.com","polygonscan.com","arbiscan.io","optimistic.etherscan.io","basescan.org","solscan.io","solana.fm","explorer.solana.com","tronscan.org","blockchair.com","suiscan.xyz","suivision.xyz","snowtrace.io","ftmscan.com","blastscan.io","blockscout.com","mempool.space","blockstream.info")
PUBLIC_SUFFIXES=("medium.com","certik.com","blocksec.com","slowmist.com","slowmist.medium.com","beosin.com","halborn.com","rekt.news","chainalysis.com","elliptic.co","theblock.co","theblockcrypto.com","coindesk.com","cointelegraph.com","github.com","raw.githubusercontent.com","dn.institute","merkle.science","merklescience.com","quillhash.com","quillaudits.com","cryptoslate.com","peckshield.medium.com","therecord.media","immunefi.com","x.com","twitter.com","medium.com","notion.site")
SKIP_DIRS={"batch-input","catalog-crosscheck","final-audit","route-audit-dec07"}
MAX_BYTES=2500000
def table(c,name):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone():return []
    return list(c.execute("SELECT * FROM "+name))
def urls(v):
    out=set()
    def rec(x):
        if isinstance(x,str):
            for u in URL.findall(x):
                u=html.unescape(u).rstrip(".,;:")
                if len(u)<=1200:out.add(u)
        elif isinstance(x,dict):
            for k,val in x.items():
                if k not in {"prior_payload","raw","result","provider","providers","receipt_refs","transaction_refs","evidence_sha256"}:rec(val)
        elif isinstance(x,list):
            for val in x:rec(val)
    rec(v);return sorted(out)
def hostkind(url):
    try:
        p=urlsplit(url);h=(p.hostname or "").lower()
        if p.scheme!="https" or p.username or p.password or p.port not in (None,443) or not h:return "unsupported"
        if any(h==s or h.endswith("."+s) for s in EXPLORERS):return "explorer_only"
        if any(h==s or h.endswith("."+s) for s in PUBLIC_SUFFIXES):return "public_report"
    except Exception:pass
    return "unreviewed_domain"
def safe_public(url):
    if hostkind(url)!="public_report":raise ValueError("not allowlisted public report host")
    p=urlsplit(url)
    for ai in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(ai[4][0]).is_global:raise ValueError("non-public resolved address")
class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        safe_public(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class Visible(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","noscript","svg","template"}:self.ignore+=1
        if self.ignore:return
        if tag in {"p","li","div","h1","h2","h3","br","td","tr","section","article"}:self.parts.append("\n")
        if tag=="a":
            for k,v in attrs:
                if k=="href" and v:self.parts.append(" "+v+" ")
    def handle_endtag(self,tag):
        if tag in {"script","style","noscript","svg","template"} and self.ignore:self.ignore-=1
        if not self.ignore and tag in {"p","li","div","h1","h2","h3","tr"}:self.parts.append("\n")
    def handle_data(self,s):
        if not self.ignore:self.parts.append(s)
def fetch(u):
    result={"url":u,"status":"unavailable"}
    try:
        safe_public(u)
        with build_opener(SafeRedirect()).open(Request(u,headers={"User-Agent":"Mozilla/5.0 historical-research evidence verification","Accept":"text/html,text/plain,application/xhtml+xml"}),timeout=9) as r:
            raw=r.read(MAX_BYTES+1);ctype=r.headers.get_content_type();final=r.geturl()
            if len(raw)>MAX_BYTES:raise ValueError("source exceeds bounded download")
            if ctype not in {"text/html","text/plain","application/xhtml+xml","text/markdown"}:raise ValueError("unsupported response type: "+ctype)
            txt=raw.decode(r.headers.get_content_charset() or "utf-8","replace")
            if ctype in {"text/html","application/xhtml+xml"}:
                v=Visible();v.feed(txt);txt="".join(v.parts)
            txt=re.sub(r"[ \t\r]+"," ",txt)
            if len(txt.strip())<100:raise ValueError("insufficient readable content")
            result.update(status="retrieved",final_url=final,body_sha256=hashlib.sha256(raw).hexdigest(),text=txt)
    except Exception as e:result["reason"]=type(e).__name__+": "+str(e)[:180]
    return result
def locate(txt,h,chain):
    hay=txt.lower() if chain in {"ethereum","bsc","base","arbitrum","polygon","optimism","avalanche","fantom","blast","cronos","mantle","kaia","bitcoin","tron","cardano","stellar"} else txt
    needle=h.lower() if hay is not txt and hay==txt.lower() else h
    # For EVM normalize case explicitly; never use shortened hash matches.
    if chain in {"ethereum","bsc","base","arbitrum","polygon","optimism","avalanche","fantom","blast","cronos","mantle","kaia","bitcoin","tron","cardano","stellar"}:needle=h.lower()
    matches=list(re.finditer(re.escape(needle),hay))
    return [txt[max(0,m.start()-220):min(len(txt),m.end()+220)] for m in matches[:4]]
def category(s):
    s=s.lower()
    tags=[]
    for tag,words in {"initial_exploit":("exploit transaction","attack transaction","initial theft","initial exploit","unauthorized withdrawal"),"recovery":("returned","refund","recovered","recovery","white hat","whitehat"),"preparation":("preparation","test transaction","approval","setup"),"protective":("mitigation","freeze","frozen","rescue","protective")}.items():
        if any(w in s for w in words):tags.append(tag)
    return tags
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=connect(a.db,True);inc={r["row"]:r["name"] for r in table(c,"incident")}
    scope={(r["row"],r["chain"],r["hash"]):r["status"] for r in table(c,"research_time_scope")}
    selected=[];source_map=defaultdict(list)
    for t in table(c,"tx"):
        key=(t["row"],t["chain"],t["hash"])
        if t["status"] not in {"role_unresolved","source_role_only","conflicting_review"} or scope.get(key)=="definitely_after_72h":continue
        v=json.loads(t["payload"])
        if classify_queue(v)[0]!=TARGET:continue
        receipt=v.get("receipt") or {}
        us=urls({"source":receipt.get("source"),"reported_role":receipt.get("reported_role"),"evidence":v.get("evidence"),"additional_review":v.get("additional_review")})
        z={"row":t["row"],"name":inc[t["row"]],"chain":t["chain"],"hash":t["hash"],"prior_status":t["status"],"recorded_reported_role":receipt.get("reported_role"),"recorded_source_urls":us,"source_results":[],"archive_mentions":[]}
        selected.append(z)
        for u in us:
            if hostkind(u)=="public_report":source_map[u].append(z)
    assert len(selected)>0
    # Cross-check only pre-existing human-readable research documents, not
    # generated candidate manifests or tool dumps. These are secondary notes.
    paths=[]
    for f in R.rglob("*.md"):
        rel=f.relative_to(R)
        if any(part in SKIP_DIRS for part in rel.parts) or f.stat().st_size>MAX_BYTES:continue
        paths.append(f)
    for f in sorted(paths):
        txt=f.read_text(encoding="utf-8",errors="replace")
        for z in selected:
            snippets=locate(txt,z["hash"],z["chain"])
            if not snippets:continue
            z["archive_mentions"].append({"path":str(f.relative_to(R)),"document_sha256":digest(f.read_bytes()),"exact_identifier_mentions":len(snippets),"context":snippets,"qualification":"archived project narrative; not independent source"})
    # Deduplicate URL downloads. No new links discovered or followed from body.
    us=sorted(source_map);assert len(us)<=3*len(selected)
    with ThreadPoolExecutor(max_workers=8) as pool:fetched=list(pool.map(fetch,us))
    for v in fetched:
        for z in source_map[v["url"]]:
            q={k:val for k,val in v.items() if k!="text"}
            if v["status"]=="retrieved":
                sn=locate(v["text"],z["hash"],z["chain"]);q.update(exact_identifier_match=bool(sn),context=sn,context_tags=sorted({tag for s in sn for tag in category(s)}))
            z["source_results"].append(q)
    out=[]
    for z in selected:
        z["outcome"]="public_source_exact_identifier" if any(q.get("exact_identifier_match") for q in z["source_results"]) else "archived_note_exact_identifier" if z["archive_mentions"] else "public_report_retrieved_no_identifier" if any(q["status"]=="retrieved" for q in z["source_results"]) else "unavailable_or_no_eligible_report"
        z["qualification"]="Only exact-reference retrieval is audited. Context tags are review aids, not economic classifications. No change to original roles."
        out.append(z)
    cases=defaultdict(Counter)
    for z in out:cases[z["row"]][z["outcome"]]+=1
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    c.close();dump(a.out/"source-role-reconciliation.json",out);dump(a.out/"source-role-retrieval-log.json",[{k:v for k,v in q.items() if k!="text"} for q in fetched])
    summary={"target_records":len(out),"affected_cases":len(cases),"unique_report_urls":len(us),"archived_documents_screened":len(paths),"retrieval_results":dict(Counter(q["status"] for q in fetched)),"outcomes":dict(Counter(z["outcome"] for z in out)),"source_url_types":dict(Counter(hostkind(u) for z in out for u in z["recorded_source_urls"])),"new_roles":0}
    dump(a.out/"source-role-summary.json",summary)
    print("SOURCE_RECONCILIATION "+encode(summary))
    print("SOURCE_CASES "+encode([{"row":k,"name":inc[k],"records":sum(v.values()),"outcomes":dict(v)} for k,v in sorted(cases.items(),key=lambda x:(-sum(x[1].values()),x[0]))]))
    # Only compact, redacted context tags, not raw transactions, addresses or flows.
    print("SOURCE_REVIEW_CANDIDATES "+encode([{"row":z["row"],"name":z["name"],"report":q["url"],"context_tags":q["context_tags"]} for z in out for q in z["source_results"] if q.get("exact_identifier_match")][:30]))
if __name__=="__main__":main()
