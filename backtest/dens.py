# Плотности в стакане Bybit (фьючерсы): съели → движение по пробою? (08.12.2026)
import sys, io, json, zipfile, gzip, time, urllib.request, numpy as np, pandas as pd
SYM, DAY, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
import os
MULT = float(os.environ.get('MULT', 10)); MINS = float(os.environ.get('MINS', 3)); STATS = []; MIN_USD = 5000.0; NEAR = 1.5   # плотность: ≥20× медианы уровней своей стороны (в пределах 2% от цены), ≥5000$, не дальше 1.5% от цены
def get(u):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=300).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: time.sleep(3)
    return None
raw = None
for depth in ('ob500', 'ob200'):
    raw = get(f'https://quote-saver.bycsi.com/orderbook/linear/{SYM}/{DAY}_{SYM}_{depth}.data.zip')
    if raw: break
tr = get(f'https://public.bybit.com/trading/{SYM}/{SYM}{DAY}.csv.gz')
if not raw or not tr: print('нет данных', SYM, DAY); pd.DataFrame().to_parquet(OUT); sys.exit()
T = pd.read_csv(io.BytesIO(gzip.decompress(tr)), usecols=['timestamp', 'side', 'size', 'price'])
T['ms'] = (T.timestamp * 1000).astype(np.int64); T = T.sort_values('ms')
tms = T.ms.to_numpy(); tpx = T.price.to_numpy(float); tsz = T['size'].to_numpy(float); tbuy = (T.side == 'Buy').to_numpy()
cumusd = np.cumsum(tpx * tsz)
def usd_per_min(ts):
    i1 = np.searchsorted(tms, ts); i0 = np.searchsorted(tms, ts - 1800_000)
    return (cumusd[i1 - 1] - (cumusd[i0 - 1] if i0 > 0 else 0)) / 30 if i1 > 0 else 0
z = zipfile.ZipFile(io.BytesIO(raw)); f = z.open(z.namelist()[0])
bids, asks = {}, {}
mids_t, mids = [], []
active = {}   # (side, price) -> dict
events = []
last_scan = 0
def best():
    return (max(bids) if bids else None, min(asks) if asks else None)
