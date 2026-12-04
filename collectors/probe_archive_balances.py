"""Read-only historical token balance availability probe, not a balance dataset.

Controls are actual event-index records from the October 2026 pilot artifact.
A returned number is NOT proof of archive support. For TRON, the two burn
controls should reconcile with receipt logs and before/after block balances.
"""
import json, time, re
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from Crypto.Hash import keccak

PROVIDERS={
 'tron':[
 ('dRPC','https://tron.drpc.org'),
 ('PublicNode','https://tron-evm-rpc.publicnode.com'),
 ('TronGrid','https://api.trongrid.io/jsonrpc')],
 'ethereum':[
 ('dRPC','https://eth.drpc.org'),
 ('PublicNode','https://ethereum-rpc.publicnode.com'),
 ('BlockReq','https://ethereum-rpc.blockreq.com/v1/rpc/public')]}
TRON='0xa614f803b6fd780986a42c78ec9c7f77e6ded13c'
USDC='0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
CASES=[
 {'name':'tron_burn_1','chain':'tron','token':TRON,'wallet':'0x8765dba0198ba233a2a0561fd1b0834f053b5416','block':86714086,'tx':'0x6432a0adf0cdcfc5ed0bee88009b6719a1fe1cb88df3ea571da8c77a5a734eea','expected_destroyed_raw':1500000000000},
 {'name':'tron_burn_2','chain':'tron','token':TRON,'wallet':'0xa48ac5a0c91b1c3c9a1f945a5dd312301fcebfa8','block':86714087,'tx':'0x8eee02c131dd52e16a8fcfab1eefaa002d4bc171208b5f068930b7d0e2fa671f','expected_destroyed_raw':1470464000000},
 {'name':'tron_freeze_1','chain':'tron','token':TRON,'wallet':'0xd6736112744d2464e16cdff361c4fbbe1b18417c','block':86714102,'tx':'0xfa56cfe73f28681c66027817f0670ec9d00e92cab174213875766d8319fd89b4'},
 {'name':'tron_freeze_2','chain':'tron','token':TRON,'wallet':'0xec68e6c6648d1cca8d8e2c8c11bed12cdddde21d','block':86714103,'tx':'0x41a35802b730d6a0da46548d78aee17857a216d69ad29cf5acd37243805ae76d'},
 {'name':'ethereum_usdc_freeze','chain':'ethereum','token':USDC,'wallet':'0x4201b231c210be0df0422b6812d1bd589f93368a','block':26302240,'tx':'0x81146ffe9e66776751f2d34bbd99825a96e8bde7a9c3fdd03acf86b19ab7052a'}]
def sig(text):
 h=keccak.new(digest_bits=256);h.update(text.encode());return '0x'+h.hexdigest()
def rpc(url,method,params):
 req=Request(url,data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'crypto-research-balance-probe/0.1'})
 try:
  with urlopen(req,timeout=10) as r: j=json.load(r)
  if 'error' in j:return {'error':j['error']}
  if j.get('result') is None:return {'error':'null response'}
  return {'result':j['result']}
 except Exception as e:return {'error':str(e)[:250]}
def uint(r):
 v=r.get('result')
 if isinstance(v,str) and re.fullmatch(r'0x[0-9a-fA-F]{64}',v):return int(v,16)
 return None
def log_matches(l,c):
 address=l.get('address','').lower();topics=l.get('topics',[])
 if address!=c['token'] or not topics:return False
 event='DestroyedBlackFunds(address,uint256)' if 'expected_destroyed_raw' in c else ('AddedBlackList(address)' if c['chain']=='tron' else 'Blacklisted(address)')
 if topics[0].lower()!=sig(event):return False
 data=l.get('data','')[2:]
 words=[t[2:] for t in topics[1:]]+[data[i:i+64] for i in range(0,len(data),64)]
 if not words or words[0].lower()!='0'*24+c['wallet'][2:]:return False
 return 'expected_destroyed_raw' not in c or (len(words)==2 and int(words[1],16)==c['expected_destroyed_raw'])
def main():
 out=Path('output/balance_probe');out.mkdir(parents=True,exist_ok=True)
 results=[]
 for chain,providers in PROVIDERS.items():
  for label,url in providers:
   identity=rpc(url,'eth_chainId',[])
   expected=728126428 if chain=='tron' else 1
   try: correct=int(identity.get('result','0'),16)==expected
   except (TypeError,ValueError): correct=False
   if not correct:
    row={'chain':chain,'provider':label,'status':'chain_identity_failed','response':identity}
    results.append(row);print(json.dumps(row),flush=True);continue
   for c in (x for x in CASES if x['chain']==chain):
    call={'to':c['token'],'data':'0x70a08231'+'0'*24+c['wallet'][2:]}
    rr=rpc(url,'eth_getTransactionReceipt',[c['tx']]);rec=rr.get('result')
    matched=False
    if isinstance(rec,dict):
     try:matched=int(rec['blockNumber'],16)==c['block'] and any(log_matches(l,c) for l in rec.get('logs',[]))
     except (TypeError,ValueError,KeyError):matched=False
    vals={};raw={}
    for tag,b in [('before',hex(c['block']-1)),('after',hex(c['block'])),('latest','latest')]:
     raw[tag]=rpc(url,'eth_call',[call,b]);vals[tag]=uint(raw[tag]);time.sleep(.4)
    row={'case':c,'provider':label,'receipt_matched':matched,'balances_raw':vals,'raw_responses':raw,'receipt_response':rr}
    if 'expected_destroyed_raw' in c:
     row['burn_control_match']=matched and vals['before']==c['expected_destroyed_raw'] and vals['after']==0
    results.append(row)
    print(json.dumps({k:v for k,v in row.items() if k!='receipt_response'}),flush=True)
    (out/'results.json').write_text(json.dumps(results,indent=2))
 (out/'results.json').write_text(json.dumps(results,indent=2))
 # Results may be partial; exit success only describes probe execution, not validated historical balances.
 print('PROBE_COMPLETE',len(results),flush=True)
if __name__=='__main__':main()
