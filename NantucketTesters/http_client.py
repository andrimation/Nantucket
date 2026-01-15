import httpx
import asyncio

# ile requestów jednocześnie MA PRAWO iść z tego kontenera
MAX_CONCURRENT_REQUESTS = 50

# semaphore chroni backend + DNS + sockety
HTTP_SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

# limity połączeń (ważne!)
LIMITS = httpx.Limits(
    max_connections=200,            # total open connections
    max_keepalive_connections=50    # keep-alive pool
)

TIMEOUT = httpx.Timeout(
    connect=5.0,
    read=10.0,
    write=10.0,
    pool=10.0,
)

# globalny klient (per kontener / per proces)
http_client: httpx.AsyncClient | None = None


async def get_http_client() -> httpx.AsyncClient:
    global http_client
    if http_client is None:
        http_client = httpx.AsyncClient(
            limits=LIMITS,
            timeout=TIMEOUT,
            http2=False,      # między kontenerami NIE trzeba http2
            verify=False      # bo używasz http://bot_manager:9001
        )
    return http_client

async def http_get(url: str, **kwargs):
    client = await get_http_client()
    async with HTTP_SEMAPHORE:
        return await client.get(url, **kwargs)


async def http_post(url: str, **kwargs):
    client = await get_http_client()
    async with HTTP_SEMAPHORE:
        return await client.post(url, **kwargs)