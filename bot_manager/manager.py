import asyncio

from decimal import Decimal
from bot import NantucketBot
from models import StartBotReq,UpdateReq,TaskPayload,TaskList
from binance.client import Client
from binance.enums import *
from StopLossTask import StopLossTask
from http_client import http_get,http_post
import httpx
import os
from price_listener_15m import Candle15m
from collections import deque
from typing import Dict

from ComputationServices.ComputationServicesContainer import ComputationServicesContainer
from datetime import datetime,timezone

INTERNAL_KEY = os.getenv("INTERNAL_KEY")

class BotsManager:
    def __init__(self):
        self.workers: dict[int, NantucketBot] = {}

        self.binanceApiClient = Client()
        self.global_exchange_info_cache = self.binanceApiClient.get_exchange_info()
        self.global_symbol_cache = self.fill_symbol_cache()

        self.manager_event_queue = asyncio.Queue()
        self.manager_event_loop_task = None

        # 15m Candles
        self.candles_queues = {}
        self.computation_services_initialized = False
        self.computation_services_per_pair = {
            "BTCUSDC": ComputationServicesContainer()
        }
        self.create_and_fill_BTCUSDC_queue()
        self.feed_computation_services()

        # Tu nie wywołujemy nigdy żadnych funkcji z Http-requestami !! inne kontenery moga jeszcze nie być gotowe !!
        # self.run_all_tasks_from_database()

    def fill_symbol_cache(self):
        try:
            symbol_cache = {}
            for symbol in self.global_exchange_info_cache["symbols"]:
                symbol_cache[symbol["symbol"].upper()] = symbol
            return symbol_cache
        except Exception as e:
            print(f"bot_manager: fill_symbol_cache", e)

    def start_worker_for_user(self, user: StartBotReq):
        try:
            if user.id in self.workers:
                bot = self.workers[user.id]
                bot.start()
                return

            bot = NantucketBot(
                user.id,
                user.APIKeyPublic,
                user.APIKeyPrivate,
                self.global_exchange_info_cache,
                self.global_symbol_cache,
                self.manager_event_queue
            )
            bot.start()
            self.workers[user.id] = bot
            print("NANTUCKET_LOG: start worker for: ",user.id)
        except Exception as e:
            print(f"bot_manager: start_worker_for_user ,  could not start for user {user.id} ",e)

    async def start_workers_for_all_active_users(self):
        try:
            active_users = await self.request_for_all_active_users()
            for active_user in active_users:
                try:
                    self.start_worker_for_user(active_user)
                except Exception as e:
                    print("NANTUCKET_LOG: bot manager: start_workers_for_all_active_users - for user ",e)
            try:
                tasks = await self.request_all_tasks()
                print("NANTUCKET_LOG: fetched tasks len: ",len(tasks))
                await self.create_tasks(tasks)
                await asyncio.sleep(0.5)
            except Exception as e:
                print("NANTUCKET_LOG: bot manager: start_workers_for_all_active_users - Request all tasks failed ", e)


        except Exception as e:
            print("NANTUCKET_LOG: bot manager: start_workers_for_all_active_users - whole ", e)

    def stop_worker(self, user_id: int):
        try:
            if user_id in self.workers:
                self.workers[user_id].stop()
                # del self.workers[user_id]
        except Exception as e:
            print("NANTUCKET_LOG: bot manager stop_worker ", e)

    def delete_worker(self,user_id:int):
        try:
            if user_id in self.workers:
                # safe stop
                self.workers[user_id].stop()
                self.workers[user_id].SelfDestruction()
                del self.workers[user_id]
        except Exception as e:
            print("NANTUCKET_LOG: bot manager delete_worker ", e)

    def start_event_loop(self):
        try:
            if not self.manager_event_loop_task:
                self.manager_event_loop_task = asyncio.create_task(self.event_loop())
        except Exception as e:
            print("NANTUCKET_LOG: bot manager start_event_loop ", e)

    async def event_loop(self):
        while True:
            try:
                event = await self.manager_event_queue.get()
                # print("NANTUCKET_LOG: event:",event)
                await self.request_update_tasks_in_db(event)
            except Exception as e:
                print("NANTUCKET_LOG: bot manager event_loop ", e)

    def get_worker_status(self, user_id: int):
        try:
            if user_id in self.workers.keys():
                worker = self.workers.get(user_id)
                if worker._running:
                    return {"status":True}
                else:
                    return {"status": False}
            else:
                return {"status": False}
        except Exception as e:
            print("NANTUCKET_LOG: bot manager get_worker_status ", e)

    async def request_for_all_active_users(self) -> list[StartBotReq]:
        try:
            resp = await http_get("http://backend:8000/get_active_users",
                                    headers={
                                        "X-Internal-Key": INTERNAL_KEY
                                    }
                                )
            resp.raise_for_status()
            users_data = resp.json()

            active_users: list[StartBotReq] = []
            for u in users_data:
                active_users.append(
                    StartBotReq(
                        id=u["id"],
                        APIKeyPublic=u["APIKeyPublic"],
                        APIKeyPrivate=u["APIKeyPrivate"]
                    )
                )
            active_users.sort(key= lambda x: x.id)
            return active_users

        except Exception as e:
            print("NANTUCKET_LOG: Error requesting active users:", e)
            return []


