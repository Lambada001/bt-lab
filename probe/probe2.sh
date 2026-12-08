curl -s -A "Mozilla/5.0" "https://api-manager.upbit.com/api/v1/announcements?os=web&page=1&per_page=5&category=trade" | head -c 1500; echo
curl -s -A "Mozilla/5.0" "https://api-manager.upbit.com/api/v1/announcements?os=web&page=1&per_page=5&category=all" | head -c 800; echo
curl -s "https://api.upbit.com/v1/market/all?isDetails=false" | head -c 300; echo
curl -s "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard" | head -c 600; echo
curl -s -X POST https://api.hyperliquid.xyz/info -H 'Content-Type: application/json' -d '{"type":"candleSnapshot","req":{"coin":"BTC","interval":"1h","startTime":1672531200000,"endTime":1672617600000}}' | head -c 300; echo
curl -s "https://api.mexc.com/api/v3/klines?symbol=BTCUSDT&interval=60m&startTime=1672531200000&limit=2" | head -c 300; echo
curl -s "https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=1H&after=1672531200000&limit=2" | head -c 300; echo
curl -s "https://api.gateio.ws/api/v4/futures/usdt/candlesticks?contract=BTC_USDT&interval=1h&from=1672531200&to=1672538400" | head -c 300; echo
curl -s "https://api.kucoin.com/api/v1/market/candles?type=1hour&symbol=BTC-USDT&startAt=1672531200&endAt=1672538400" | head -c 300; echo
curl -s "https://api.llama.fi/emissions" | head -c 300; echo
curl -s "https://api.llama.fi/emission/arbitrum" | head -c 300; echo
