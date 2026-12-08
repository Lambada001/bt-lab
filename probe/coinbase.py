# Coinbase: час начала торгов новых монет с 2024 года
import json, urllib.request, time, pandas as pd
def J(u):
    for k in range(4):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'bt'}),timeout=60).read())
        except Exception: time.sleep(2*(k+1))
    return None
P=J('https://api.exchange.coinbase.com/products')
bases=sorted({p['base_currency'] for p in P if p['quote_currency'] in ('USD','USDC','USDT')})
rows=[]; T0=int(pd.Timestamp('2024-01-01').timestamp())
for b in bases:
    pid=f'{b}-USD' if any(p['id']==f'{b}-USD' for p in P) else next(p['id'] for p in P if p['base_currency']==b)
    first=None; st=T0
    while st<time.time():
        en=min(st+300*86400,int(time.time()))
        j=J(f'https://api.exchange.coinbase.com/products/{pid}/candles?granularity=86400&start={st}&end={en}'); time.sleep(0.3)
        if j:
            first=min(x[0] for x in j); break
        st=en
    if first is None or first<=T0+86400: continue   # торговалась до 2024
    h=J(f'https://api.exchange.coinbase.com/products/{pid}/candles?granularity=3600&start={first}&end={first+86400}'); time.sleep(0.3)
    fh=min(x[0] for x in h) if h else first
    rows.append((b,pid,fh)); print(b,pid,pd.Timestamp(fh,unit='s'))
pd.DataFrame(rows,columns=['coin','pid','t']).to_csv('coinbase_listings.csv',index=False)
