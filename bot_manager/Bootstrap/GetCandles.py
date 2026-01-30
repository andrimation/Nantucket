import aiohttp
from collections import deque

from price_listener_15m import Candle15m

BINANCE_REST = "https://api.binance.com"
INTERVAL = "15m"
CANDLE_LIMIT = 10000
SYMBOL = "BTCUSDC"


async def bootstrap_btcusdc_15m_candles() -> deque[Candle15m]:
    """
    Pobiera 500 ostatnich ZAMKNIĘTYCH świec 15m dla BTCUSDC.
    Zwraca: deque[Candle15m] o maxlen=500
    """

    async with aiohttp.ClientSession() as session:
        params = {
            "symbol": SYMBOL,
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

    # usuń ostatnią świecę jeśli jest niedomknięta
    if klines:
        last = klines[-1]
        expected_close = last[0] + 15 * 60 * 1000
        if last[6] < expected_close:
            queue.pop()

    # sanity check — MUSI być 500 lub 499 jeśli Binance akurat przyciął
    if len(queue) < CANDLE_LIMIT - 1:
        raise RuntimeError(
            f"Bootstrap BTCUSDC: za mało świec ({len(queue)})"
        )

    print("ilosc swiec: ",len(queue))

    return queue
