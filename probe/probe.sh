set -x
A=https://api.cryptohftdata.com/v1
for d in 2023-06-01T12:00:00Z 2024-06-01T12:00:00Z 2025-01-01T12:00:00Z 2025-06-01T12:00:00Z 2025-12-01T12:00:00Z; do curl -s "$A/status?as_of=$d&lookback_hours=1" | head -c 1500; echo; done
curl -s "$A/symbol-counts?exchange=binance_futures&exchange=bybit_futures&exchange=okx_futures&exchange=bitget_futures&exchange=hyperliquid_futures&exchange=binance_spot&data_type=liquidations&data_type=open_interest&data_type=trades&data_type=orderbook&data_type=mark_price" | head -c 3000; echo
curl -s "$A/symbols?exchange=binance_futures&data_type=liquidations" | head -c 600; echo
for f in binance_futures/2025-06-01/12/BTCUSDT_liquidations.parquet binance_futures/2024-06-01/12/BTCUSDT_liquidations.parquet bybit_futures/2025-06-01/12/BTCUSDT_liquidations.parquet binance_futures/2025-06-01/12/BTCUSDT_open_interest.parquet; do curl -sL -o /tmp/x.parquet -w "%{http_code} %{size_download}\n" "$A/download?file=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1],safe=''))" $f)"; python3 -c "import pandas as pd;d=pd.read_parquet('/tmp/x.parquet');print(d.shape);print(d.head(3).T)" 2>&1 | head -20; done
# DefiLlama stablecoins
curl -s "https://stablecoins.llama.fi/stablecoincharts/all?stablecoin=1" | head -c 300; echo
# Deribit DVOL
curl -s "https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&start_timestamp=1609459200000&end_timestamp=1612137600000&resolution=86400" | head -c 300; echo
# Binance liquidationSnapshot
for m in 2023-06 2024-06; do curl -s -o /dev/null -w "liq $m %{http_code}\n" "https://data.binance.vision/data/futures/um/daily/liquidationSnapshot/BTCUSDT/BTCUSDT-liquidationSnapshot-$m-01.zip"; done
curl -s -o /dev/null -w "hyperliquid %{http_code}\n" -X POST https://api.hyperliquid.xyz/info -H 'Content-Type: application/json' -d '{"type":"meta"}'
curl -s "https://api.bitget.com/api/v2/mix/market/history-candles?symbol=BTCUSDT&productType=usdt-futures&granularity=1H&endTime=1640995200000&limit=2" | head -c 300; echo
curl -s "https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&from=1640995200&interval=1h&limit=2" | head -c 300; echo
