import random

import requests
import time
from BinancePrices import get_random_usd_pair_price
from datetime import datetime, timedelta, UTC
from TaskSettings import tasksSettings
from http_client import http_get,http_post
import asyncio
from BinancePrices import binance_price_stream

BASE = "https://nantucket.com.pl/api"



class NantucketTestUser:

    def __init__(self,username,password,email):
        self.username = username
        self.password = password
        self.email = email
        self.token = None

        self.login_or_register(self.username,self.password,self.email)
        self.action_time = datetime.now()
        self.is_logged = True

        self.timers = {"logged":0,"not_logged":0}


        asyncio.create_task(self.start_user_execute_loop())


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
            print("user: ",self.username," logged!")
            return
        time.sleep(15)
        r = requests.post(f"{BASE}/register", json={"username": username,"password": password,"email": email,"phone": phone})
        if r.status_code != 200:
            raise Exception(f"Register failed: {r.text}")
        time.sleep(15)
        r = requests.post(f"{BASE}/login", data={ "username": username,"password": password })
        if r.status_code != 200:
            raise Exception("Login failed after register")
        else:
            self.token = r.json()["access_token"]
            print("user: ", self.username, " logged!")

    def set_timers(self,first_loop):
        if first_loop:
            self.timers["logged"] = random.uniform(0.1, 0.3)
            self.timers["not_logged"] = random.uniform(0.1, 0.3)
        else:
            self.timers["logged"] = random.randint(1,12)
            self.timers["not_logged"] = random.randint(1,12)

    # Execute Loop
    async def start_user_execute_loop(self):
        firstLoop = True
        while True:
            # Login/logout
            self.handle_login_logout(firstLoop)

            # wykonywanie operacji jako zalogowany
            if self.is_logged and self.token:
                # stały update
                await self.logged_data_update()
                await self.create_task()

                pass

            if firstLoop:
                firstLoop = False

            await asyncio.sleep(10)

    def handle_login_logout(self,first_loop):
        now = datetime.now()

        # Jeśli nie ma aktywnych timerów → wylosuj nową sesję
        if self.timers["logged"] == 0 and self.timers["not_logged"] == 0:
            self.set_timers(first_loop)
            self.action_time = now
            self.is_logged = True
            return

        # Jeśli zalogowany → sprawdzaj timeout sesji
        if self.is_logged:
            timeLoggedLeft = now - self.action_time
            print("Logged time left: ", timedelta(hours=self.timers["logged"]) - timeLoggedLeft)
            if now - self.action_time >= timedelta(hours=self.timers["logged"]):
                self.is_logged = False
                self.timers["logged"] = 0
                self.action_time = now
                self.token = None
            return

        # Jeśli NIE zalogowany → sprawdzaj czas offline
        if not self.is_logged:
            timeNotLoggedLeft = now - self.action_time
            print("Not Logged time left: ", timedelta(hours=self.timers["not_logged"])-timeNotLoggedLeft)
            if now - self.action_time >= timedelta(hours=self.timers["not_logged"]):
                self.login_or_register(self.username, self.password, self.email)
                self.timers["not_logged"] = 0
                self.action_time = now

    async def logged_data_update(self):
        if not self.token:
            return  # <<< KLUCZOWE

        headers = {
            "Authorization": f"Bearer {self.token}"
        }
        # Get statuses and tasks
        try:
            r = await http_get(f"{BASE}/get_current_user_bot_status", headers=headers)
            if r.status_code != 200:
                print("get_current_user_bot_status failed ")
        except:
            print("get_current_user_bot_status failed ")
        await asyncio.sleep(1)
        try:
            r = await http_get(f"{BASE}/get_user_tasks_light", headers=headers)
            if r.status_code != 200:
                print("get_ui_tasks_info failed")
        except:
            pass

    async def create_task(self):
        if not self.token:
            return  # <<< KLUCZOWE

        try:
            randomNum = random.randint(0,100)
            if randomNum > 80:
                pair_price = binance_price_stream.get_random_usd_pair_price()
                randomSettings = random.choice(tasksSettings)

                payload = {
                    "create": [
                        {
                            "id":0,
                            "owner_id":0,
                            "pair": pair_price["symbol"],
                            "status": "active",
                            "task_fail_reason": "",
                            "coin_amount_to_sell": str(randomSettings["coin_amount_to_sell"]),
                            "coin_amount_to_buy_in_trade_currency": str(randomSettings["coin_amount_to_buy_in_trade_currency"]),
                            "coin_buy_or_sell_price": pair_price["price"],
                            "current_profit_percentage": 0,
                            "minimum_profit_percentage": randomSettings["minimum_profit_percentage"],
                            "maximum_buy_negative_percentage": randomSettings["maximum_buy_negative_percentage"],

                            "sell_lock_level_step": randomSettings["sell_lock_level_step"],
                            "sell_trigger_minus": randomSettings["sell_trigger_minus"],
                            "sell_start_lock": randomSettings["sell_start_lock"],

                            "buy_lock_level_step": randomSettings["buy_lock_level_step"],
                            "buy_trigger_minus": randomSettings["buy_trigger_minus"],
                            "buy_start_lock": randomSettings["buy_start_lock"],

                            "sell_or_buy": "SELL",
                            "if_one_sell": randomSettings["if_one_sell"],
                            "price_tick_size": "0.01"
                        }
                    ],
                    "update": [],
                    "execute": [],
                    "remove": []
                }

                r = await http_post(f"{BASE}/update_tasks_in_db_from_browser",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.token}"
                    },
                    timeout=3
                )
        except Exception as e:
            print("No nie udało się pobrać price symbols, albo coś innego padło przy dodawaniu taska: ",e)

            # print("task create answer: ",r.json())
