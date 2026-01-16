import requests
import random
import datetime
from http_client import http_get,http_post

BINANCE_API = "https://api.binance.com"

class BinanceData:

    def __init__(self):
        self.symbols = {}

    async def get_random_usd_pair_price(self):
        # 1️⃣ Pobierz wszystkie pary
        if datetime.datetime.now().minute % 3 == 0:
            exchange_info = await http_get(f"{BINANCE_API}/api/v3/exchangeInfo").json()

        self.symbols = [
            s["symbol"]
            for s in exchange_info["symbols"]
            if s["status"] == "TRADING"
            and (s["quoteAsset"] == "USDT" or s["quoteAsset"] == "USDC")
            and s["isSpotTradingAllowed"]
        ]

        if not self.symbols:
            raise Exception("No USDT/USDC pairs found")

        # 2️⃣ Wylosuj jedną parę
        pair = random.choice(self.symbols)

        # 3️⃣ Pobierz aktualną cenę
        price_data = await http_get(
            f"{BINANCE_API}/api/v3/ticker/price",
            params={"symbol": pair}
        )

        price = float(price_data.json()["price"])
        print(price)
        return {
            "symbol": pair,
            "price": price
        }

binanceDataObj = BinanceData()