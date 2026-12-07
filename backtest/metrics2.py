# Открытый интерес, соотношения лонг/шорт (5-мин, дневные архивы Binance USDT-M) → по часам; фандинг (месячные архивы).
import sys, io, zipfile, datetime as dt, urllib.request, time, concurrent.futures as cf
import pandas as pd, numpy as np
K = int(sys.argv[1]); NS = int(sys.argv[2]); D0 = dt.date.fromisoformat(sys.argv[3]); D1 = dt.date.fromisoformat(sys.argv[4]); OUT = sys.argv[5]
SYMS = [s for s in open('backtest/metrics_syms2.txt').read().split()][K::NS]
BASE = 'https://data.binance.vision/data/futures/um'
def get(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: pass
        time.sleep(2 * (k + 1))
    return None
def rd(raw):
    z = zipfile.ZipFile(io.BytesIO(raw)); return pd.read_csv(z.open(z.namelist()[0]))
def metrics(sym):
    days = [D0 + dt.timedelta(days=i) for i in range((D1 - D0).days + 1)]
    def one(d):
        raw = get(f'{BASE}/daily/metrics/{sym}/{sym}-metrics-{d}.zip')
        return rd(raw) if raw else None
    with cf.ThreadPoolExecutor(12) as ex: parts = [p for p in ex.map(one, days) if p is not None]
    if not parts: return None
    m = pd.concat(parts); m['t'] = (pd.to_datetime(m['create_time']).values.astype('datetime64[s]').astype('int64') // 3600) * 3600
    num = ['sum_open_interest', 'sum_open_interest_value', 'count_toptrader_long_short_ratio', 'sum_toptrader_long_short_ratio', 'count_long_short_ratio', 'sum_taker_long_short_vol_ratio']
    for c in num: m[c] = pd.to_numeric(m[c], errors='coerce')
    a = m.groupby('t').agg(oi=('sum_open_interest', 'last'), oiv=('sum_open_interest_value', 'last'), top_ls=('sum_toptrader_long_short_ratio', 'mean'),
                           topacc_ls=('count_toptrader_long_short_ratio', 'mean'), acc_ls=('count_long_short_ratio', 'mean'), taker_ls=('sum_taker_long_short_vol_ratio', 'mean')).reset_index()
    a['sym'] = sym; return a
def funding(sym):
    ms = pd.period_range(D0, D1, freq='M'); out = []
    for p in ms:
        raw = get(f'{BASE}/monthly/fundingRate/{sym}/{sym}-fundingRate-{p}.zip')
        if raw: out.append(rd(raw))
    if not out: return None
    f = pd.concat(out); f.columns = [c.lower() for c in f.columns]
    tc = [c for c in f.columns if 'time' in c][0]; rc = [c for c in f.columns if 'rate' in c and 'interval' not in c][0]
    return pd.DataFrame({'sym': sym, 't': (pd.to_numeric(f[tc]) // 1000 // 3600) * 3600, 'funding': pd.to_numeric(f[rc])})
M, Fu, log = [], [], []
t0 = time.time()
for s in SYMS:
    try:
        a = metrics(s); b = funding(s)
        if a is not None: M.append(a)
        if b is not None: Fu.append(b)
        log.append(f'{s}: часов {0 if a is None else len(a)}, фандинг {0 if b is None else len(b)}, {time.time()-t0:.0f} с')
    except Exception as e: log.append(f'{s}: ошибка {e!r}')
    print(log[-1], flush=True)
m = pd.concat(M) if M else pd.DataFrame(); fl = [c for c in m.columns if m[c].dtype == np.float64]; m[fl] = m[fl].astype(np.float32)
m.to_parquet(OUT + '-m.parquet', index=False)
(pd.concat(Fu) if Fu else pd.DataFrame()).to_parquet(OUT + '-f.parquet', index=False)
open(OUT + '.log', 'w').write('\n'.join(log))
