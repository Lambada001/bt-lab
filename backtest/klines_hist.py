# Часовые свечи спота Binance по ВСЕМ USDT-парам, что когда-либо торговались (вкл. делистнутые) — список из листинга архива.
import sys, io, zipfile, urllib.request, re, time, concurrent.futures as cf, numpy as np, pandas as pd
YEAR = sys.argv[1]; OUT = sys.argv[2]
MONTHS = [f'{YEAR}-{m:02d}' for m in range(1, 13)]
def get(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: time.sleep(2 * (k + 1))
    return None
syms = []; marker = ''
while True:
    x = get('https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix=data/spot/monthly/klines/' + (f'&marker={marker}' if marker else '')).decode()
    pre = re.findall(r'<Prefix>data/spot/monthly/klines/([^/<]+)/</Prefix>', x); syms += pre
    if '<IsTruncated>true</IsTruncated>' not in x or not pre: break
    marker = 'data/spot/monthly/klines/' + pre[-1] + '/'
stable = ('USDC', 'FDUSD', 'TUSD', 'USDP', 'DAI', 'EUR', 'EURI', 'AEUR', 'USDE', 'XUSD', 'BFUSD', 'PAXG', 'WBTC', 'WBETH', 'USD1', 'BUSD', 'UST', 'GBP', 'TRY', 'BRL', 'PAX', 'USDS', 'USDSB', 'SUSD', 'AUD', 'BIDR', 'IDRT', 'BKRW', 'NGN', 'RUB', 'UAH', 'ZAR', 'VAI', 'USDP')
syms = sorted({s for s in syms if s.endswith('USDT') and s[:-4] not in stable and not re.search(r'(UP|DOWN|BULL|BEAR)USDT$', s)})
print('пар', len(syms), flush=True)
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
with cf.ThreadPoolExecutor(32) as p: res = [r for r in p.map(one, syms) if r is not None]
df = pd.concat(res, ignore_index=True)
for c in ['o', 'h', 'l', 'c', 'qv', 'tbq']: df[c] = df[c].astype(np.float32)
df['n'] = df.n.astype(np.int32)
u = sorted(df.sym.unique())
for k in range(4): df[df.sym.isin(set(u[k::4]))].to_parquet(f'{OUT}-{k}.parquet', index=False)
print(YEAR, 'монет', df.sym.nunique(), 'строк', len(df))
