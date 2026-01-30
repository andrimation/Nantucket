import aiohttp
import asyncio
from collections import deque
from datetime import datetime

from price_listener_15m import Candle15m

BINANCE_REST = "https://api.binance.com"
SYMBOL = "BTCUSDC"
INTERVAL = "15m"
CANDLE_MS = 15 * 60 * 1000
PER_REQUEST_LIMIT = 1000  # hard limit Binance

async def bootstrap_btcusdc_15m_candles(
    since_date: datetime,
    max_candles: int = 10_000,
) -> deque[Candle15m]:
    """
    Pobiera ZAMKNIĘTE świece 15m BTCUSDC od since_date do teraz
    i zwraca deque[Candle15m] o maxlen=max_candles
    """

    since_ms = int(since_date.timestamp() * 1000)
    now_ms = int(datetime.utcnow().timestamp() * 1000)

    queue: deque[Candle15m] = deque(maxlen=max_candles)

    print(
        f"⏳ Bootstrap BTCUSDC 15m od {since_date.isoformat()} "
        f"(max {max_candles} świec)"
    )

    async with aiohttp.ClientSession() as session:
        while since_ms < now_ms and len(queue) < max_candles:
            params = {
                "symbol": SYMBOL,
                "interval": INTERVAL,
                "limit": PER_REQUEST_LIMIT,
                "startTime": since_ms,
            }

            async with session.get(
                f"{BINANCE_REST}/api/v3/klines",
                params=params,
                timeout=20
            ) as resp:
                resp.raise_for_status()
                klines = await resp.json()

            if not klines:
                break

            for k in klines:
                open_time = k[0]
                close_time = open_time + CANDLE_MS

                # ❗ tylko ZAMKNIĘTE świece
                if close_time > now_ms:
                    continue

                candle = Candle15m(
                    open_time=open_time,
                    close_time=close_time,
                    open=float(k[1]),
                    high=float(k[2]),
                    low=float(k[3]),
                    close=float(k[4]),
                    volume=float(k[5]),
                )
                queue.append(candle)

                if len(queue) >= max_candles:
                    break

            # przesuwamy since na kolejną świecę
            last_open = klines[-1][0]
            since_ms = last_open + CANDLE_MS

            await asyncio.sleep(0.2)  # safety rate-limit

    if len(queue) < max_candles * 0.9:
        raise RuntimeError(
            f"Bootstrap BTCUSDC: za mało świec ({len(queue)})"
        )

    print(f"✅ Bootstrap OK: {len(queue)} świec")

    return queue