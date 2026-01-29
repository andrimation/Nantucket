import asyncio
import json
import websockets
import redis.asyncio as aioredis


class GlobalMiniTickerFeeder:
    def __init__(self, redis):
        self.redis = redis

    async def run_tickers(self):
        url = "wss://stream.binance.com:9443/ws/!miniTicker@arr"

        while True:
            try:
                async with websockets.connect(
                    url,
                    ping_interval=20,
                    ping_timeout=20
                ) as ws:
                    async for message in ws:
                        data = json.loads(message)
                        for entry in data:
                            symbol = entry["s"].lower()
                            price = float(entry["c"])

                            await self.redis.publish(
                                "prices",
                                json.dumps({
                                    "symbol": symbol,
                                    "price": price
                                })
                            )
            except Exception as e:
                print("Ticker WS error, reconnecting:", e)
                await asyncio.sleep(2)

    async def run_klines_15m(self):
        url = "wss://stream.binance.com:9443/ws/btcusdc@kline_1m"

        while True:
            try:
                async with websockets.connect(
                    url,
                    ping_interval=20,
                    ping_timeout=20
                ) as ws:
                    async for message in ws:
                        print(message)
                        data = json.loads(message)
                        for entry in data:
                            symbol = entry["s"].upper()
                            k = entry["k"]

                            # interesuje nas tylko zamknięta świeca
                            if not k["x"]:
                                continue

                            candle = {
                                "symbol": symbol,
                                "interval": "1m",
                                "open_time": k["t"],
                                "close_time": k["T"],
                                "open": float(k["o"]),
                                "high": float(k["h"]),
                                "low": float(k["l"]),
                                "close": float(k["c"]),
                                "volume": float(k["v"])
                            }

                            await self.redis.publish(
                                "candles:1m",
                                json.dumps(candle)
                            )
            except Exception as e:
                print("Kline WS error, reconnecting:", e)
                await asyncio.sleep(2)

    async def run(self):
        await asyncio.gather(
            self.run_tickers(),
            self.run_klines_15m()
        )


async def main():
    redis = await aioredis.from_url(
        "redis://redis:6379",
        decode_responses=True
    )

    feeder = GlobalMiniTickerFeeder(redis)
    await feeder.run()


asyncio.run(main())
