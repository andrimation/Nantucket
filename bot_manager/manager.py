import asyncio

workers = {}
user_configs = {}  # np. {"andrimation": {"message": "Hello!"}}

async def worker_loop(username: str):
    print(f"[{username}] Worker started")
    while True:
        msg = user_configs.get(username, {}).get("message", "...")
        print(f"[{username}] {msg}")
        await asyncio.sleep(2)


def start_worker(username: str):
    if username in workers:
        return

    task = asyncio.create_task(worker_loop(username))
    workers[username] = task
    print(f"[{username}] worker started")


def stop_worker(username: str):
    if username in workers:
        workers[username].cancel()
        del workers[username]
        print(f"[{username}] worker stopped")


def update_message(username: str, msg: str):
    if username not in user_configs:
        user_configs[username] = {}

    user_configs[username]["message"] = msg
    print(f"[{username}] message updated → {msg}")