# Шорт после пампа: проверка сигнала раз в 60 / 30 / 15 минут на 15-минутных свечах (07.12.2026).
import sys, io, zipfile, urllib.request, time, concurrent.futures as cf, numpy as np, pandas as pd
from numba import njit
K_, NS = int(sys.argv[1]), int(sys.argv[2]); OUT = sys.argv[3]
MONTHS = [str(p) for p in pd.period_range('2024-01', '2026-10', freq='M')]
SYMS = [s for s in open('backtest/metrics_syms.txt').read().split() if s not in ('BTCUSDT', 'ETHUSDT')][K_::NS]
REG = pd.read_parquet('backtest/regime_1h.parquet').set_index('t')
def get(u):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: time.sleep(2)
    return None
def month(sym, m):
    raw = get(f'https://data.binance.vision/data/spot/monthly/klines/{sym}/15m/{sym}-15m-{m}.zip')
    if not raw: return None
    z = zipfile.ZipFile(io.BytesIO(raw)); d = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 1, 2, 3, 4, 7, 10])
    d.columns = ['t', 'o', 'h', 'l', 'c', 'qv', 'tbq']; d['t'] = pd.to_numeric(d.t, errors='coerce'); d = d.dropna()
    d['t'] = np.where(d.t > 1e14, d.t // 1_000_000, d.t // 1000).astype(np.int64); return d
@njit(cache=True)
def sim(sig, o, h, l, c, stop, dl, H, share, tp1, tp2, beb):
    n = len(o); out = []
    busy = -1
    for i in sig:
        if i < busy or i + 1 >= n: continue
        e = o[i + 1]; st = e * (1 + stop / 100); got = False; res = 0.0; done = False; last = i + 1; why = 0
        for j in range(i + 1, min(i + 1 + H, n)):
            last = j
            if h[j] >= st: res += (1 - share if got else 1.0) * (1 - st / e) * 100; done = True; why = 2 if not got else 3; break
            if not got and l[j] <= e * (1 - tp1 / 100): got = True; res += share * tp1; st = e * (1 - beb / 100)
            if got and l[j] <= e * (1 - tp2 / 100): res += (1 - share) * tp2; done = True; why = 1; break
            if dl > 0 and not got and j - i >= dl: res += (1 - c[j] / e) * 100; done = True; why = 4; break
        if not done: res += (1 - share if got else 1.0) * (1 - c[last] / e) * 100; why = 5
        out.append((i, res - 0.12 - 0.0003 * (last - i), last - i, why)); busy = last
    return out
rows = []; t0 = time.time()
for s in SYMS:
    with cf.ThreadPoolExecutor(8) as p: parts = [x for x in p.map(lambda m: month(s, m), MONTHS) if x is not None]
    if not parts: continue
    d = pd.concat(parts).drop_duplicates('t').sort_values('t').reset_index(drop=True)
    qv = d.qv.to_numpy(float); net = (2 * d.tbq - d.qv).to_numpy(float); c = d.c.to_numpy(float)
    avgh = pd.Series(qv).shift(1).rolling(2880, min_periods=1440).mean().to_numpy() * 4  # средний оборот за час (30 дней)
    flow4 = pd.Series(net).rolling(16).sum().to_numpy() / (avgh * 4)
    ret4 = (c / pd.Series(c).shift(16).to_numpy() - 1) * 100
    tau = d.t.to_numpy() + 900  # закрытие 15-минутки
    hr = (tau // 3600) * 3600 - 3600  # последний закрытый час для режима
    rg = REG.reindex(hr); b720 = rg.b720.to_numpy(); b168 = rg.b168.to_numpy(); br = rg.br.to_numpy()
    base = (avgh >= 200000) & (flow4 >= 0.322) & (ret4 >= 4.17) & (b720 <= 18) & (b168 <= 8.8) & (br <= 0.937)
    o_, h_, l_ = d.o.to_numpy(float), d.h.to_numpy(float), d.l.to_numpy(float)
    for step in (60, 30, 15):
        m = base & ((tau % (step * 60)) == 0)
        sig = np.nonzero(m)[0].astype(np.int64)
        for rule, stp, dl, sh in (('сейчас', 20.0, 96, 0.7), ('стоп30', 30.0, 0, 0.7), ('всё+5', 20.0, 96, 1.0), ('всё+5 стоп15', 15.0, 96, 1.0)):
            for (i, r, hb, why) in sim(sig, o_, h_, l_, c, stp, dl, 1344, sh, 5.0, 10.0, 0.15):
                rows.append((s, int(tau[i]), step, rule, float(r), int(hb), int(why), float(flow4[i]), float(ret4[i])))
    print(s, len(d), f'{time.time() - t0:.0f}s', flush=True)
pd.DataFrame(rows, columns=['sym', 't', 'step', 'rule', 'r', 'bars', 'why', 'flow4', 'ret4']).to_parquet(OUT, index=False)
