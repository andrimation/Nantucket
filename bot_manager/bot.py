import asyncio

import aiohttp
from binance.client import Client
from binance.enums import *
from StopLossTask import StopLossTask
from models import TaskPayload
from decimal import Decimal, ROUND_DOWN
import time

class NantucketBot:
    def __init__(self, owner_id: int,inAPIKey: str, inAPISecret:str,InExchangeInfoCache,InSymbolCache,InEventQueue):
        self.owner_id = owner_id
        self.coinsPrices = {}
        self.tasks = []

        self.tasks_to_remove = set()
        self.tasks_to_update = set()
        self._tasks_lock = asyncio.Lock()

        self.binanceApiClient = Client(inAPIKey, inAPISecret)
        self.time_offset_stopper = time.time()
        self.exchange_info_cache = InExchangeInfoCache
        self.symbol_cache = InSymbolCache
        self.event_queue = InEventQueue

        self._running = False
        self._loopTask = None
        self.stoper = time.time()
        self.save_time = 3

        self.BINANCE_FEE_RATE_DECIMAL = Decimal("0.001")
        self.BINANCE_FEE_RATE_FLOAT = 0.001

    async def loop(self):
        self._running = True
        while self._running:

            if self.CheckIfBinanceTimeSyncRequired():
                await self.sync_binance_time()

            prices_snapshot = self.coinsPrices.copy()    # Tworzymy snapshot cen żeby uniknąć race condition - że coś zapisuje a my iterujemy
            async with self._tasks_lock:
                tasks_snapshot = self.tasks.copy()

            for task in tasks_snapshot:
                if not task.stop_task:
                    if task.pair in prices_snapshot.keys():
                        print("task in prices snapshot !!!!")
                        await self.execute_trade_logic(task,prices_snapshot)
                else:
                    pass

            queueTask = {"update":[],"remove":[]}
            if self.tasks_to_remove:
                tasksToRemoveSnapshot = self.tasks_to_remove.copy()
                self.tasks_to_remove.clear()
                queueTask["remove"] = list(tasksToRemoveSnapshot)

            if self.tasks_to_update:
                tasksToUpdateSnapshot = self.tasks_to_update.copy()
                self.tasks_to_update.clear()
                queueTask["update"] = list(tasksToUpdateSnapshot)

            if queueTask["update"] or queueTask["remove"]:
                print("queue tasks: ",queueTask)
                await self.put_queue_task(queueTask)

            await asyncio.sleep(1)

    def start(self):
        if self._loopTask and not self._loopTask.done():
            print(f"[{self.owner_id}] Worker already running")
            return

        async def _start_async():
            await self.sync_binance_time()
            self._loopTask = asyncio.create_task(self.loop())
            print(f"User ID [{self.owner_id}] Worker started")

        asyncio.create_task(_start_async())
        print(f"User ID [{self.owner_id}] Worker started")

    async def sync_binance_time(self):
        self.time_offset_stopper = time.time()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("https://api.binance.com/api/v3/time") as resp:
                    data = await resp.json()
                    server_time = data["serverTime"]
                    local_time = int(time.time() * 1000)
                    self.binanceApiClient.timestamp_offset = server_time - local_time
        except Exception as e:
            print(f"sync_binance_time {e}")

    def CheckIfBinanceTimeSyncRequired(self):
        try:
            if time.time() - self.time_offset_stopper > 400:
                self.time_offset_stopper = time.time()
                return True
            else:
                return False
        except Exception as e:
            print("CheckIfBinanceTimeSyncRequired ",e)

    async def remove_tasks_by_ids(self,ids_to_remove):
        async with self._tasks_lock:
            print("ids to remove",ids_to_remove)
            self.tasks = [task for task in self.tasks if task.id not in ids_to_remove]

    async def execute_tasks_by_ids(self,ids_to_execute):
        async with self._tasks_lock:
            for task in self.tasks:
                print(f"execute_tasks_by_ids   taskid {task.id}   taskIds {ids_to_execute}   if {task.id in ids_to_execute}")
                if task.id in ids_to_execute:
                    task.triggerBuyOrSell = True


    def stop(self):
        print(f"User ID [{self.owner_id}] Stopping worker...")
        self._running = False

        if self._loopTask:
            self._loopTask.cancel()

    def on_price(self,symbol,price):
        self.coinsPrices[symbol] = price

    def check_if_tasks_save_time(self):
        if time.time() - self.stoper >= self.save_time:
            self.stoper = time.time()
            return True
        else:
            return False

    async def put_queue_task(self,data ):
        await self.event_queue.put(data)

