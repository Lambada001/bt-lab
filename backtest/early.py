# Проверка паттерна GPT «Early Accumulation» на ВСЕХ секундах (а не только на событиях скупки) — 06.12.2026.
# Паттерн (секунда t, спот Binance):
#   доля покупок за 15 с > 60%; она выросла относительно предыдущих 30 с (t-45..t-15);
#   покупки за 5 с больше, чем за предыдущие 5 с (ускорение); чистый поток за 15 с > 0;
#   спот за 30 с вырос не больше 0.2% (цена ещё не убежала); условие держится 3 секунды подряд.
# Активность (у GPT порога нет — без него почти любая тихая секунда проходит): варианты по объёму покупок за 15 с
#   v0 — без порога, v1 — ≥ 3 нормы, v2 — ≥ 5 нормы и ≥ 5000$, v3 — ≥ 10 нормы и ≥ 15000$.
# Исход по фьючерсу Bybit от закрытия секунды t+1: импульс = +0.5% за 60 с, сильный = +0.8% за 120 с,
# ложный = сначала −0.3%, потом (или вовсе без) +0.5% в пределах 60 с. PnL: лонг, стоп −0.7 / тейк +0.85 / 15 мин и выход через 60 с, минус 0.19%.
import sys, time, numpy as np, pandas as pd
from numba import njit
sys.argv = sys.argv[:1] + sys.argv[1:]
import build as B  # переиспользуем загрузку архивов

@njit(cache=True)
def first_hit(entry, hi, lo, start, horizon, up, dn):
    # 1 — сначала +up%, -1 — сначала −dn%, 0 — ничего; секунды до события
    n = hi.shape[0]
    for j in range(start, min(start + horizon, n)):
        if np.isnan(hi[j]): continue
        if lo[j] <= entry * (1 - dn / 100): return -1.0, j - start + 1
        if hi[j] >= entry * (1 + up / 100): return 1.0, j - start + 1
    return 0.0, horizon

def fut_max(a, w):  # максимум a[t+1..t+w]
    r = pd.Series(a[::-1]).rolling(w, min_periods=1).max().to_numpy()[::-1]
    return np.concatenate([r[1:], [np.nan]])
def fut_min(a, w):
    r = pd.Series(a[::-1]).rolling(w, min_periods=1).min().to_numpy()[::-1]
    return np.concatenate([r[1:], [np.nan]])

