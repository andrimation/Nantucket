import time
import hmac
import hashlib
import requests
import httpx
from cryptography.fernet import Fernet
import os

async def check_if_binance_api_key_correct(apiPublic: str, apiSecret: str) -> bool:
    try:
        timestamp = int(time.time() * 1000)
        query = f"timestamp={timestamp}"

        signature = hmac.new(apiSecret.encode(),query.encode(),hashlib.sha256).hexdigest()
        url = "https://api.binance.com/api/v3/account"
        headers = {"X-MBX-APIKEY": apiPublic}
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                url,
                headers=headers,
                params={
                    "timestamp": timestamp,
                    "signature": signature
                }
            )

        return resp.status_code == 200

    except Exception as e:
        print("Binance API key check error:", e)
        return False

fernet = Fernet(os.environ["API_MASTER_KEY"])

def encrypt(text: str) -> str:
    try:
        return fernet.encrypt(text.encode()).decode()
    except:
        return ""


def decrypt(token: str) -> str:
    try:
        return fernet.decrypt(token.encode()).decode()
    except:
        return ""