######## BOT MAIN LOGIC ######

    def GetCoinStepSize(self, symbol):
        info = self.symbol_cache[symbol]
        lot = next(f for f in info['filters'] if f['filterType'] == 'LOT_SIZE')
        step_size = lot['stepSize']
        return step_size

    async def execute_trade_logic(self,stopLossTask,in_prices_snapshot):
        try:
            prices_snapshot = in_prices_snapshot

            wasAnyTrailingLevelChanged = False

            # DEBUG stopLossTask.CountCurrentProfitPercentage(float(self.forcedPrice))
            print("current price ",float(prices_snapshot[stopLossTask.pair]))
            stopLossTask.CountCurrentProfitPercentage(float(prices_snapshot[stopLossTask.pair]))
            print("current profit %",stopLossTask.current_profit_percentage)
            changed = stopLossTask.SetTrailingLevel()
            # hugeLossChange = stopLossTask.CheckHugeLoss()
            # if changed or hugeLossChange:
            #     wasAnyTrailingLevelChanged = True

            stopLossTask.CheckIfSellOrBuyTrigger()

            if stopLossTask.triggerBuyOrSell == True:
                if stopLossTask.sell_or_buy == "SELL":
                    qty_str = self.format_quantity_for_symbol(stopLossTask.pair,stopLossTask.coin_amount_to_sell)
                    result = await self.place_sell_market_order(stopLossTask.pair, qty_str)
                    print("RESULT SELL: \n\n\n", result, "\n\n\n")
                    if result is not None:
                        if result[0] == True:
                            # self.log_sell_order(result[1], stopLossTask)
                            response = result[1]
                            sellPrice = float(response["fills"][0]["price"])
                            if not stopLossTask.if_one_sell:
                                quote_received = float(response["cummulativeQuoteQty"])
                                quote = "USDC"

                                fee_in_quote = sum(
                                    float(f["commission"])
                                    for f in response["fills"]
                                    if f["commissionAsset"] == "USDC" or f["commissionAsset"] == "USDT"
                                )
                                real_quote = quote_received - (fee_in_quote + quote_received * self.BINANCE_FEE_RATE_FLOAT)
                                print("real_quote - sell : \n", real_quote, "\n")
                                stopLossTask.ChangeTaskToBuy(sellPrice, real_quote)
                                self.tasks_to_update.add(stopLossTask)

                            else:
                                stopLossTask.stop_task = True
                                self.tasks_to_remove.add(stopLossTask)
                        else:
                            stopLossTask.triggerBuyOrSell = False
                    else:
                        stopLossTask.triggerBuyOrSell = False

                elif stopLossTask.sell_or_buy == "BUY":

                    # Ok raczej fee rate nie powinno być w tym miejscu doliczane, a w miejcu sprzedaży
                    result = await self.place_buy_market_order_for_usdc_amount_2(stopLossTask.pair,stopLossTask.coin_amount_to_buy_in_trade_currency)
                    print("RESULT BUY: \n\n\n",result,"\n\n\n")
                    if result is not None:
                        if result[0] == True:
                            response = result[1]
                            buyPrice = float(response["fills"][0]["price"])

                            # Tu base na pewno musi być upper !
                            base = stopLossTask.pair.replace("USDC", "")

                            executed_qty = float(response["executedQty"])
                            fee_in_base = sum(
                                float(f["commission"])
                                for f in response["fills"]
                                if f["commissionAsset"] == base
                            )
                            print("fee in base",fee_in_base)
                            real_base = executed_qty - fee_in_base
                            print("real_base buy: \n", real_base, "\n")
                            stopLossTask.ChangeTaskToSell(buyPrice, real_base)
                            self.tasks_to_update.add(stopLossTask)
                        else:
                            print("Nie udao się kupić tasku !!!:   ", stopLossTask)
                            stopLossTask.triggerBuyOrSell = False
        except Exception as e:
            print("execute_trade_logic ",e)

    def get_lot_filters(self, symbol):
        try:
            info = self.symbol_cache[symbol]
            lot = next((f for f in info["filters"] if f["filterType"] == "LOT_SIZE"),None)

            print("lot ",lot)

            if not lot:
                print(f"LOT_SIZE filter not found for {symbol}")

            toReturn = {
                "step": Decimal(lot["stepSize"]),
                "min": Decimal(lot["minQty"]),
                "max": Decimal(lot["maxQty"]),
            }
            return toReturn
        except Exception as e:
            print("get_lot_filters ",e)

    def format_quantity_for_symbol(self, symbol, quantity):
        try:
            symbol = symbol

            filters = self.get_lot_filters(symbol)

            qty = Decimal(str(quantity))
            step = filters["step"]

            qty = (qty // step) * step

            if qty < filters["min"]:
                raise ValueError(f"Quantity {qty} below minQty for {symbol}")

            return format(qty, 'f')
        except Exception as e:
            print("format_quantity_for_symbol ",e)


    def get_quote_asset_precision_from_cache(self, symbol: str) -> int:
        try:
            return int(self.exchange_info_cache[symbol]["quoteAssetPrecision"])
        except KeyError:
            return 2  # fallback

    async def place_sell_market_order(self, symbol, quantity):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._place_sell_market_order_sync,
            symbol,
            quantity
        )

    def _place_sell_market_order_sync(self,symbol, quantity):
        try:
            order = self.binanceApiClient.create_order(
                symbol=symbol,
                side=SIDE_SELL,
                type=ORDER_TYPE_MARKET,
                quantity=quantity
            )
            return True, order
        except Exception as e:
            print("_place_sell_market_order_sync ",e)


    async def place_buy_market_order_for_usdc_amount_2(self, symbol, usdc_amount):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._place_buy_market_order_sync,
            symbol,
            usdc_amount
        )

    def _place_buy_market_order_sync(self, symbol, usdc_amount):
        try:
            precision = self.get_quote_asset_precision_from_cache(symbol)
            rounded_usdc = round(float(usdc_amount), precision)

            order = self.binanceApiClient.create_order(
                symbol=symbol,
                side=SIDE_BUY,
                type=ORDER_TYPE_MARKET,
                quoteOrderQty=str(rounded_usdc)
            )
            return True, order
        except Exception as e:
            print("_place_buy_market_order_sync ",e)


    #  Nie robić circular dependency tylko stworzyć interfejs do komunikacji między botem a managerem !
    def remove_task_from_db(self,task_id):
        # self.manager.request_task_delete(task_id)
        pass

