# Бэктест сигнала «скупка на споте Binance → лонг на фьючерсе Bybit» на архивах сделок.
# Для каждой монеты: посекундные бары спота Binance (aggTrades) и фьючерса Bybit (trades) за период,
# все секунды, где выполнено ослабленное базовое условие (обычный или ранний старт), со всеми признаками фильтров
# и результатом сделки при входе через 0/2/3/5/10 с (стоп −0.7, тейк +0.85, ступени +0.5→+0.3 и +0.7→+0.4, 15 мин, комиссия 0.14%).
# Стакана в архивах нет: вход по стакану (14–17) и выходы «стена»/g23 не моделируются.
import sys, io, os, gzip, zipfile, datetime as dt, urllib.request, time
import numpy as np, pandas as pd
from numba import njit

SYMS = [s for s in sys.argv[1].split(',') if s]
D0 = dt.date.fromisoformat(sys.argv[2])  # первый день периода (за день до — разгон 24 ч)
D1 = dt.date.fromisoformat(sys.argv[3])  # последний день включительно
OUT = sys.argv[4]
DAYS = [D0 - dt.timedelta(days=1) + dt.timedelta(days=i) for i in range((D1 - D0).days + 2)]
T0 = int(dt.datetime.combine(DAYS[0], dt.time(), tzinfo=dt.timezone.utc).timestamp())
N = len(DAYS) * 86400
WARM = 86400  # первые сутки — только разгон

def get(u, tries=4):
    for k in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=120).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception:
            pass
        time.sleep(3 * (k + 1))
    return None