def one(sym):
    N = B.N; T0 = B.T0
    sb = np.zeros(N); ss = np.zeros(N); scl = np.full(N, np.nan)
    pcl = np.full(N, np.nan); phi = np.full(N, np.nan); plo = np.full(N, np.nan); pto = np.zeros(N)
    gs = gp = 0
    for d in B.DAYS:
        r = B.spot_day(sym, d)
        if r is not None:
            sec, px, usd, buy = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd, buy = i[ok], px[ok], usd[ok], buy[ok]
            np.add.at(sb, i[buy], usd[buy]); np.add.at(ss, i[~buy], usd[~buy]); scl[i] = px; gs += 1
        r = B.perp_day(sym, d)
        if r is not None:
            sec, px, usd = r; i = sec - T0; ok = (i >= 0) & (i < N); i, px, usd = i[ok], px[ok], usd[ok]
            pcl[i] = px; np.add.at(pto, i, usd)
            h = pd.Series(px).groupby(i).max(); l = pd.Series(px).groupby(i).min()
            phi[h.index.to_numpy()] = h.to_numpy(); plo[l.index.to_numpy()] = l.to_numpy(); gp += 1
    if gs < 3 or gp < 3: return None, None
    scl = B.ffill(scl); pcl = B.ffill(pcl)
    phi = np.where(np.isnan(phi), pcl, phi); plo = np.where(np.isnan(plo), pcl, plo)
    perSec = B.roll_sum(sb + ss, 86400) / 86400; pvol24 = B.roll_sum(pto, 86400)
    b15 = B.roll_sum(sb, 15); s15 = B.roll_sum(ss, 15)
    bp = B.lag(B.roll_sum(sb, 30), 15); sp = B.lag(B.roll_sum(ss, 30), 15)
    b5 = B.roll_sum(sb, 5); b5p = B.lag(b5, 5)
    sm30 = (scl / B.lag(scl, 30) - 1) * 100
    with np.errstate(divide='ignore', invalid='ignore'):
        sh15 = b15 / (b15 + s15); shp = bp / (bp + sp); m15 = b15 / np.maximum(1e-9, perSec * 15)
    core = (sh15 > 0.60) & (sh15 > shp) & (b5 > b5p) & (b15 > s15) & (sm30 <= 0.2) & (b15 > 0)
    keep3 = core & np.concatenate([[False], core[:-1]]) & np.concatenate([[False, False], core[:-2]])
    valid = np.zeros(N, bool); valid[B.WARM:N - 960] = True
    valid &= (pvol24 >= 5e6) & (pvol24 <= 400e6)
    # исходы для всех секунд: вход по закрытию t+1
    e = np.concatenate([pcl[1:], [np.nan]])
    fm60 = fut_max(phi, 61); fm120 = fut_max(phi, 121); fn60 = fut_min(plo, 61)
    with np.errstate(invalid='ignore'):
        imp = (fm60 / e - 1) * 100 >= 0.5; strong = (fm120 / e - 1) * 100 >= 0.8
    # «настоящие импульсы» для полноты: начало серии секунд, где цена до этого стояла (спот за 30 с ≤ 0.2%) и за 60 с прошла +0.5%
    onset = imp & valid & (sm30 <= 0.2); onset = onset & ~np.concatenate([[False], onset[:-1]])
    base_n = int(valid.sum()); base_imp = int((imp & valid).sum()); base_strong = int((strong & valid).sum())
    res = []
    for v, mask in (('v0', np.ones(N, bool)), ('v1', m15 >= 3), ('v2', (m15 >= 5) & (b15 >= 5000)), ('v3', (m15 >= 10) & (b15 >= 15000))):
        sig = keep3 & mask & valid
        idx = np.nonzero(sig)[0]
        # эпизод — первая секунда, затем 60 с тишины
        ep = []; last = -10**9
        for i in idx:
            if i - last > 60: ep.append(i)
            last = i
        ep = np.array(ep, dtype=np.int64)
        # полнота: доля начал импульсов, перед которыми (за 1..60 с) был эпизод
        on = np.nonzero(onset)[0]
        if len(ep):
            pos = np.searchsorted(ep, on, side='left') - 1
            prev = np.where(pos >= 0, ep[np.maximum(pos, 0)], -10**9)
            lead_ok = (on - prev >= 0) & (on - prev <= 60)
            rec = int(lead_ok.sum())
        else: rec = 0
        for i in ep:
            en = e[i]
            if np.isnan(en): continue
            hit, sec_to = first_hit(en, phi, plo, i + 2, 60, 0.5, 0.3)
            r_sl = B.sim(en, phi, plo, pcl, i + 2, 900)
            j = min(i + 61, N - 1)
            res.append((sym, v, T0 + i, float(imp[i]), float(strong[i]), hit, sec_to, (fm60[i] / en - 1) * 100, (fn60[i] / en - 1) * 100,
                        r_sl[0] - 0.19, (pcl[j] / en - 1) * 100 - 0.19, sh15[i], m15[i], b15[i], sm30[i]))
        res.append((sym, v + '_sum', len(ep), float(rec), float(len(on)), float(base_n), float(base_imp), float(base_strong), 0, 0, 0, 0, 0, 0, 0))
    cols = ['sym', 'v', 't', 'imp', 'strong', 'first', 'sec_to', 'mfe60', 'mae60', 'pnl_sl', 'pnl60', 'sh15', 'm15', 'b15', 'sm30']
    return pd.DataFrame(res, columns=cols), (gs, gp)

if __name__ == '__main__':
    SYMS = B.SYMS; OUT = B.OUT; t0 = time.time(); parts = []; log = []
    for s in SYMS:
        try:
            df, g = one(s)
            log.append(f'{s}: {g}, строк {0 if df is None else len(df)}, {time.time() - t0:.0f} с')
            if df is not None: parts.append(df)
        except Exception as ex:
            log.append(f'{s}: ошибка {ex!r}')
        print(log[-1], flush=True)
    d = pd.concat(parts) if parts else pd.DataFrame()
    fl = [c for c in d.columns if d[c].dtype == np.float64]; d[fl] = d[fl].astype(np.float32); d.to_parquet(OUT, index=False)
    open(OUT + '.log', 'w').write('\n'.join(log))
