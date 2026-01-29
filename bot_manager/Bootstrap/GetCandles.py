import aiohttp
from collections import deque
from typing import Dict

from ..price_listener_15m import Candle15m

BINANCE_REST = "https://api.binance.com"
INTERVAL = "15m"
CANDLE_LIMIT = 500

async def bootstrap_all_15m_candles() -> Dict[str, deque]:
    """
    Pobiera 500 ostatnich świec 15m dla wszystkich par USDT/USDC.
    Zwraca: dict[symbol -> deque[Candle15m]]
    """

    candle_queues: Dict[str, deque] = {}

    async with aiohttp.ClientSession() as session:
        # 1️⃣ Lista symboli
        async with session.get(
            f"{BINANCE_REST}/api/v3/exchangeInfo",
            timeout=15
        ) as resp:
            resp.raise_for_status()
            exchange_info = await resp.json()

        symbols = [
            s["symbol"]
            for s in exchange_info["symbols"]
            if s["status"] == "TRADING"
            and s["quoteAsset"] in ("USDT", "USDC")
        ]

        # 2️⃣ Pobierz świece dla każdej pary
        for symbol in symbols:
            params = {
                "symbol": symbol,
                "interval": INTERVAL,
                "limit": CANDLE_LIMIT,
            }

            async with session.get(
                f"{BINANCE_REST}/api/v3/klines",
                params=params,
                timeout=15
            ) as resp:
                resp.raise_for_status()
                klines = await resp.json()

            queue = deque(maxlen=CANDLE_LIMIT)

            for k in klines:
                candle = Candle15m(
                    open_time=k[0],
                    close_time=k[6],
                    open=float(k[1]),
                    high=float(k[2]),
                    low=float(k[3]),
                    close=float(k[4]),
                    volume=float(k[5]),
                )
                queue.append(candle)

            # 3️⃣ Usuń ostatnią świecę jeśli jest niezamknięta
            if klines:
                last = klines[-1]
                expected_close = last[0] + 15 * 60 * 1000
                if last[6] < expected_close:
                    queue.pop()

            candle_queues[symbol] = queue

    return candle_queues