#### TASKS ####

    async def create_tasks(self,inTasksList: list[TaskPayload]):
        try:
            if inTasksList:
                for task in inTasksList:
                    if task.owner_id in self.workers.keys():
                        worker = self.workers[task.owner_id]
                        await worker.CreateNewStopLossTask(task)

            return {"status": "ok", "count": len(inTasksList)}
        except Exception as e:
            print("NANTUCKET_LOG: bot manager: create_tasks:", e)
            return {"status": "not_ok", "count":0}

    async def remove_tasks_from_bots(self,tasksToRemove):
        try:
            for user_id,tasks_id in tasksToRemove.items():
                worker = self.workers.get(user_id)
                if not worker:
                    continue
                task_ids_to_remove = set(tasks_id)
                await worker.remove_tasks_by_ids(task_ids_to_remove)

        except Exception as e:
            print("NANTUCKET_LOG: remove_tasks_from_bots ",e)

    async def execute_tasks_in_bots(self,tasksToExecute):
        try:
            for user_id,tasks_id in tasksToExecute.items():
                worker = self.workers.get(user_id)
                if not worker:
                    continue
                task_ids_to_execute = set(tasks_id)
                await worker.execute_tasks_by_ids(task_ids_to_execute)

        except Exception as e:
            print("NANTUCKET_LOG: execute_tasks_from_bots ",e)

    async def update_tasks_in_bots(self, tasksUpdates: list[TaskPayload]):
        try:
            for update in tasksUpdates:
                if update.owner_id in self.workers.keys():
                    worker = self.workers[update.owner_id]
                    await worker.UpdateExistingStopLossTask(update)
        except Exception as e:
            print("NANTUCKET_LOG: update_tasks_in_bots ",e)

    async def request_all_tasks(self):
        try:
            resp = await http_get(
                f"http://backend:8000/all_bots_start_tasks_request",
                headers={
                    "X-Internal-Key": INTERNAL_KEY
                }
            )
            resp.raise_for_status()
            data = resp.json()
            tasksPayloads= [TaskPayload.model_validate(task) for task in data.get("tasks", [])]
            return tasksPayloads

        except Exception as e:
            print(f"all_bots_start_tasks_request error: {e}")
            return []

    async def request_update_tasks_in_db(self,tasksToUpdate):
        try:
            # print("NANTUCKET_LOG: tasksToUpdate",tasksToUpdate)
            print("NANTUCKET_LOG: tasksToUpdate:  ", tasksToUpdate)
            taskPayloadsList = self.build_task_list(tasksToUpdate.get("update", []))
            print("NANTUCKET_LOG: task payload list:  ",taskPayloadsList)
            payload = {
                "update": [task.model_dump(mode="json") for task in taskPayloadsList],
                "remove": [task.id for task in tasksToUpdate["remove"]],
            }
            await http_post(
                "http://backend:8000/update_tasks_in_db_from_bot_manager",
                json=payload,
                headers={
                    "X-Internal-Key": INTERNAL_KEY
                }
            )

        except Exception as e:
            print(f"request_update_tasks_in_db error: {e}")

    def build_task_list(self,bot_tasks: list[StopLossTask]):
        return [self.bot_task_to_payload(t) for t in bot_tasks]

    def bot_task_to_payload(self,task: StopLossTask) -> TaskPayload:
        return TaskPayload(
            id=task.id,
            owner_id=task.owner_id,
            pair=task.pair,
            status= task.status,
            task_fail_reason=task.task_fail_reason,
            coin_amount_to_sell=Decimal(str(task.coin_amount_to_sell)),
            coin_amount_to_buy_in_trade_currency=Decimal(str(task.coin_amount_to_buy_in_trade_currency)),
            coin_buy_or_sell_price=Decimal(str(task.coin_buy_or_sell_price)),

            current_profit_percentage=float(task.current_profit_percentage),
            price_tick_size=Decimal(str(task.price_tick_size)),
            if_one_sell=task.if_one_sell,

            sell_or_buy=task.sell_or_buy,
            minimum_profit_percentage=float(task.minimum_profit_percentage),
            maximum_buy_negative_percentage=float(task.maximum_buy_negative_percentage),

            task_auto_delete = task.task_auto_delete,
            task_creation_date = task.task_creation_date,
            task_auto_delete_time = task.task_auto_delete_time,

            sell_lock_level_step=float(task.sell_lock_level_step),
            sell_trigger_minus=float(task.sell_trigger_minus),
            sell_start_lock=float(task.sell_start_lock),

            buy_lock_level_step=float(task.buy_lock_level_step),
            buy_trigger_minus=float(task.buy_trigger_minus),
            buy_start_lock=float(task.buy_start_lock),

            use_absolute_stop_loss=task.use_absolute_stop_loss,
            absolute_stop_loss_value=float(task.absolute_stop_loss_value)
        )

