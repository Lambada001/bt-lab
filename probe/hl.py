# Hyperliquid: лидерборд, сделки топ-трейдеров (до 10000 последних), часовые свечи и фандинг по монетам
import json, urllib.request, time, pandas as pd, concurrent.futures as cf
def P(body):
    for k in range(5):
        try:
            r=urllib.request.Request('https://api.hyperliquid.xyz/info',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
            return json.loads(urllib.request.urlopen(r,timeout=60).read())
        except Exception as e: time.sleep(2*(k+1))
    return None
lb=json.loads(urllib.request.urlopen('https://stats-data.hyperliquid.xyz/Mainnet/leaderboard',timeout=120).read())['leaderboardRows']
rows=[]
for x in lb:
    w={p[0]:p[1] for p in x['windowPerformances']}
    rows.append({'addr':x['ethAddress'],'av':float(x['accountValue']),'pnl_all':float(w['allTime']['pnl']),'pnl_month':float(w['month']['pnl']),'vlm_month':float(w['month']['vlm']),'roi_all':float(w['allTime']['roi'])})
L=pd.DataFrame(rows); L.to_csv('hl_leaderboard.csv',index=False); print('лидерборд',len(L))
# выборка: топ-150 по прибыли за всё время (счёт ≥ 100k, активные за месяц) + 150 худших (для сравнения)
act=L[(L.vlm_month>1e5)&(L.av>=1e5)]
top=act.sort_values('pnl_all',ascending=False).head(150); bot=act.sort_values('pnl_all').head(150)
sel=pd.concat([top.assign(grp='top'),bot.assign(grp='bottom')])
def fills(a):
    out=[]; end=int(time.time()*1000)
    for _ in range(6):
        j=P({'type':'userFillsByTime','user':a,'startTime':end-200*86400*1000,'endTime':end})
        if not j: break
        out+=j
        if len(j)<2000: break
        end=min(f['time'] for f in j)-1
    return [{'addr':a,'t':f['time'],'coin':f['coin'],'px':float(f['px']),'sz':float(f['sz']),'side':f['side'],'dir':f.get('dir',''),'pnl':float(f.get('closedPnl',0)),'fee':float(f.get('fee',0))} for f in out]
allf=[]
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(fills,sel.addr): allf+=r
F=pd.DataFrame(allf).merge(sel[['addr','grp']],on='addr'); F.to_parquet('hl_fills.parquet',index=False); print('сделок',len(F))
meta=P({'type':'meta'}); coins=[u['name'] for u in meta['universe']]
C=[];FU=[]
now=int(time.time()*1000)
def cand(c):
    j=P({'type':'candleSnapshot','req':{'coin':c,'interval':'1h','startTime':now-210*86400*1000,'endTime':now}}) or []
    f=[]; st=now-210*86400*1000
    for _ in range(10):
        q=P({'type':'fundingHistory','coin':c,'startTime':st})
        if not q: break
        f+=q; st=q[-1]['time']+1
        if len(q)<500: break
    return [(c,x['t'],float(x['o']),float(x['h']),float(x['l']),float(x['c']),float(x['v'])) for x in j],[(c,x['time'],float(x['fundingRate'])) for x in f]
with cf.ThreadPoolExecutor(4) as ex:
    for a,b in ex.map(cand,coins): C+=a; FU+=b
pd.DataFrame(C,columns=['coin','t','o','h','l','c','v']).to_parquet('hl_candles_1h.parquet',index=False)
pd.DataFrame(FU,columns=['coin','t','rate']).to_parquet('hl_funding.parquet',index=False); print('свечей',len(C),'фандинг',len(FU))
