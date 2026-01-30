import asyncio
import json
import redis.asyncio as aioredis
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True, slots=True)
class Candle15m:
    open_time: int
    close_time: int
    open: np.float64
    high: np.float64
    low: np.float64
    close: np.float64
    volume: np.float64

    @staticmethod
    def from_dict(data: dict) -> "Candle15m":
        return Candle15m(
            open_time=data["open_time"],
            close_time=data["close_time"],
            open=np.float64(data["open"]),
            high=np.float64(data["high"]),
            low=np.float64(data["low"]),
            close=np.float64(data["close"]),
            volume=np.float64(data["volume"]),
        )

class Candle15mSubscriber:
    def __init__(self, manager):
        self.manager = manager

    async def run(self):
        try:
            redis = await aioredis.from_url(
                "redis://redis:6379",
                decode_responses=True
            )

            pubsub = redis.pubsub()
            await pubsub.subscribe("candles:15m")
            print("✅ Subscribed to candles:15m")

            async for msg in pubsub.listen():
                if msg["type"] != "message":
                    continue

                try:
                    data = json.loads(msg["data"])
                    symbol = data["symbol"].upper()
                    candle = Candle15m.from_dict(data)

                    # ⬇️ TU WRĘCZ MUSI BYĆ szybkie i synchroniczne
                    print("data candle 15 listener",data)
                    if symbol == "BTCUSDC":
                        self.manager.on_candle_15m(symbol, candle)

                except (KeyError, ValueError, json.JSONDecodeError) as e:
                    print("⚠️ Bad candle message:", msg["data"], e)
                    continue

                except Exception as e:
                    print("🔥 Error in on_candle_15m:", e)

        except Exception as e:
            print("❌ Candle15mSubscriber crashed:", e)
            await asyncio.sleep(2)
            await self.run()
