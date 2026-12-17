import sys, json, os, time, subprocess, urllib.request, io
import pandas as pd
mode=sys.argv[1]
def get(u,tries=5):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=60).read()
        except Exception as e:
            print('retry',u,e,flush=True); time.sleep(3+i*5)
    raise RuntimeError(u)
if mode=='bybit':
    out=[]; cur=''
    while True:
        j=json.loads(get('https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000'+(f'&cursor={cur}' if cur else '')))
        out+=j['result']['list']; cur=j['result'].get('nextPageCursor')
        if not cur: break
    json.dump(out,open('tradfi-bybit-instruments.json','w'))
    keys=set()
    for x in out: keys|=set(x.keys())
    print(len(out),sorted(keys))
    from collections import Counter
    print(Counter(x.get('symbolType') for x in out), Counter(x.get('contractType') for x in out))
    tf=[x for x in out if x.get('symbolType') not in (None,'','innovation','adventure')]
    print('non-crypto?',[x['symbol'] for x in tf][:300])
    # tickers too (24h turnover)
    t=json.loads(get('https://api.bybit.com/v5/market/tickers?category=linear'))['result']['list']
    json.dump(t,open('tradfi-bybit-tickers.json','w'))
elif mode=='duka':
    inst=sys.argv[2]; y0=int(sys.argv[3]); y1=int(sys.argv[4])
    for y in range(y0,y1+1):
        f=f'tradfi-duka-{inst}-{y}.csv'
        to=f'{y+1}-01-01' if y<2026 else '2026-12-16'
        r=subprocess.run(['npx','-y','dukascopy-node@1','-i',inst,'-from',f'{y}-01-01','-to',to,'-t','m1','-f','csv','-v','-dir','.','-fn',f[:-4],'-bs','15','-bp','200','-r','3'],capture_output=True,text=True)
        print(inst,y,r.returncode,r.stdout[-300:],r.stderr[-300:],flush=True)
        if os.path.exists(f) and os.path.getsize(f)>100:
            d=pd.read_csv(f); d.to_parquet(f[:-4]+'.parquet'); os.remove(f); print(inst,y,len(d),flush=True)
elif mode=='stocks':
    import yfinance as yf
    sp=pd.read_csv(io.BytesIO(get('https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv')))
    tick=sorted(set(sp.Symbol.str.replace('.','-')))
    extra=['QQQ','SPY','IWM','EWJ','EWY','GLD','SLV','USO','TLT','COIN','MSTR','HOOD','PLTR','ARM','SMCI','MARA','RIOT','CRCL','TSM','BABA','NIO','SHOP','UBER','RDDT','SNOW','RIVN','LCID','SOFI','AFRM','UPST','GME','AMC','RBLX','DKNG','CVNA','IONQ','RGTI','QBTS','OKLO','SMR','HIMS','APP','NBIS','CRWV','CIFR','IREN','BMNR','SBET','GLXY','ETHA','IBIT']
    tick=sorted(set(tick+extra)); print(len(tick),flush=True)
    for i in range(0,len(tick),50):
        d=yf.download(tick[i:i+50],start='1998-01-01',end='2026-12-17',auto_adjust=True,progress=False,group_by='ticker',threads=True)
        d=d.stack(level=0,future_stack=True).rename_axis(['date','sym']).reset_index()
        d.to_parquet(f'tradfi-stocks-d-{i:04d}.parquet'); print(i,len(d),flush=True)
    # intraday 1h last 730d
    for i in range(0,len(tick),50):
        try:
            d=yf.download(tick[i:i+50],period='730d',interval='1h',auto_adjust=True,progress=False,group_by='ticker',threads=True)
            d=d.stack(level=0,future_stack=True).rename_axis(['dt','sym']).reset_index(); d.to_parquet(f'tradfi-stocks-h-{i:04d}.parquet'); print('h',i,len(d),flush=True)
        except Exception as e: print('h fail',i,e)
