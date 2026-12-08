# OKX USDT-перпы: часовые свечи и открытый интерес, 2024-01 … сейчас (08.12.2026)
import sys, json, time, urllib.request, pandas as pd, numpy as np
K, NS, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
T0 = int(pd.Timestamp('2024-01-01', tz='UTC').timestamp() * 1000)
def J(u):
    for k in range(5):
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'bt'}), timeout=30).read())
            if j.get('code') == '0': return j['data']
            if j.get('code') in ('50011',): time.sleep(2); continue
            return None
        except Exception: time.sleep(1.5 * (k + 1))
    return None
ins = J('https://www.okx.com/api/v5/public/instruments?instType=SWAP') or []
syms = sorted(x['instId'] for x in ins if x.get('settleCcy') == 'USDT' and x.get('ctType') == 'linear')[K::NS]
rows = []; log = []
for s in syms:
    C = {}; after = ''
    for _ in range(400):
        d = J(f'https://www.okx.com/api/v5/market/history-candles?instId={s}&bar=1H&limit=100' + (f'&after={after}' if after else '')); time.sleep(0.12)
        if not d: break
        for r in d: C[int(r[0])] = (float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]))
        mn = min(int(r[0]) for r in d); after = str(mn)
        if mn <= T0 or len(d) < 100: break
    O = {}; end = ''
    for _ in range(400):
        d = J(f'https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-history?instId={s}&period=1H&limit=100' + (f'&end={end}' if end else '')); time.sleep(0.25)
        if not d: break
        for r in d: O[int(r[0])] = float(r[3])  # OI в $ (USD)
        mn = min(int(r[0]) for r in d); end = str(mn - 1)
        if mn <= T0 or len(d) < 100: break
    for t, v in C.items():
        if t >= T0: rows.append((s.replace('-USDT-SWAP', 'USDT'), t // 1000, *v, O.get(t + 3600_000, np.nan)))
    log.append(f'{s}: свечей {len(C)}, OI {len(O)}' + (f' с {pd.to_datetime(min(O), unit="ms")}' if O else '')); print(log[-1], flush=True)
D = pd.DataFrame(rows, columns=['sym', 't', 'o', 'h', 'l', 'c', 'qv', 'oiv'])
for c in ['o', 'h', 'l', 'c', 'qv', 'oiv']: D[c] = D[c].astype(np.float32)
D.to_parquet(OUT + '.parquet', index=False); open(OUT + '.log', 'w').write('\n'.join(log))
