# Сделки Binance (aggTrades, spot и USDT-M) за месяц по m1_universe.txt -> поминутно:
# buy_usd, sell_usd, n (число агрегированных сделок), big_buy/big_sell (сделки от 10k$), max_trade_usd. Файл aggtr-{market}-{YYYY-MM}.parquet
import sys, os, zipfile, urllib.request, time, tempfile, concurrent.futures as cf, numpy as np, pandas as pd
MK, M = sys.argv[1], sys.argv[2]
syms = open('backtest/m1_universe.txt').read().strip().split(',')
BASE = 'https://data.binance.vision/data/' + ('spot' if MK == 'spot' else 'futures/um')
BIG = 10_000
def dl(u, path, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=300) as r, open(path, 'wb') as f:
                while True:
                    b = r.read(1 << 22)
                    if not b: break
                    f.write(b)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 404: return False
        except Exception: pass
        time.sleep(5 * (k + 1))
    return False
def one(sym):
    fs = sym if MK == 'spot' else sym  # тот же тикер; монеты с префиксом 1000 на фьючерсах отдельно не ищем
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.zip'); tmp.close()
    try:
        if not dl(f'{BASE}/monthly/aggTrades/{fs}/{fs}-aggTrades-{M}.zip', tmp.name): return None
        z = zipfile.ZipFile(tmp.name); parts = []
        with z.open(z.namelist()[0]) as fh:
            first = True
            for ch in pd.read_csv(fh, header=None, chunksize=4_000_000, usecols=[1, 2, 5, 6], dtype=str):
                if first and not ch.iloc[0, 0].replace('.', '', 1).isdigit(): ch = ch.iloc[1:]
                first = False
                p = ch[1].astype(np.float64).values; q = ch[2].astype(np.float64).values; t = ch[5].astype(np.int64).values
                bm = ch[6].astype(str).str.lower().str.startswith('t').values
                t = np.where(t > 10**14, t // 1000, t)  # мкс -> мс
                usd = p * q; m = (t // 60000) * 60
                d = pd.DataFrame({'t': m, 'buy': np.where(bm, 0, usd), 'sell': np.where(bm, usd, 0), 'n': 1,
                                  'bb': np.where((~bm) & (usd >= BIG), usd, 0), 'bs': np.where(bm & (usd >= BIG), usd, 0), 'mx': usd})
                parts.append(d.groupby('t').agg(buy=('buy', 'sum'), sell=('sell', 'sum'), n=('n', 'sum'), bb=('bb', 'sum'), bs=('bs', 'sum'), mx=('mx', 'max')))
        a = pd.concat(parts).groupby(level=0).agg({'buy': 'sum', 'sell': 'sum', 'n': 'sum', 'bb': 'sum', 'bs': 'sum', 'mx': 'max'}).reset_index()
        for c in ['buy', 'sell', 'bb', 'bs', 'mx']: a[c] = a[c].astype(np.float32)
        a['n'] = a.n.astype(np.int32); a.insert(0, 'sym', sym); return a
    except Exception as e:
        print(sym, 'ошибка', e); return None
    finally:
        os.unlink(tmp.name)
with cf.ThreadPoolExecutor(4) as ex: res = [r for r in ex.map(one, syms) if r is not None]
df = pd.concat(res, ignore_index=True); df['sym'] = df.sym.astype('category')
df.rename(columns={'buy': 'buy_usd', 'sell': 'sell_usd', 'bb': 'big_buy_usd', 'bs': 'big_sell_usd', 'mx': 'max_trade_usd'}, inplace=True)
df.to_parquet(f'aggtr-{MK}-{M}.parquet', index=False, compression='zstd')
print(MK, M, 'монет', df.sym.nunique(), 'из', len(syms), 'строк', len(df))
