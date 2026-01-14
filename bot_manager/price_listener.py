import asyncio
import json
import redis.asyncio as aioredis

class PriceSubscriber:
    def __init__(self, manager):
        self.manager = manager

    async def run(self):
        try:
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

                try:
                    data = json.loads(msg["data"])
                    symbol = data["symbol"]
                    price = float(data["price"])

                    # ⬇️ kluczowe: NIE await – to powinno być szybkie
                    self.manager.on_price(symbol.upper(), price)

                except (KeyError, ValueError, json.JSONDecodeError) as e:
                    print("⚠️ Bad price message:", msg["data"], e)
                    continue

                except Exception as e:
                    # bug w logice managera
                    print("🔥 Error in on_price:", e)

        except Exception as e:
            # redis padł / sieć / DNS / restart
            print("❌ PriceSubscriber crashed:", e)

            # opcjonalnie: restart po chwili
            await asyncio.sleep(2)
            await self.run()
