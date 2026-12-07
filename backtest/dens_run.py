import sys, subprocess, pandas as pd, glob, os
K, NS = int(sys.argv[1]), int(sys.argv[2])
SYMS = 'WIFUSDT ENAUSDT ORDIUSDT DOGEUSDT XRPUSDT ADAUSDT AVAXUSDT LINKUSDT SUIUSDT APTUSDT ARBUSDT OPUSDT NEARUSDT INJUSDT TIAUSDT SEIUSDT FETUSDT WLDUSDT ONDOUSDT JUPUSDT PENDLEUSDT LDOUSDT AAVEUSDT CRVUSDT TONUSDT NOTUSDT 1000PEPEUSDT HBARUSDT FILUSDT DOTUSDT LTCUSDT BCHUSDT ETCUSDT TRXUSDT ATOMUSDT STRKUSDT GALAUSDT SANDUSDT RUNEUSDT TAOUSDT'.split()
DAYS = [str(d.date()) for d in pd.date_range('2025-07-05', '2026-11-25', periods=20)]
jobs = [(s, d) for s in SYMS for d in DAYS][K::NS]
for s, d in jobs:
    out = f'd-{s}-{d}.parquet'
    subprocess.run(['python3', 'backtest/dens.py', s, d, out], timeout=1500)
parts = [pd.read_parquet(f) for f in glob.glob('d-*.parquet') if os.path.getsize(f) > 0]
parts = [p for p in parts if len(p)]
(pd.concat(parts) if parts else pd.DataFrame()).to_parquet(f'part-{K}.parquet', index=False)