#### COMPUTATION SERVICES ####

    def feed_computation_services(self):
        btc_computation_service = self.computation_services_per_pair["BTCUSDC"]
        for candle in self.candles_queues["BTCUSDC"]:
            btc_computation_service.add_candle(candle)
        self.computation_services_initialized = True
        #Debug Test - czy w ogóle coś oblicza miiii
        result = self.computation_services_per_pair["BTCUSDC"].get_services_results()
        print(f"result: {result}  {result.current_trend},  {result.current_trend_strength}.  {result.is_compression}")

    def create_and_fill_BTCUSDC_queue(self):
        btcusdc_candles15m = reversed(self.get_BTCUSDC_candles())
        self.candles_queues["BTCUSDC"] = deque(maxlen=500)
        self.candles_queues["BTCUSDC"] = deque(btcusdc_candles15m, maxlen=500)

    def get_BTCUSDC_candles(self):
        klines = self.download_klines()
        candles_15m = self.map_klines_to_candles_15m(klines)
        candles_15m = candles_15m[:-1] # Usunięcie ostaniej, niedomkniętej świecy
        return candles_15m

    def download_klines(self):
        klines = self.binanceApiClient.get_klines(
            symbol="BTCUSDC",
            interval=Client.KLINE_INTERVAL_15MINUTE,
            limit=500
        )

        return klines

    def map_klines_to_candles_15m(self,klines) -> list[Candle15m]:
        candles = []
        for k in klines:
            candles.append(
                Candle15m(
                    open_time=datetime.fromtimestamp(k[0] / 1000, tz=timezone.utc),
                    close_time=datetime.fromtimestamp(k[6] / 1000, tz=timezone.utc),
                    open=float(k[1]),
                    high=float(k[2]),
                    low=float(k[3]),
                    close=float(k[4]),
                    volume=float(k[5]),
                )
            )

        return candles

#### REDIS LISTEN #####

    def on_price(self, symbol: str, price: float):
        try:
            for nantucketBot in self.workers.values():
                nantucketBot.on_price(symbol, price)
        except Exception as e:
            print("NANTUCKET_LOG: bot_manager: on_price",e)

    def on_candle_15m(
            self,
            symbol: str,
            candle: Candle15m
    ):
        """
        Dodaje nową świecę 15m do kolejki.
        Najstarsza wypadnie automatycznie (deque maxlen).
        """
        if self.computation_services_initialized:
            queue = self.candles_queues.get(symbol)

            if queue is None:
                queue = deque(maxlen=500)
                self.candles_queues[symbol] = queue
            queue.append(candle)
            self.computation_services_per_pair[symbol.upper()].add_candle(candle)

            result = self.computation_services_per_pair[symbol.upper()].get_services_results()
            print(f"result: {result}  {result.current_trend},  {result.current_trend_strength}.  {result.is_compression}" )