####### Tasks Management #######
    async def CreateNewStopLossTask(self,taskRequest: TaskPayload):
        if taskRequest.pair in self.symbol_cache.keys():
            priceTickSize = self.GetCoinStepSize(taskRequest.pair)
            found = any(task.id == taskRequest.id for task in self.tasks)
            if not found:
                self.tasks.append(
                    StopLossTask(
                        taskRequest.id,
                        taskRequest.owner_id,
                        taskRequest.pair,
                        taskRequest.coin_amount_to_sell,
                        taskRequest.coin_buy_or_sell_price,
                        taskRequest.minimum_profit_percentage,
                        taskRequest.maximum_buy_negative_percentage,
                        priceTickSize,
                        taskRequest.if_one_sell,
                        taskRequest.sell_or_buy,
                        taskRequest.sell_lock_level_step,
                        taskRequest.sell_trigger_minus,
                        taskRequest.sell_start_lock,
                        taskRequest.buy_lock_level_step,
                        taskRequest.buy_trigger_minus,
                        taskRequest.buy_start_lock,
                        taskRequest.coin_amount_to_buy_in_trade_currency
                    )
                )
        else:
            print(f"CreateNewStopLossTask coin name: {taskRequest.pair} not in symbol cache")

    async def UpdateExistingStopLossTask(self,taskRequest: TaskPayload,stop_task = None):
        try:
            print("task request",taskRequest)
            async with self._tasks_lock:
                old_task = None
                for task in self.tasks:
                    if task.id == taskRequest.id:
                        old_task = task
                        break
                if old_task:
                    self.tasks.remove(old_task)

                new_task = StopLossTask(
                    taskRequest.id,
                    taskRequest.owner_id,
                    taskRequest.pair,
                    taskRequest.coin_amount_to_sell,
                    taskRequest.coin_buy_or_sell_price,
                    taskRequest.minimum_profit_percentage,
                    taskRequest.maximum_buy_negative_percentage,
                    self.GetCoinStepSize(taskRequest.pair),
                    taskRequest.if_one_sell,
                    taskRequest.sell_or_buy,
                    taskRequest.sell_lock_level_step,
                    taskRequest.sell_trigger_minus,
                    taskRequest.sell_start_lock,
                    taskRequest.buy_lock_level_step,
                    taskRequest.buy_trigger_minus,
                    taskRequest.buy_start_lock,
                    taskRequest.coin_amount_to_buy_in_trade_currency
                )

                if stop_task is not None:
                    new_task.stop_task = stop_task

                print("new task",new_task)
                self.tasks.append(new_task)
                print(self.tasks)
        except Exception as e:
            print(f"UpdateExistingStopLossTask ",e)

###### Self destruction ########
    def SelfDestruction(self):
        self.coinsPrices = {}
        self.tasks = []

        self.tasks_to_remove = set()
        self.tasks_to_update = set()
        self._tasks_lock = asyncio.Lock()

        self._running = False
        self._loopTask = None
        self.stoper = time.time()
        self.save_time = 3