import json, urllib.request, time, pandas as pd
def J(u, data=None):
    for k in range(4):
        try:
            r=urllib.request.Request(u,headers={'User-Agent':'bt','Content-Type':'application/json'},data=data); return json.loads(urllib.request.urlopen(r,timeout=60).read())
        except Exception as e: print('retry',u,e); time.sleep(3)
# стейблкоины (все), дневные
d=J('https://stablecoins.llama.fi/stablecoincharts/all'); pd.DataFrame([{'t':int(x['date']),'usd':x['totalCirculatingUSD'].get('peggedUSD')} for x in d]).to_csv('stable.csv',index=False)
# DVOL BTC/ETH дневной
for cur in ('BTC','ETH'):
    rows=[]; end=int(time.time()*1000)
    while True:
        j=J(f'https://www.deribit.com/api/v2/public/get_volatility_index_data?currency={cur}&start_timestamp=1609459200000&end_timestamp={end}&resolution=3600')
        L=j['result']['data']
        if not L: break
        rows+=L; end=min(x[0] for x in L)-1
        if len(L)<10: break
    pd.DataFrame(rows,columns=['t','o','h','l','c']).drop_duplicates('t').sort_values('t').to_csv(f'dvol_{cur}.csv',index=False); print(cur,len(rows))
# страх и жадность
j=J('https://api.alternative.me/fng/?limit=0'); pd.DataFrame([{'t':int(x['timestamp']),'fng':int(x['value'])} for x in j['data']]).to_csv('fng.csv',index=False)
# Coinbase BTC-USD часовые с 2021 (премия к Binance)
rows=[]; end=int(time.time())
while end>1609459200:
    st=end-300*3600; j=J(f'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start={st}&end={end}')
    if not j: break
    rows+=j; end=st; time.sleep(0.35)
pd.DataFrame(rows,columns=['t','l','h','o','c','v']).drop_duplicates('t').sort_values('t').to_csv('coinbase_btc_1h.csv',index=False); print('coinbase',len(rows))
