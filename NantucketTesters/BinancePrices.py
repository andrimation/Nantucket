import threading
import random
from binance import ThreadedWebsocketManager

BINANCE_API_KEY = ""      # niepotrzebny do publicznych streamów
BINANCE_API_SECRET = ""


class BinancePriceStream:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.prices: dict[str, float] = {}

        self._twm = ThreadedWebsocketManager(
            api_key=BINANCE_API_KEY,
            api_secret=BINANCE_API_SECRET
        )
        self._twm.start()

        # 🔥 Oficjalny stream wszystkich miniTickerów
        self._twm.start_miniticker_socket(
            callback=self._handle_miniticker
        )

    # Callback z Binance
    def _handle_miniticker(self, msg):
        """
        msg = {
            'e': '24hrMiniTicker',
            'E': 123456789,
            's': 'BTCUSDT',
            'c': '42137.12',
            ...
        }
        """
        if not msg or "s" not in msg or "c" not in msg:
            return

        symbol = msg["s"]

        # tylko USDT / USDC
        if not (symbol.endswith("USDT") or symbol.endswith("USDC")):
            return

        try:
            self.prices[symbol] = float(msg["c"])
        except ValueError:
            pass

    # PUBLIC API – identyczne jak u Ciebie
    def get_random_usd_pair_price(self):
        if not self.prices:
            raise RuntimeError("Binance price cache not ready yet")

        symbol = random.choice(list(self.prices.keys()))
        return {
            "symbol": symbol,
            "price": self.prices[symbol]
        }

# 🔥 singleton
binance_price_stream = BinancePriceStream()