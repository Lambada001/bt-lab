# Список монет для бэктеста: есть фьючерс Bybit (архив) и спот Binance (USDT), оборот примерно в диапазоне бота (10–300M$ на фьючерсе Bybit).
import json, re, sys, urllib.request, concurrent.futures as cf
REF = sys.argv[1]  # день для оценки оборота
NSHARD = int(sys.argv[2])
def get(u, t=60):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=t).read()
by = set(re.findall(r'href="([A-Z0-9]+USDT)/"', get('https://public.bybit.com/trading/').decode()))
ex = json.loads(get('https://data-api.binance.vision/api/v3/exchangeInfo?permissions=SPOT'))
bn = {s['symbol'] for s in ex['symbols'] if s['status'] == 'TRADING' and s['quoteAsset'] == 'USDT'}
skip = {'BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'FDUSDUSDT', 'TUSDUSDT', 'USDEUSDT', 'EURUSDT', 'XAUTUSDT', 'PAXGUSDT', 'USD1USDT', 'BFUSDUSDT'}
cand = sorted((by & bn) - skip)
def size(s):
    try:
        r = urllib.request.urlopen(urllib.request.Request(f'https://public.bybit.com/trading/{s}/{s}{REF}.csv.gz', method='HEAD', headers={'User-Agent': 'bt'}), timeout=30)
        return s, int(r.headers.get('Content-Length', 0))
    except Exception:
        return s, 0
with cf.ThreadPoolExecutor(32) as ex_:
    sizes = dict(ex_.map(size, cand))
# грубо по размеру дневного файла: SOL (~2.5 млрд$) ≈ 13 МБ → 300M$ ≈ 1.6 МБ, 10M$ ≈ 50 КБ; берём с запасом, точный фильтр по обороту — в build.py
uni = sorted([s for s, z in sizes.items() if 25_000 <= z <= 30_000_000], key=lambda s: -sizes[s])  # точный фильтр 10–300M$ — по обороту в build/analyze
shards = [uni[i::NSHARD] for i in range(NSHARD)]
json.dump({'all': uni, 'sizes': {s: sizes[s] for s in uni}, 'cand': len(cand)}, open('universe.json', 'w'))
print(f'кандидатов {len(cand)}, в диапазоне {len(uni)}', file=sys.stderr)
SEGS = [x.split(':') for x in sys.argv[3].split(',')] if len(sys.argv) > 3 and sys.argv[3] else [[None, None]]
print(json.dumps([{'shard': f'{k}-{i}', 'syms': ','.join(sh), 'd0': a, 'd1': b} for k, (a, b) in enumerate(SEGS) for i, sh in enumerate(shards)]))
