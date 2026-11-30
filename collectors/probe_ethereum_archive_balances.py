"""Historical balance accessibility probe, not exact verified population balances."""
import json,sys,time
from pathlib import Path
from urllib.request import Request,urlopen
from stablecoin_freezes import CONTRACTS,topic,decode,dump
OUT=Path('output/archive_balance')
CASES=[
('USDT',11132996,'0x60bd000b619e7ac467f9581a991d69338db18dba','0x16122aba7cd03c8e867ccf28276cd5edfe1e77625016242425ebe6aff9309a74',220,'AddedBlackList(address)',None),
('USDT',18715950,'0x5198029e2f40c6893232316b25a5aa0fe9492ee3','0x5e5905353630b7020cf480ec68b8092990b7b2e4efde8834a253afc12a460ce4',34,'AddedBlackList(address)',None),
('USDT',25440370,'0x0cd83b38c4e407dfa24d7dc15ecf835c5932c0c2','0x8a732e313f2154fc3ce7631549545c6ca53ada2f20ad0c6452845775d34e618a',721,'AddedBlackList(address)',None),
('USDC',10274701,'0xaa05f7c7eb9af63d6cc03c36c4f4ef6c37431ee0','0x15cbde1b9bf285db50e22eeff1a7d04ea267dd94726df8ecabdb4cb6c2b590cb',78,'Blacklisted(address)',None),
('USDC',18574066,'0x9078b13962fbc7d93f624ab9395d60ff332a9af9','0x7a6978f653da9b1ed85c16909e7dca1123a0d397a0cf09963ab4a1c53f2e74b5',25,'Blacklisted(address)',None),
('USDC',25438776,'0x2277d63319a5d529c0ffecf1d4d93343713d9802','0x50e6c5bb1209b5f4837e8d0d1eb24c282e4df7e72fdce89a7019a9dae0b53073',152,'Blacklisted(address)',None),
('USDT',10542965,'0x07aff5c0cc27473c3e4ac359e7a2372d85d556e2','0xa146027b96ef3cd810c6d691c25ca8985a5231899b21cf376613f00704d959ad',181,'DestroyedBlackFunds(address,uint256)',24188305633),
('USDT',18820969,'0x691169914a13465bd9528292f8fbdd0301354941','0x9ea834084ab27151e71a15681c98709a1f100fd57cf87ff5d4108ed3015b1a47',88,'DestroyedBlackFunds(address,uint256)',4117000000000),
('USDT',24572748,'0x94abfaa558e3bef6d1336474e815f2635c852559','0x1fd8b5ff54dd339b84d0225745fc3272b18acffcb9e3e54805c5b6c6be3df7de',836,'DestroyedBlackFunds(address,uint256)',1100744348106)]
PROVIDERS={'tenderly':'https://gateway.tenderly.co/public/mainnet','drpc':'https://eth.drpc.org'}
def rpc(url,method,params):
 req=Request(url,data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research/1.0'})
 with urlopen(req,timeout=20) as r:j=json.load(r)
 if j.get('error') or j.get('result') is None:raise RuntimeError(str(j.get('error','null result'))[:200])
 time.sleep(.2);return j['result']
def balance(url,address,w,tag):
 v=rpc(url,'eth_call',[{'to':address,'data':'0x70a08231'+'0'*24+w[2:]},tag])
 if not isinstance(v,str) or len(v)!=66:raise ValueError('unexpected balanceOf result')
 return int(v,16)
def main():
 OUT.mkdir(parents=True,exist_ok=True);out=[]
 for token,b,w,tx,idx,sig,anchor in CASES:
  addr=next(a for c,t,a in CONTRACTS if c=='ethereum' and t==token)
  row={'token':token,'block':b,'wallet':w,'tx':tx,'index':idx,'event':sig,'destruction_anchor':anchor,'providers':{}}
  for name,url in PROVIDERS.items():
   item={}
   try:
    if int(rpc(url,'eth_chainId',[]),16)!=1:raise ValueError('wrong chain')
    rec=rpc(url,'eth_getTransactionReceipt',[tx]);dump(OUT/name/(tx+'.json'),rec)
    hits=[l for l in rec['logs'] if int(l['logIndex'],16)==idx and l['address'].lower()==addr and l['topics'][0].lower()==topic(sig)]
    if len(hits)!=1 or rec['transactionHash'].lower()!=tx or int(rec['blockNumber'],16)!=b or int(rec['status'],16)!=1 or decode(hits[0],sig)!=(w,anchor):raise ValueError('receipt mismatch')
    item['receipt_verified']=True
    for label,tag in [('prior',hex(b-1)),('post',hex(b)),('latest','latest')]:
     try:item[label]=balance(url,addr,w,tag)
     except Exception as e:item[label+'_error']=str(e)[:160]
    if 'prior' in item and 'post' in item:
     item['historical_queries_returned']=True
     if anchor is not None:item['burn_anchor_matches_prior_and_zero_post']=item['prior']==anchor and item['post']==0
    # Entire token log block for boundary review, including non-transfer event types.
    try:
     logs=rpc(url,'eth_getLogs',[{'address':addr,'fromBlock':hex(b),'toBlock':hex(b)}])
     dump(OUT/name/f'block-{b}-{token}-logs.json',logs)
     if not isinstance(logs,list) or len(logs)>=1000:raise ValueError('invalid or possibly capped block logs')
     item['block_token_logs']=len(logs)
     item['other_logs_with_wallet_word']=sum(int(l['logIndex'],16)!=idx and ('0'*24+w[2:]) in (''.join(l.get('topics',[]))+l.get('data','')).lower() for l in logs)
    except Exception as e:item['block_logs_error']=str(e)[:160]
   except Exception as e:item['error']=str(e)[:200]
   row['providers'][name]=item
  a,c=(row['providers'][k] for k in ('tenderly','drpc'))
  row['two_provider_prior_post_match']=all(k in a and k in c and a[k]==c[k] for k in ('prior','post'))
  out.append(row);dump(OUT/'results.json',out);print('ARCHIVE_CASE',json.dumps(row),flush=True)
 print('ARCHIVE_SUMMARY',json.dumps({'cases':len(out),'both_prior_post_match':sum(r['two_provider_prior_post_match'] for r in out),'by_provider':{p:{'historical_queries_returned':sum(bool(r['providers'][p].get('historical_queries_returned')) for r in out),'burn_anchor_matches':sum(bool(r['providers'][p].get('burn_anchor_matches_prior_and_zero_post')) for r in out)} for p in PROVIDERS}}),flush=True)
 return 0
if __name__=='__main__':sys.exit(main())
