import urllib.request,json,concurrent.futures
import sys
start = 1717128769
cache = {}
def get(s):
 if s in cache:return cache[s]
 u='https://mempool.space/api/tx/'+s
 a={'source':u}
 try:
  with urllib.request.urlopen(u,timeout=8) as r:a.update(response=json.load(r),retry_after=r.headers.get('Retry-After'))
 except OSError as e:a.update(error=str(e),retry_after=getattr(e,'headers',{}).get('Retry-After'))
 cache[s]=a
 return a
h='975ec405ac9dc9fa5ab8009d94d6a1fe31dff8a8127ea90d023104e52754e4d7'
q=[(h,0,450290000000)]; nodes=[]; accounted=0
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
 for depth in range(20):
  if not q:break
  hashes=list(dict.fromkeys(h for h,_,_ in q))
  list(pool.map(get,[h+'/outspends' for h in hashes]))
  nn=[]
  for h,i,v in q:
   z=cache.get(h+'/outspends',{}).get('response')
   if z is None or i>=len(z): nodes.append([h,i,v,'index_unavailable']);continue
   s=z[i]; t=s.get('status',{}).get('block_time')
   if not s.get('spent') or t is None or t>start+259200:nodes.append([h,i,v,'no_confirmed_spend_in_window',t]);continue
   nn.append((h,i,v,s['txid'],t))
  list(pool.map(get,list(dict.fromkeys(x[3] for x in nn))))
  q=[]
  for h,i,v,n,t in nn:
   a=cache[n].get('response')
   if not a or len(a['vin'])!=1 or (a['vin'][0]['txid'],a['vin'][0]['vout'])!=(h,i):
    nodes.append([h,i,v,'unavailable_or_mixed_inputs',n,t]);continue
   assert v==sum(o['value'] for o in a['vout'])+a['fee']
   accounted+=a['fee'];q.extend((n,i,o['value']) for i,o in enumerate(a['vout']) if o['value'])
 nodes.extend([h,i,v,'depth_limit'] for h,i,v in q)
assert sum(x[2] for x in nodes)+accounted==450290000000
print('fees',accounted,'terminal',len(nodes),'api',len(cache))
print([(x[2],x[3]) for x in nodes])
json.dump({'anchor':h,'terminal':nodes,'fees_sats':accounted,'records':list(cache.values())},open(sys.argv[1], 'w'))
