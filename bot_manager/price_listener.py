import asyncio
import json
import redis.asyncio as aioredis

class PriceSubscriber:
    def __init__(self, manager):
        self.manager = manager

    async def run(self):
        redis = await aioredis.from_url(
            "redis://redis:6379",
            decode_responses=True
        )

        pubsub = redis.pubsub()
        await pubsub.subscribe("prices")
        print("✅ Subscribed to prices")

        async for msg in pubsub.listen():
            if msg["type"] != "message":
                continue

            data = json.loads(msg["data"])
            symbol = data["symbol"]
            price = float(data["price"])

            self.manager.on_price(symbol.upper(), price)
