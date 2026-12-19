import json, time, urllib.request, io, zipfile, sys, datetime as dt
import pandas as pd
def get(u, tries=5):
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        except Exception as e:
            if getattr(e, 'code', 0) == 404: return None
            print('retry', u[:120], e, flush=True)
            if i < tries - 1: time.sleep(3 + 5 * i)
    return None
MODE = sys.argv[1] if len(sys.argv) > 1 else 'all'
# 1) Deribit DVOL hourly since 2021
for cur in (('BTC', 'ETH') if MODE in ('all', 'dvol') else ()):
    rows = []; end = int(time.time() * 1000); start = int(dt.datetime(2021, 3, 1).timestamp() * 1000)
    it = 0
    while end > start and it < 300:
        it += 1
        j = get(f'https://www.deribit.com/api/v2/public/get_volatility_index_data?currency={cur}&start_timestamp={start}&end_timestamp={end}&resolution=3600')
        if not j: break
        r = json.loads(j)['result']; d = r['data']
        if not d: break
        rows += d; ne = min(x[0] for x in d) - 1
        print('dvol chunk', cur, len(d), d[0][0], d[-1][0], r.get('continuation'), flush=True)
        if ne >= end: break
        end = ne
        if r.get('continuation') is None and len(d) < 1000: break
        time.sleep(0.2)
    df = pd.DataFrame(rows, columns=['t', 'o', 'h', 'l', 'c']).drop_duplicates('t').sort_values('t')
    df.to_csv(f'vol-dvol-{cur}.csv.gz', index=False); print('DVOL', cur, len(df), df.t.min(), df.t.max(), flush=True)
# 2) Binance spot 1h klines BTC/ETH from data.binance.vision (monthly)
for sym in (('BTCUSDT', 'ETHUSDT') if MODE in ('all', 'px') else ()):
    parts = []
    for y in range(2021, 2027):
        for m in range(1, 13):
            if dt.date(y, m, 1) > dt.date.today(): break
            z = get(f'https://data.binance.vision/data/spot/monthly/klines/{sym}/1h/{sym}-1h-{y}-{m:02d}.zip', 2)
            if not z: continue
            with zipfile.ZipFile(io.BytesIO(z)) as f:
                d = pd.read_csv(f.open(f.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4])
            parts.append(d)
    # recent days not in monthly
    for k in range(1, 40):
        day = dt.date.today() - dt.timedelta(days=k)
        z = get(f'https://data.binance.vision/data/spot/daily/klines/{sym}/1h/{sym}-1h-{day}.zip', 1)
        if not z: continue
        with zipfile.ZipFile(io.BytesIO(z)) as f:
            parts.append(pd.read_csv(f.open(f.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4]))
    d = pd.concat(parts); d.columns = ['t', 'o', 'h', 'l', 'c']
    d['t'] = d.t.where(d.t < 1e14, d.t // 1000)  # 2025+ files are in microseconds
    d = d.drop_duplicates('t').sort_values('t'); d.to_csv(f'vol-px-{sym}.csv.gz', index=False); print('PX', sym, len(d), flush=True)
# 3) Binance BVOL index (options), daily files
for sym in (('BTCBVOLUSDT', 'ETHBVOLUSDT') if MODE in ('all', 'bvol') else ()):
    parts = []; day = dt.date(2023, 1, 1)
    probe = [d for d in (dt.date.today() - dt.timedelta(days=3), dt.date(2024, 6, 1)) if get(f'https://data.binance.vision/data/option/daily/BVOLIndex/{sym}/{sym}-BVOLIndex-{d}.zip', 1)]
    print('BVOL probe', sym, probe, flush=True)
    if not probe: continue
    while day < dt.date.today():
        z = get(f'https://data.binance.vision/data/option/daily/BVOLIndex/{sym}/{sym}-BVOLIndex-{day}.zip', 1)
        if z:
            with zipfile.ZipFile(io.BytesIO(z)) as f: parts.append(pd.read_csv(f.open(f.namelist()[0])))
        day += dt.timedelta(days=1)
    if parts: d = pd.concat(parts); d.to_csv(f'vol-bvol-{sym}.csv.gz', index=False); print('BVOL', sym, len(d), d.columns.tolist(), flush=True)
    else: print('BVOL', sym, 'нет данных')
