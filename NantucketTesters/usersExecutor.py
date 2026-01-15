import threading
import time
import os
from NantucketTestClass import NantucketTestUser

USERS_FILE = "users.txt"
TARGET_USERS = 1000
PASSWORD = "Kiszka667@"

# -------------------------------
# Helpers
# -------------------------------

def load_users():
    users = []
    if not os.path.exists(USERS_FILE):
        return users

    with open(USERS_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            username,email,password = line.split(",")
            users.append((username,email,password))
    return users


def save_user(username, email, password):
    with open(USERS_FILE, "a") as f:
        f.write(f"{username},{email},{password}\n")


def format_user(n):
    num = f"{n:04d}"
    username = f"{num}_test"
    email = f"{num}@o2.pl"

    return username, email, PASSWORD


# -------------------------------
# Main
# -------------------------------

print("Loading existing users...")
existing = load_users()
existing_count = len(existing)

print(f"Found {existing_count} users")

# Create missing users
if existing_count < TARGET_USERS:
    print("Creating missing users...")
    for i in range(existing_count + 1, TARGET_USERS + 1):
        username, email, password = format_user(i)
        save_user(username, email, password)
        existing.append((username,email,password))

print(f"Total users ready: {len(existing)}")

# -------------------------------
# Start all users
# -------------------------------

import asyncio

async def start_user(u):
    username, email, password = u
    try:
        NantucketTestUser(username, password, email)
    except Exception as e:
        print(f"[{username}] ERROR: {e}")

async def main():
    print("Starting users...")

    tasks = []
    for u in existing:
        tasks.append(asyncio.create_task(start_user(u)))
        await asyncio.sleep(0.2)  # throttle jak wcześniej (1 user / sek)

    print("All users started.")

    # utrzymuj loopa przy życiu
    while True:
        await asyncio.sleep(60)

if __name__ == "__main__":
    asyncio.run(main())
