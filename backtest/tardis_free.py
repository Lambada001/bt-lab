# Бесплатные выборки Tardis: первый день каждого месяца 2024-01..2026-11 (без ключа).
# 1) ликвидации всех перпетуалов (PERPETUALS) Bybit и Binance Futures - как есть, сжато
# 2) стакан 25 уровней по 10 монетам -> поминутно: спред, глубина bid/ask в 0.5/1/2%, дисбаланс 5 и 20 уровней, microprice
import sys, io, gzip, time, urllib.request, concurrent.futures as cf, numpy as np, pandas as pd
EX = sys.argv[1]  # bybit | binance-futures
COINS = ['ARKUSDT', 'PORTALUSDT', 'ACEUSDT', 'ONGUSDT', 'RAREUSDT', 'MAGICUSDT', 'DEXEUSDT', 'LSKUSDT', 'API3USDT', 'CVCUSDT']
days = [f'{y}/{m:02d}/01' for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 11)]
def get(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=600).read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404): print('нет', e.code, u); return None
        except Exception as e: print('повтор', u, e)
        time.sleep(5 * (k + 1))
    return None
U = lambda typ, d, s: f'https://datasets.tardis.dev/v1/{EX}/{typ}/{d}/{s}.csv.gz'
liq = []
for d in days:
    raw = get(U('liquidations', d, 'PERPETUALS'))
    if raw:
        try: x = pd.read_csv(io.BytesIO(gzip.decompress(raw))); x['day'] = d; liq.append(x)
        except Exception as e: print('ликвидации пусто', d, e)
if liq: pd.concat(liq).to_parquet(f'tardis-liq-{EX}.parquet', index=False, compression='zstd'); print('ликвидации строк', sum(len(x) for x in liq))
def book(args):
    d, s = args; raw = get(U('book_snapshot_25', d, s))
    if not raw: return None
    try: b = pd.read_csv(io.BytesIO(gzip.decompress(raw)))
    except Exception as e: print('пусто', d, s, e); return None
    if b.empty: return None
    ts = b['timestamp'].astype(np.int64) // 1_000_000  # мкс -> с
    b['t'] = (ts // 60) * 60; b = b.groupby('t').tail(1)  # последний снимок минуты
    bp = np.stack([b[f'bids[{i}].price'].values for i in range(25)], 1).astype(float); bq = np.stack([b[f'bids[{i}].amount'].values for i in range(25)], 1).astype(float)
    ap = np.stack([b[f'asks[{i}].price'].values for i in range(25)], 1).astype(float); aq = np.stack([b[f'asks[{i}].amount'].values for i in range(25)], 1).astype(float)
    mid = (bp[:, 0] + ap[:, 0]) / 2
    def dep(p, q, pc, side): m = (p >= mid[:, None] * (1 - pc / 100)) if side == 'b' else (p <= mid[:, None] * (1 + pc / 100)); return np.nansum(np.where(m, p * q, 0), 1)
    o = pd.DataFrame({'sym': s, 't': b['t'].values, 'mid': mid, 'spread_bps': (ap[:, 0] / bp[:, 0] - 1) * 1e4,
                      'bid05': dep(bp, bq, 0.5, 'b'), 'ask05': dep(ap, aq, 0.5, 'a'), 'bid1': dep(bp, bq, 1, 'b'), 'ask1': dep(ap, aq, 1, 'a'), 'bid2': dep(bp, bq, 2, 'b'), 'ask2': dep(ap, aq, 2, 'a'),
                      'imb5': (bq[:, :5].sum(1) - aq[:, :5].sum(1)) / (bq[:, :5].sum(1) + aq[:, :5].sum(1)), 'imb20': (bq[:, :20].sum(1) - aq[:, :20].sum(1)) / (bq[:, :20].sum(1) + aq[:, :20].sum(1)),
                      'micro_bps': (((bp[:, 0] * aq[:, 0] + ap[:, 0] * bq[:, 0]) / (aq[:, 0] + bq[:, 0])) / mid - 1) * 1e4})
    return o
with cf.ThreadPoolExecutor(2) as ex: res = [r for r in ex.map(book, [(d, s) for d in days for s in COINS]) if r is not None]
if res: pd.concat(res).to_parquet(f'tardis-book-{EX}.parquet', index=False, compression='zstd'); print('стакан строк', sum(len(r) for r in res))
