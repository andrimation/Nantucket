import asyncio
import json
import websockets
import redis.asyncio as aioredis

class GlobalMiniTickerFeeder:
    def __init__(self, redis):
        self.redis = redis

    async def run(self):
        url = "wss://stream.binance.com:9443/ws/!miniTicker@arr"

        while True:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                    async for message in ws:
                        data = json.loads(message)
                        for entry in data:
                            symbol = entry["s"].lower()
                            price = float(entry["c"])
                            # 🔥 publikacja do Redis Pub/Sub
                            await self.redis.publish("prices", json.dumps({
                                "symbol": symbol,
                                "price": price
                            }))
            except Exception as e:
                print("WS error, reconnecting:", e)
                await asyncio.sleep(2)

async def main():
    redis = await aioredis.from_url("redis://redis:6379", decode_responses=True)
    feeder = GlobalMiniTickerFeeder(redis)
    await feeder.run()

asyncio.run(main())