def scan(ts, bb, ba, mid):
    vpm = usd_per_min(ts)
    if vpm <= 0: return
    for side, book in (('ask', asks), ('bid', bids)):
        lv = sorted(book.items(), key=lambda x: abs(x[0] - mid))[:50]
        if len(lv) < 20: continue
        sizes = np.array([q for _, q in lv]); typ = np.mean(np.sort(sizes)[len(sizes)//4: 3*len(sizes)//4])  # «обычная» заявка: среднее средних 50% уровней
        if typ <= 0: continue
        STATS.append(sizes.max() / typ)
        for p, q in lv:
            usd = p * q
            if q >= MULT * typ and usd >= max(MIN_USD, MINS * vpm) and abs(p / mid - 1) * 100 <= NEAR:
                k = (side, p)
                if k not in active: active[k] = dict(side=side, p=p, s0=q, smax=q, t0=ts, mult=q / typ, usd=usd, mins=usd / vpm, dist0=abs(p / mid - 1) * 100, top_t=None, top_s=None)
                else: active[k]['smax'] = max(active[k]['smax'], q)
n = 0
for line in f:
    m = json.loads(line); d = m['data']; ts = m['ts']
    if m['type'] == 'snapshot': bids, asks = {}, {}
    for p, s in d.get('b', []):
        p = float(p); s = float(s)
        if s == 0: bids.pop(p, None)
        else: bids[p] = s
    for p, s in d.get('a', []):
        p = float(p); s = float(s)
        if s == 0: asks.pop(p, None)
        else: asks[p] = s
    bb, ba = best()
    if bb is None or ba is None: continue
    mid = (bb + ba) / 2; mids_t.append(ts); mids.append(mid)
    if ts - last_scan >= 1000: scan(ts, bb, ba, mid); last_scan = ts
    # судьба активных плотностей
    for k in list(active):
        a = active[k]; side, p = k; book = asks if side == 'ask' else bids
        s = book.get(p, 0.0)
        at_top = (side == 'ask' and ba == p) or (side == 'bid' and bb == p)
        if at_top and a['top_t'] is None: a['top_t'] = ts; a['top_s'] = s
        crossed = (side == 'ask' and bb >= p) or (side == 'bid' and ba <= p) or (s == 0 and a['top_t'] is not None)
        if s == 0 or crossed or s < 0.05 * a['smax']:
            t1 = ts
            # сколько съели сделками на этой цене за время жизни
            i0 = np.searchsorted(tms, a['t0']); i1 = np.searchsorted(tms, t1 + 1000)
            sel = slice(i0, i1); hit = (tpx[sel] == p) & (tbuy[sel] if side == 'ask' else ~tbuy[sel])
            eaten = tsz[sel][hit].sum() / a['smax']
            beyond = (side == 'ask' and ba > p) or (side == 'bid' and bb < p)
            kind = 'съели' if (eaten >= 0.7 and a['top_t'] is not None) else ('сняли' if a['top_t'] is None or eaten < 0.3 else 'частично')
            if a['top_t'] is not None and a['top_t'] - a['t0'] >= 30_000: events.append(dict(sym=SYM, day=DAY, side=side, p=p, t0=a['t0'], ttop=a['top_t'], t1=t1, life=(t1 - a['t0']) / 1000, mult=a['mult'], usd=a['usd'], mins=a['mins'], dist0=a['dist0'], eaten=eaten, kind=kind, beyond=beyond))
            del active[k]
        elif not at_top and a['top_t'] is not None and ((side == 'ask' and bb < p and ba > p) or False):
            pass
    n += 1
# касания без съедения (устояла): плотность была на вершине, цена отошла назад ≥ 0.3% и плотность ещё стояла
mt = np.array(mids_t, dtype=np.int64); mp = np.array(mids, dtype=float)
def path(t, d, mid0):
    i = np.searchsorted(mt, t); out = {}
    for sec in (30, 60, 300, 900):
        j = np.searchsorted(mt, t + sec * 1000)
        seg = mp[i:j]
        if len(seg) == 0: out[f'r{sec}'] = np.nan; out[f'mfe{sec}'] = np.nan; out[f'mae{sec}'] = np.nan; continue
        out[f'r{sec}'] = d * (seg[-1] / mid0 - 1) * 100
        out[f'mfe{sec}'] = (d * (seg / mid0 - 1) * 100).max(); out[f'mae{sec}'] = (d * (seg / mid0 - 1) * 100).min()
    return out
def trade(t, d, mid0, tp, sl, trail_on=None, trail=None, H=900):
    i = np.searchsorted(mt, t); j = np.searchsorted(mt, t + H * 1000); seg = d * (mp[i:j] / mid0 - 1) * 100
    if len(seg) == 0: return np.nan
    best_ = -1e9
    for x in seg:
        if x <= -sl: return -sl
        if tp and x >= tp: return tp
        best_ = max(best_, x)
        if trail_on is not None and best_ >= trail_on and x <= best_ - trail: return x
    return seg[-1]
rows = []
for e in events:
    d = 1 if e['side'] == 'ask' else -1   # съели ask → цена вверх → лонг
    # отскок от плотности: вход при касании в обратную сторону, стоп 0.3% (за плотностью)
    i = np.searchsorted(mt, e['ttop'])
    if i < len(mt): e['fade_tp05'] = trade(e['ttop'], -d, mp[i], 0.5, 0.3); e['fade_tp03'] = trade(e['ttop'], -d, mp[i], 0.3, 0.3)
    i = np.searchsorted(mt, e['t1']); 
    if i >= len(mt): continue
    mid0 = mp[i]
    r = dict(e); r.update(path(e['t1'], d, mid0))
    for name, a in (('tp03_sl03', (0.3, 0.3)), ('tp05_sl03', (0.5, 0.3)), ('tp1_sl05', (1.0, 0.5)), ('trail', (None, 0.4, 0.3, 0.2))):
        r[name] = trade(e['t1'], d, mid0, *a)
    rows.append(r)
D = pd.DataFrame(rows); D.to_parquet(OUT, index=False)
st = np.array(STATS); print('макс. кратность уровня к медиане (по сканам):', {q: round(float(np.percentile(st, q)), 1) for q in (50, 90, 99, 99.9)}, 'сканов', len(st))
print(SYM, DAY, 'обновлений', n, 'событий', len(D), D.kind.value_counts().to_dict() if len(D) else '')
if len(D):
    for k in ('съели', 'частично', 'сняли'):
        x = D[D.kind == k]
        if len(x): print(k, len(x), 'пробой: r60', round(x.r60.mean(), 3), 'r300', round(x.r300.mean(), 3), 'трейл', round(x.trail.mean(), 3), 'tp0.5/sl0.3', round(x.tp05_sl03.mean(), 3), '| отскок tp0.5', round(x.fade_tp05.mean(), 3))
