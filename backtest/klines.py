# Часовые свечи спота Binance (с объёмом рыночных покупок) по всем USDT-парам за период.
import sys, io, json, zipfile, urllib.request, concurrent.futures as cf, numpy as np, pandas as pd
MONTHS = sys.argv[1].split(',')
def get(u):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: pass
    return None
ex = json.loads(get('https://data-api.binance.vision/api/v3/exchangeInfo?permissions=SPOT'))
stable = {'USDC', 'FDUSD', 'TUSD', 'USDP', 'DAI', 'EUR', 'EURI', 'AEUR', 'USDE', 'XUSD', 'BFUSD', 'PAXG', 'WBTC', 'WBETH', 'USD1', 'BUSD', 'UST', 'GBP', 'TRY', 'BRL'}
syms = sorted(s['symbol'] for s in ex['symbols'] if s['status'] == 'TRADING' and s['quoteAsset'] == 'USDT' and s['baseAsset'] not in stable)
def one(sym):
    parts = []
    for m in MONTHS:
        raw = get(f'https://data.binance.vision/data/spot/monthly/klines/{sym}/1h/{sym}-1h-{m}.zip')
        if not raw: continue
        z = zipfile.ZipFile(io.BytesIO(raw))
        d = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4, 7, 8, 10])
        d.columns = ['t', 'o', 'h', 'l', 'c', 'qv', 'n', 'tbq']
        d['t'] = pd.to_numeric(d.t, errors='coerce'); d = d.dropna()
        d['t'] = np.where(d.t > 1e14, d.t // 1_000_000, d.t // 1000).astype(np.int64)
        parts.append(d)
    if not parts: return None
    d = pd.concat(parts); d.insert(0, 'sym', sym); return d
with cf.ThreadPoolExecutor(24) as p: res = [r for r in p.map(one, syms) if r is not None]
df = pd.concat(res, ignore_index=True)
for c in ['o', 'h', 'l', 'c', 'qv', 'tbq']: df[c] = df[c].astype(np.float64)
df['n'] = df.n.astype(np.int64)
for c in ['o', 'h', 'l', 'c']: df[c] = df[c].astype(np.float32)
df['qv'] = df.qv.astype(np.float32); df['tbq'] = df.tbq.astype(np.float32); df['n'] = df.n.astype(np.int32)
u = sorted(df.sym.unique())
for k in range(6):
    part = set(u[k::6]); df[df.sym.isin(part)].to_parquet(f'klines1h-{k}.parquet', index=False)
print(len(syms), df.sym.nunique(), len(df))
