# 15.12.2026: данные вокруг сигналов (только для исследований).
# upbit: минутные свечи Upbit KRW за -3ч..+12ч вокруг сигнала.  bybit: сделки Bybit фьючерсов (архив public.bybit.com) -> покупки/продажи в $ по минутам, то же окно.
import sys, io, gzip, time, json, datetime as dt, urllib.request, urllib.error
import pandas as pd, numpy as np
MODE, K, NS = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
S = pd.read_csv('backtest/research_signals.csv', sep=';')
def get(u, tries=4, raw=False):
    for k in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'accept': 'application/json'}), timeout=60).read()
            return r if raw else json.loads(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): return e.code
            time.sleep(2 * (k + 1))
        except Exception: time.sleep(2 * (k + 1))
    return None
log = open(f'research-{MODE}-{K}.log', 'w')
if MODE in ('upbit', 'bithumb'):
    HOST = 'https://api.upbit.com' if MODE == 'upbit' else 'https://api.bithumb.com'
    mk = get(f'{HOST}/v1/market/all'); krw = {m['market'].split('-')[1] for m in mk if m['market'].startswith('KRW-')} if isinstance(mk, list) else set()
    log.write(f'KRW рынков {len(krw)}\n'); rows = []
    sub = S[S.sym.str.replace('USDT', '', regex=False).isin(krw)].iloc[K::NS]
    for r in sub.itertuples():
        c = r.sym.replace('USDT', ''); to = r.t0 + 12 * 3600; lim = r.t0 - 3 * 3600
        while to > lim:
            iso = dt.datetime.utcfromtimestamp(to).strftime('%Y-%m-%dT%H:%M:%S')
            j = get(f'{HOST}/v1/candles/minutes/1?market=KRW-{c}&to={iso}&count=200')
            if not isinstance(j, list) or not j: break
            for x in j:
                t = int(pd.Timestamp(x['candle_date_time_utc'], tz='UTC').timestamp())
                if t >= lim: rows.append((r.sym, r.t0, r.st, t, x['opening_price'], x['high_price'], x['low_price'], x['trade_price'], x['candle_acc_trade_price']))
            to = min(int(pd.Timestamp(x['candle_date_time_utc'], tz='UTC').timestamp()) for x in j); time.sleep(0.13)
    pd.DataFrame(rows, columns=['sym', 't0', 'st', 't', 'o', 'h', 'l', 'c', 'krw']).drop_duplicates().to_parquet(f'research-{MODE}-{K}.parquet', index=False)
    log.write(f'сигналов {len(sub)}, строк {len(rows)}\n')
else:
    S['d0'] = pd.to_datetime(S.t0 - 3 * 3600, unit='s').dt.date; S['d1'] = pd.to_datetime(S.t0 + 12 * 3600, unit='s').dt.date
    days = sorted({(r.sym, d) for r in S.itertuples() for d in {r.d0, r.d1}})[K::NS]
    win = S.groupby('sym').t0.apply(list).to_dict(); out = []; bad = 0
    for i, (s, d) in enumerate(days):
        raw = get(f'https://public.bybit.com/trading/{s}/{s}{d}.csv.gz', raw=True)
        if not isinstance(raw, bytes):
            bad += 1; log.write(f'{s} {d}: {raw}\n')
            if i == 7 and bad == 8: log.write('архив недоступен\n'); break
            continue
        x = pd.read_csv(io.BytesIO(gzip.decompress(raw)), usecols=['timestamp', 'side', 'size', 'price'])
        x['t'] = (x.timestamp.astype(float) // 60 * 60).astype(int); x['usd'] = x['size'] * x['price']
        keep = np.zeros(len(x), bool)
        for t0 in win[s]: keep |= (x.t.values >= t0 - 3 * 3600) & (x.t.values <= t0 + 12 * 3600)
        x = x[keep]
        if not len(x): continue
        g = x.groupby(['t', 'side']).usd.sum().unstack(fill_value=0).reindex(columns=['Buy', 'Sell'], fill_value=0)
        big = x[x.usd >= 10000].groupby(['t', 'side']).usd.sum().unstack(fill_value=0).reindex(columns=['Buy', 'Sell'], fill_value=0)
        o = pd.DataFrame({'t': g.index, 'buy': g['Buy'].values, 'sell': g['Sell'].values}); o['sym'] = s
        o['big_buy'] = big['Buy'].reindex(g.index, fill_value=0).values
        o['big_sell'] = big['Sell'].reindex(g.index, fill_value=0).values
        out.append(o)
    if out: pd.concat(out).to_parquet(f'research-bybit-{K}.parquet', index=False)
    log.write(f'дней {len(days)}, ошибок {bad}\n')
log.close()
