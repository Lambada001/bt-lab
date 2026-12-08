# Минутные свечи спота Binance (1m) за месяц по списку монет m1_universe.txt → m1-spot-YYYY-MM.parquet
import sys, io, zipfile, urllib.request, time, concurrent.futures as cf, numpy as np, pandas as pd
M = sys.argv[1]
syms = open('backtest/m1_universe.txt').read().strip().split(',')
def get(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=120).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: time.sleep(3 * (k + 1))
    return None
def one(sym):
    raw = get(f'https://data.binance.vision/data/spot/monthly/klines/{sym}/1m/{sym}-1m-{M}.zip')
    if not raw: return None
    z = zipfile.ZipFile(io.BytesIO(raw))
    d = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4, 5, 7, 8, 10])
    d.columns = ['t', 'o', 'h', 'l', 'c', 'v', 'qv', 'n', 'tbq']
    d['t'] = pd.to_numeric(d.t, errors='coerce'); d = d.dropna()
    d['t'] = np.where(d.t > 1e14, d.t // 1_000_000, d.t // 1000).astype(np.int64)
    for c in ['o', 'h', 'l', 'c', 'v', 'qv', 'tbq']: d[c] = d[c].astype(np.float32)
    d['n'] = d.n.astype(np.int32); d.insert(0, 'sym', sym); return d
with cf.ThreadPoolExecutor(24) as p: res = [r for r in p.map(one, syms) if r is not None]
df = pd.concat(res, ignore_index=True); df['sym'] = df.sym.astype('category')
df.to_parquet(f'm1-spot-{M}.parquet', index=False, compression='zstd')
print(M, 'монет', df.sym.nunique(), 'из', len(syms), 'строк', len(df))
