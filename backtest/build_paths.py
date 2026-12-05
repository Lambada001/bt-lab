# Пути цены вокруг сигналов: для каждой монеты эпизоды скупки (первая секунда условия A, дальше пауза 30 мин),
# все признаки в эту секунду + путь фьючерса Bybit (close/high/low) с −120 по +900 с, спот Binance −120…+300 с,
# поток покупок/продаж спота −60…+120 с. Цены — в б.п. от цены фьючерса в секунду сигнала.
import sys, time, numpy as np, pandas as pd
sys.path.insert(0, 'backtest')
import build as B
SYMS = [s for s in sys.argv[1].split(',') if s]; OUT = sys.argv[4]
PRE, POST, SPOST, FPRE, FPOST = 120, 900, 300, 60, 120

def one(sym, btc):
    N = B.N; T0 = B.T0
    sb = np.zeros(N); ss = np.zeros(N); smx = np.zeros(N); scl = np.full(N, np.nan)
    pcl = np.full(N, np.nan); phi = np.full(N, np.nan); plo = np.full(N, np.nan); pto = np.zeros(N)
    gs = gp = 0
    for d in B.DAYS:
        r = B.spot_day(sym, d)
        if r is not None:
            sec, px, usd, buy = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd, buy = i[ok], px[ok], usd[ok], buy[ok]
            np.add.at(sb, i[buy], usd[buy]); np.add.at(ss, i[~buy], usd[~buy]); np.maximum.at(smx, i, usd); scl[i] = px; gs += 1
        r = B.perp_day(sym, d)
        if r is not None:
            sec, px, usd = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd = i[ok], px[ok], usd[ok]
            pcl[i] = px; np.add.at(pto, i, usd)
            h = pd.Series(px).groupby(i).max(); l = pd.Series(px).groupby(i).min()
            phi[h.index.to_numpy()] = h.to_numpy(); plo[l.index.to_numpy()] = l.to_numpy(); gp += 1
    if gs < 3 or gp < 3: return None, None
    scl = B.ffill(scl); pcl = B.ffill(pcl); phi = np.where(np.isnan(phi), pcl, phi); plo = np.where(np.isnan(plo), pcl, plo)
    vol24 = B.roll_sum(sb + ss, 86400); perSec = vol24 / 86400; pvol24 = B.roll_sum(pto, 86400)
    b30 = B.roll_sum(sb, 30); s30 = B.roll_sum(ss, 30); b5 = B.roll_sum(sb, 5); s5 = B.roll_sum(ss, 5)
    b300 = B.roll_sum(sb, 300); s300 = B.roll_sum(ss, 300); p3600 = B.roll_sum(pto, 3600)
    mx30 = pd.Series(smx).rolling(30, min_periods=1).max().to_numpy(); mx5 = pd.Series(smx).rolling(5, min_periods=1).max().to_numpy()
    L = B.lag
    sm30 = (scl / L(scl, 30) - 1) * 100; sm60 = (scl / L(scl, 60) - 1) * 100; sm5 = (scl / L(scl, 5) - 1) * 100
    pm5 = (pcl / L(pcl, 5) - 1) * 100; pm30 = (pcl / L(pcl, 30) - 1) * 100; pm60 = (pcl / L(pcl, 60) - 1) * 100
    pm300 = (pcl / L(pcl, 300) - 1) * 100; pm900 = (pcl / L(pcl, 900) - 1) * 100; pm3600 = (pcl / L(pcl, 3600) - 1) * 100; pm4h = (pcl / L(pcl, 14400) - 1) * 100
    chg24 = (pcl / L(pcl, 86400) - 1) * 100
    hi1h = pd.Series(phi).rolling(3600, min_periods=1).max().to_numpy(); lo1h = pd.Series(plo).rolling(3600, min_periods=1).min().to_numpy()
    hi24 = pd.Series(phi).rolling(86400, min_periods=1).max().to_numpy(); lo24 = pd.Series(plo).rolling(86400, min_periods=1).min().to_numpy()
    # волатильность: средний |1-мин изменение| за час, %
    m1 = np.abs(pcl / L(pcl, 60) - 1) * 100; vol1h = B.roll_sum(np.nan_to_num(m1), 3600) / 3600
    with np.errstate(divide='ignore', invalid='ignore'):
        mult30 = b30 / np.maximum(1, perSec * 30); mult5 = b5 / np.maximum(1, perSec * 5)
        sh30 = b30 / np.maximum(1, b30 + s30); sh5 = b5 / np.maximum(1, b5 + s5); sh300 = b300 / np.maximum(1, b300 + s300)
    A = (b30 >= 15000) & (mult30 >= 10) & (sh30 >= 0.65) & (sm30 >= 0.25)
    cand = np.nonzero(A)[0]; cand = cand[(cand >= B.WARM) & (cand < N - POST - 15)]
    cand = cand[(pvol24[cand] >= 5e6) & (pvol24[cand] <= 400e6)]
    ep = []; nxt = -1
    for i in cand:
        if i < nxt: continue
        ep.append(i); nxt = i + 1800
    if not ep: return pd.DataFrame(), None
    ep = np.array(ep); mins = (ep // 60).astype(np.int64)
    btc5 = (btc[np.maximum(0, mins - 1)] / btc[np.maximum(0, mins - 6)] - 1) * 100; btc60 = (btc[np.maximum(0, mins - 1)] / btc[np.maximum(0, mins - 61)] - 1) * 100  # только закрытые минуты
    p0 = pcl[ep]
    f = {'sym': sym, 't': T0 + ep, 'price': p0,
         'buy30': b30[ep], 'sell30': s30[ep], 'mult30': mult30[ep], 'share30': sh30[ep], 'sm30': sm30[ep], 'sm60': sm60[ep], 'whale30': mx30[ep] / np.maximum(1, b30[ep]),
         'buy5': b5[ep], 'mult5': mult5[ep], 'share5': sh5[ep], 'sm5': sm5[ep], 'whale5': mx5[ep] / np.maximum(1, b5[ep]), 'share300': sh300[ep],
         'pm5': pm5[ep], 'pm30': pm30[ep], 'pm60': pm60[ep], 'pm300': pm300[ep], 'pm900': pm900[ep], 'pm3600': pm3600[ep], 'pm4h': pm4h[ep],
         'pvol24': pvol24[ep] / 1e6, 'pvol1h': p3600[ep] / 1e6, 'svol24': vol24[ep] / 1e6, 'chg24': chg24[ep], 'basis': (p0 / scl[ep] - 1) * 100,
         'btc5': btc5, 'btc60': btc60, 'vol1h': vol1h[ep],
         'fromhi1h': (p0 / hi1h[ep] - 1) * 100, 'fromlo1h': (p0 / lo1h[ep] - 1) * 100, 'fromhi24': (p0 / hi24[ep] - 1) * 100, 'fromlo24': (p0 / lo24[ep] - 1) * 100}
    def rel(a, i, k0, k1, base):
        return np.clip(np.round((a[i + k0:i + k1] / base - 1) * 1e4), -32000, 32000).astype(np.int16)
    PC = np.zeros((len(ep), PRE + POST + 1), np.int16); PH = PC.copy(); PLW = PC.copy(); SC = np.zeros((len(ep), PRE + SPOST + 1), np.int16)
    FB = np.zeros((len(ep), FPRE + FPOST + 1), np.float32); FS = FB.copy()
    for j, i in enumerate(ep):
        b0 = p0[j]; PC[j] = rel(pcl, i, -PRE, POST + 1, b0); PH[j] = rel(phi, i, -PRE, POST + 1, b0); PLW[j] = rel(plo, i, -PRE, POST + 1, b0)
        SC[j] = np.clip(np.round((scl[i - PRE:i + SPOST + 1] / scl[i] - 1) * 1e4), -32000, 32000).astype(np.int16)
        FB[j] = sb[i - FPRE:i + FPOST + 1]; FS[j] = ss[i - FPRE:i + FPOST + 1]
    df = pd.DataFrame(f); fl = [c for c in df.columns if df[c].dtype == np.float64]; df[fl] = df[fl].astype(np.float32)
    return df, (PC, PH, PLW, SC, FB, FS)

if __name__ == '__main__':
    t0 = time.time(); btc = B.btc_minutes(); D = []; P = [[] for _ in range(6)]; log = []
    for s in SYMS:
        try:
            df, p = one(s, btc)
            if df is not None and len(df):
                D.append(df); [P[k].append(p[k]) for k in range(6)]
            log.append(f'{s}: эпизодов {0 if df is None else len(df)}, {time.time() - t0:.0f} с')
        except Exception as e:
            log.append(f'{s}: ошибка {e!r}')
        print(log[-1], flush=True)
    if D:
        pd.concat(D, ignore_index=True).to_parquet(OUT + '.parquet', index=False)
        np.savez_compressed(OUT + '.npz', pc=np.concatenate(P[0]), ph=np.concatenate(P[1]), pl=np.concatenate(P[2]), sc=np.concatenate(P[3]), fb=np.concatenate(P[4]), fs=np.concatenate(P[5]))
    open(OUT + '.log', 'w').write('\n'.join(log))