def spot_day(sym, d):
    raw = get(f'https://data.binance.vision/data/spot/daily/aggTrades/{sym}/{sym}-aggTrades-{d}.zip')
    if not raw: return None
    z = zipfile.ZipFile(io.BytesIO(raw)); f = z.open(z.namelist()[0])
    df = pd.read_csv(f, header=None, usecols=[1, 2, 5, 6], names=['p', 'q', 't', 'm'], dtype=str, on_bad_lines='skip')
    for c in ('p', 'q', 't'): df[c] = pd.to_numeric(df[c], errors='coerce')
    df = df.dropna(subset=['p', 'q', 't'])
    if df.empty: return None
    t = df['t'].to_numpy(np.int64)
    sec = (t // 1_000_000) if t.max() > 1e14 else (t // 1000)
    m = df['m'].astype(str).str.lower().isin(['true', '1']).to_numpy()  # покупатель — мейкер → агрессор продавец
    return sec, df['p'].to_numpy(), (df['p'] * df['q']).to_numpy(), ~m

def perp_day(sym, d):
    raw = get(f'https://public.bybit.com/trading/{sym}/{sym}{d}.csv.gz')
    if not raw: return None
    df = pd.read_csv(io.BytesIO(raw), compression='gzip', usecols=['timestamp', 'price', 'size'])
    if df.empty: return None
    ts = df['timestamp'].to_numpy(np.float64)
    sec = (ts // 1000).astype(np.int64) if ts.max() > 1e11 else ts.astype(np.int64)
    o = np.argsort(sec, kind='stable')
    px = df['price'].to_numpy(np.float64)[o]
    return sec[o], px, px * df['size'].to_numpy(np.float64)[o]  # оборот в $ = цена × размер (foreignNotional в архиве — не доллары)

def btc_minutes():
    cl = np.full(len(DAYS) * 1440, np.nan)
    for i, d in enumerate(DAYS):
        raw = get(f'https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1m/BTCUSDT-1m-{d}.zip')
        if not raw: continue
        z = zipfile.ZipFile(io.BytesIO(raw)); k = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 4])
        t = k[0].to_numpy(np.int64); t = t // 1_000_000 if t.max() > 1e14 else t // 1000
        idx = ((t - T0) // 60).astype(np.int64); ok = (idx >= 0) & (idx < len(cl)); cl[idx[ok]] = k[4].to_numpy()[ok]
    return pd.Series(cl).ffill().to_numpy()

def ffill(a):
    return pd.Series(a).ffill().to_numpy()

def roll_sum(a, w):
    c = np.concatenate([[0.0], np.cumsum(a)]); r = c[w:] - c[:-w]
    return np.concatenate([np.full(w - 1, np.nan), r])

def lag(a, k):
    out = np.full_like(a, np.nan); out[k:] = a[:-k]; return out

@njit(cache=True)
def sim(entry, hi, lo, cl, start, horizon):
    # возвращает (pnl % цены до комиссии, причина 1 тейк 2 стоп 3 ступень 4 время, секунд в сделке, mfe, mae)
    sl = entry * 0.993; tp = entry * 1.0085; lock = 0.0; mfe = 0.0; mae = 0.0
    n = hi.shape[0]
    for j in range(start, min(start + horizon, n)):
        h = hi[j]; l = lo[j]
        if np.isnan(h): continue
        up = (h / entry - 1) * 100; dn = (l / entry - 1) * 100
        if up > mfe: mfe = up
        if dn < mae: mae = dn
        cur = sl if lock == 0.0 else max(sl, lock)
        if l <= cur:
            return (cur / entry - 1) * 100, (2.0 if lock == 0.0 else 3.0), j - start + 1, mfe, mae
        if h >= tp:
            return 0.85, 1.0, j - start + 1, mfe, mae
        if h >= entry * 1.007: lock = max(lock, entry * 1.004)
        elif h >= entry * 1.005: lock = max(lock, entry * 1.003)
    j = min(start + horizon, n) - 1
    return (cl[j] / entry - 1) * 100, 4.0, j - start + 1, mfe, mae

def one(sym, btc):
    sb = np.zeros(N); ss = np.zeros(N); smx = np.zeros(N); scl = np.full(N, np.nan)
    pcl = np.full(N, np.nan); phi = np.full(N, np.nan); plo = np.full(N, np.nan); pto = np.zeros(N)
    got_s = got_p = 0
    for d in DAYS:
        r = spot_day(sym, d)
        if r is not None:
            sec, px, usd, buy = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd, buy = i[ok], px[ok], usd[ok], buy[ok]
            np.add.at(sb, i[buy], usd[buy]); np.add.at(ss, i[~buy], usd[~buy]); np.maximum.at(smx, i, usd); scl[i] = px; got_s += 1
        r = perp_day(sym, d)
        if r is not None:
            sec, px, usd = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd = i[ok], px[ok], usd[ok]
            pcl[i] = px; np.add.at(pto, i, usd)
            h = pd.Series(px).groupby(i).max(); l = pd.Series(px).groupby(i).min()
            phi[h.index.to_numpy()] = h.to_numpy(); plo[l.index.to_numpy()] = l.to_numpy(); got_p += 1
    if got_s < 3 or got_p < 3: return None, (got_s, got_p)
    scl = ffill(scl); pcl = ffill(pcl)
    phi = np.where(np.isnan(phi), pcl, phi); plo = np.where(np.isnan(plo), pcl, plo)
    vol24 = roll_sum(sb + ss, 86400); perSec = vol24 / 86400
    pvol24 = roll_sum(pto, 86400)
    b30 = roll_sum(sb, 30); s30 = roll_sum(ss, 30); b5 = roll_sum(sb, 5); s5 = roll_sum(ss, 5)
    mx30 = pd.Series(smx).rolling(30, min_periods=1).max().to_numpy(); mx5 = pd.Series(smx).rolling(5, min_periods=1).max().to_numpy()
    sm30 = (scl / lag(scl, 30) - 1) * 100; sm60 = (scl / lag(scl, 60) - 1) * 100; sm5 = (scl / lag(scl, 5) - 1) * 100
    pm5 = (pcl / lag(pcl, 5) - 1) * 100; pm30 = (pcl / lag(pcl, 30) - 1) * 100; pm60 = (pcl / lag(pcl, 60) - 1) * 100
    chg24 = (pcl / lag(pcl, 86400) - 1) * 100
    with np.errstate(divide='ignore', invalid='ignore'):
        mult30 = b30 / np.maximum(1, perSec * 30); mult5 = b5 / np.maximum(1, perSec * 5)
        sh30 = b30 / np.maximum(1, b30 + s30); sh5 = b5 / np.maximum(1, b5 + s5)
    # ослабленные базовые условия, чтобы фильтры 1–4 тоже можно было проверить
    A = (b30 >= 15000) & (mult30 >= 10) & (sh30 >= 0.65) & (sm30 >= 0.25)
    B = (b5 >= 10000) & (mult5 >= 10) & (sh5 >= 0.65) & (sm5 >= 0.12)
    idx = np.nonzero((A | B))[0]; idx = idx[(idx >= WARM) & (idx < N - 960)]
    pv = pvol24[idx]; idx = idx[(pv >= 5e6) & (pv <= 400e6)]  # чуть шире диапазона бота 10–300M
    if not len(idx): return pd.DataFrame(), (got_s, got_p)
    mins = (idx // 60).astype(np.int64)
    # только закрытые минуты (раньше бралась текущая незакрытая минута — до 60 с взгляда в будущее)
    btc5 = (btc[np.maximum(0, mins - 1)] / btc[np.maximum(0, mins - 6)] - 1) * 100
    rows = {'sym': sym, 't': T0 + idx, 'A': A[idx], 'B': B[idx],
            'buy30': b30[idx], 'sell30': s30[idx], 'mult30': mult30[idx], 'share30': sh30[idx], 'sm30': sm30[idx], 'sm60': sm60[idx], 'whale30': mx30[idx] / np.maximum(1, b30[idx]),
            'buy5': b5[idx], 'mult5': mult5[idx], 'share5': sh5[idx], 'sm5': sm5[idx], 'whale5': mx5[idx] / np.maximum(1, b5[idx]),
            'pm5': pm5[idx], 'pm30': pm30[idx], 'pm60': pm60[idx], 'pvol24': pvol24[idx] / 1e6, 'svol24': vol24[idx] / 1e6, 'chg24': chg24[idx],
            'basis': (pcl[idx] / scl[idx] - 1) * 100, 'btc5': btc5,
            'hourK': ((idx + T0 + 2 * 3600) // 3600) % 24}
    for d in (0, 2, 3, 5, 10):
        out = np.zeros((len(idx), 5))
        for k, i in enumerate(idx):
            e = pcl[i + d]
            out[k] = sim(e, phi, plo, pcl, i + d + 1, 900)
        rows[f'r{d}'] = out[:, 0]; rows[f'x{d}'] = out[:, 1].astype(np.int8); rows[f's{d}'] = out[:, 2].astype(np.int16)
        if d in (0, 2): rows[f'mfe{d}'] = out[:, 3]; rows[f'mae{d}'] = out[:, 4]
    df = pd.DataFrame(rows)
    fl = [c for c in df.columns if df[c].dtype == np.float64]; df[fl] = df[fl].astype(np.float32)
    return df, (got_s, got_p)

if __name__ == '__main__':
    t0 = time.time(); btc = btc_minutes(); parts = []; log = []
    for s in SYMS:
        try:
            df, g = one(s, btc)
            log.append(f'{s}: спот {g[0]} дн, фьюч {g[1]} дн, строк {0 if df is None else len(df)}, {time.time() - t0:.0f} с')
            if df is not None and len(df): parts.append(df)
        except Exception as e:
            log.append(f'{s}: ошибка {e!r}')
        print(log[-1], flush=True)
    (pd.concat(parts) if parts else pd.DataFrame()).to_parquet(OUT, index=False)
    open(OUT + '.log', 'w').write('\n'.join(log))
