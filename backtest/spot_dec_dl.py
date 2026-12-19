import io, zipfile, urllib.request, datetime as dt, pandas as pd, concurrent.futures as cf, sys
syms = open('backtest/spot_syms_dec.txt').read().split()
days = [dt.date(2026, 12, 1) + dt.timedelta(days=i) for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 19)]
def one(a):
    s, d = a
    u = f'https://data.binance.vision/data/spot/daily/klines/{s}/1m/{s}-1m-{d}.zip'
    for k in range(3):
        try:
            z = urllib.request.urlopen(u, timeout=60).read()
            with zipfile.ZipFile(io.BytesIO(z)) as f: x = pd.read_csv(f.open(f.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4, 7])
            x.columns = ['t', 'o', 'h', 'l', 'c', 'qv']; x['t'] = x.t // 1000 if x.t.iloc[0] > 1e14 else x.t; x['t'] = x.t // 1000; x['sym'] = s; return x
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: pass
    return None
jobs = [(s, d) for s in syms for d in days]
with cf.ThreadPoolExecutor(32) as ex: parts = [p for p in ex.map(one, jobs) if p is not None]
D = pd.concat(parts); D.to_parquet('m1-spot-2026-12.parquet'); print(len(D), D.sym.nunique(), D.t.min(), D.t.max())
