import random

import requests
import time
from BinancePrices import get_random_usd_pair_price
from datetime import datetime, timedelta, UTC

BASE = "https://nantucket.com.pl/api"

class NantucketTestUser:

    def __init__(self,username,password,email):
        self.username = username
        self.password = password
        self.email = email
        self.token = None

        self.login_or_register(self.username,self.password,self.email)

        self.is_logged = False
        self.timers = {"logged":0,"not_logged":0}
        self.action_time = None

        self.start_user_execute_loop()

    def login_or_register(self,username, password,email):
        phone = username.split("_")[0]
        r = requests.post(
            f"{BASE}/login",
            data={
                "username": username,
                "password": password
            }
        )

        # LOGOWANIE TEZ WYMAGA XFORM !! użyc data zamiast json !!

        if r.status_code == 200:
            self.token = r.json()["access_token"]
            return
        r = requests.post(f"{BASE}/register", json={"username": username,"password": password,"email": email,"phone": phone})
        if r.status_code != 200:
            raise Exception(f"Register failed: {r.text}")
        r = requests.post(f"{BASE}/login", data={ "username": username,"password": password })
        if r.status_code != 200:
            raise Exception("Login failed after register")
        else:
            self.token = r.json()["access_token"]

    def set_timers(self,first_loop):
        if first_loop:
            self.timers["logged"] = random.uniform(0.1, 1.0)
        else:
            self.timers["logged"] = random.randint(1,12)

        self.timers["not_logged"] = random.randint(1,12)

    # Execute Loop
    def start_user_execute_loop(self):
        firstLoop = True
        while True:
            # Login/logout
            print("user works")
            self.handle_login_logout(firstLoop)

            if self.is_logged:
                # wykonywanie operacji jako zalogowany
                pass

            if firstLoop:
                firstLoop = False

            time.sleep(3)

    def handle_login_logout(self,first_loop):
        def handle_login_logout(self):
            now = datetime.now()

            # Jeśli nie ma aktywnych timerów → wylosuj nową sesję
            if self.timers["logged"] == 0 and self.timers["not_logged"] == 0:
                self.set_timers()
                self.action_time = now
                return

            # Jeśli zalogowany → sprawdzaj timeout sesji
            if self.is_logged:
                if now - self.action_time >= timedelta(hours=self.timers["logged"]):
                    self.is_logged = False
                    self.timers["logged"] = 0
                    self.action_time = now
                return

            # Jeśli NIE zalogowany → sprawdzaj czas offline
            if not self.is_logged:
                if now - self.action_time >= timedelta(hours=self.timers["not_logged"]):
                    self.login_or_register(self.username, self.password, self.email, self.phone)
                    self.timers["not_logged"] = 0
                    self.action_time = now
