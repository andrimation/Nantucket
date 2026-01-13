import requests
import random

BINANCE_API = "https://api.binance.com"

def get_random_usd_pair_price():
    # 1️⃣ Pobierz wszystkie pary
    exchange_info = requests.get(f"{BINANCE_API}/api/v3/exchangeInfo").json()

    symbols = [
        s["symbol"]
        for s in exchange_info["symbols"]
        if s["status"] == "TRADING"
        and (s["quoteAsset"] == "USDT" or s["quoteAsset"] == "USDC")
        and s["isSpotTradingAllowed"]
    ]

    if not symbols:
        raise Exception("No USDT/USDC pairs found")

    # 2️⃣ Wylosuj jedną parę
    pair = random.choice(symbols)

    # 3️⃣ Pobierz aktualną cenę
    price_data = requests.get(
        f"{BINANCE_API}/api/v3/ticker/price",
        params={"symbol": pair}
    ).json()

    price = float(price_data["price"])

    return {
        "symbol": pair,
        "price": price
    }