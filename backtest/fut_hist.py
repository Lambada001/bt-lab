# Фьючерсы Binance USDT-M: часовые свечи (с рыночными покупками) и фандинг, все пары, что когда-либо были. По году.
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
    x = get('https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix=data/futures/um/monthly/klines/' + (f'&marker={marker}' if marker else '')).decode()
    pre = re.findall(r'<Prefix>data/futures/um/monthly/klines/([^/<]+)/</Prefix>', x); syms += pre
    if '<IsTruncated>true</IsTruncated>' not in x or not pre: break
    marker = 'data/futures/um/monthly/klines/' + pre[-1] + '/'
syms = sorted({s for s in syms if s.endswith('USDT') and '_' not in s})
print('пар', len(syms), flush=True)
def rd(raw, cols):
    z = zipfile.ZipFile(io.BytesIO(raw)); d = pd.read_csv(z.open(z.namelist()[0]), header=None)
    if not str(d.iloc[0, 0]).replace('.', '').isdigit(): d = d.iloc[1:]
    return d
def one(sym):
    K, Fu = [], []
    for m in MONTHS:
        raw = get(f'https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1h/{sym}-1h-{m}.zip')
        if raw:
            d = rd(raw, None)[[0, 1, 2, 3, 4, 7, 8, 10]]; d.columns = ['t', 'o', 'h', 'l', 'c', 'qv', 'n', 'tbq']
            d = d.apply(pd.to_numeric, errors='coerce').dropna(); d['t'] = (d.t // 1000).astype(np.int64); K.append(d)
        raw = get(f'https://data.binance.vision/data/futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{m}.zip')
        if raw:
            d = rd(raw, None).iloc[:, [0, 2]]; d.columns = ['t', 'fr']; d = d.apply(pd.to_numeric, errors='coerce').dropna()
            d['t'] = (d.t // 1000 // 3600 * 3600).astype(np.int64); Fu.append(d)
    k = pd.concat(K).assign(sym=sym) if K else None; f = pd.concat(Fu).assign(sym=sym) if Fu else None
    return k, f
with cf.ThreadPoolExecutor(32) as p: res = list(p.map(one, syms))
K = pd.concat([a for a, _ in res if a is not None], ignore_index=True); Fu = pd.concat([b for _, b in res if b is not None], ignore_index=True)
for c in ['o', 'h', 'l', 'c', 'qv', 'tbq']: K[c] = K[c].astype(np.float32)
K['n'] = K.n.astype(np.int32); Fu['fr'] = Fu.fr.astype(np.float32)
u = sorted(K.sym.unique())
for k in range(3): K[K.sym.isin(set(u[k::3]))].to_parquet(f'{OUT}-k{k}.parquet', index=False)
Fu.to_parquet(f'{OUT}-f.parquet', index=False)
print(YEAR, 'монет', K.sym.nunique(), 'строк', len(K), 'фандинг', len(Fu))
