import asyncio

import aiohttp
from binance.client import Client
from binance.enums import *
from StopLossTask import StopLossTask
from models import TaskPayload
from decimal import Decimal, ROUND_DOWN
from datetime import datetime,timedelta,UTC
from ComputationServices.ComputationServicesContainer import ComputationServicesContainer,MarketSignals
from ComputationServices.TrendDetector import MarketTrend


import random
import time
from OrederRateWindowCounterInst import ORDER_RATE_COUNTER

class NantucketBot:
    def __init__(self, owner_id: int,inAPIKey: str, inAPISecret:str,InExchangeInfoCache,InSymbolCache,InEventQueue,InComputationService:ComputationServicesContainer):
        self.owner_id = owner_id
        self.coinsPrices = {}
        self.coinsPrices_15m = {}
        self.candles_15m_updated = False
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

        self.computation_service = InComputationService
        self.trend = None

    # TO_DO dodać tu try except - żeby nie wyjebywało
    async def loop(self):
        self._running = True
        while self._running:
            if self.CheckIfBinanceTimeSyncRequired():
                await self.sync_binance_time()

            prices_snapshot = self.coinsPrices.copy()    # Tworzymy snapshot cen żeby uniknąć race condition - że coś zapisuje a my iterujemy
            prices_snapshot_15m = self.coinsPrices_15m.copy()
            async with self._tasks_lock:
                tasks_snapshot = self.tasks.copy()

            for task in tasks_snapshot:
                if not task.stop_task and task.status == "active" and not task.stop_task:
                        # Remove passed Try license tasks
                        if self.CheckIfRemoveTryLicenseTask(task):
                            self.tasks_to_remove.add(task)
                            continue

                        if not task.use_advanced_bot:
                            if task.pair in prices_snapshot.keys():
                                await self.execute_trade_logic(task,prices_snapshot)
                        else:
                            if self.candles_15m_updated:
                                if task.pair in prices_snapshot_15m.keys():
                                    await self.execute_trade_logic(task, prices_snapshot_15m)
                else:
                    pass
            self.candles_15m_updated = False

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
                await self.put_queue_task(queueTask)

            await asyncio.sleep(0.2)


    def start(self):
        if self._loopTask and not self._loopTask.done():
            return

        async def _start_async():
            await self.sync_binance_time()
            self._loopTask = asyncio.create_task(self.loop())

        asyncio.create_task(_start_async())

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
            print("NANTUCKET_LOG: bot: CheckIfBinanceTimeSyncRequired ",e)

    async def remove_tasks_by_ids(self,ids_to_remove):
        try:
            async with self._tasks_lock:
                self.tasks = [task for task in self.tasks if task.id not in ids_to_remove]
        except Exception as e:
            print("NANTUCKET_LOG: bot: remove_tasks_by_ids ",e)

    async def execute_tasks_by_ids(self,ids_to_execute):
        try:
            async with self._tasks_lock:
                for task in self.tasks:
                    if task.id in ids_to_execute:
                        task.triggerBuyOrSell = True
        except Exception as e:
            print("NANTUCKET_LOG: bot: execute_tasks_by_ids ",e)


    def stop(self):
        self._running = False

        if self._loopTask:
            self._loopTask.cancel()

    def on_price(self,symbol,price):
        try:
            self.coinsPrices[symbol] = price
        except Exception as e:
            print("NANTUCKET_LOG: bot: on_price: ",e)

    def on_price_15m(self,symbol,price):
        try:
            self.coinsPrices_15m[symbol] = price
        except Exception as e:
            print("NANTUCKET_LOG: bot: on_price: ",e)

    def check_if_tasks_save_time(self):
        if time.time() - self.stoper >= self.save_time:
            self.stoper = time.time()
            return True
        else:
            return False

    def CheckIfRemoveTryLicenseTask(self,stopLossTask: StopLossTask):
        try:
            if not stopLossTask.task_auto_delete:
                return False

            if stopLossTask.task_creation_date is None or stopLossTask.task_auto_delete_time is None:
                return False

            elapsed_time = datetime.now(UTC) - stopLossTask.task_creation_date
            delete_time = timedelta(hours=stopLossTask.task_auto_delete_time)

            return elapsed_time >= delete_time
        except Exception as e:
            print("bot_manager: CheckIfRemoveTryLicenseTask: ",e)

    async def put_queue_task(self,data ):
        try:
            await self.event_queue.put(data)
        except Exception as e:
            print("NANTUCKET_LOG: bot: put_queue_task: ",e)

######## BOT MAIN LOGIC ######

    def GetCoinStepSize(self, symbol):
        info = self.symbol_cache[symbol]
        lot = next(f for f in info['filters'] if f['filterType'] == 'LOT_SIZE')
        step_size = lot['stepSize']
        return step_size

    def fail_task(self, task, e):
        task.status = "failed"
        task.task_fail_reason = str(e)
        self.tasks_to_update.add(task)

    def CheckIfBuyShift(self,coin_buy_or_sell_price,new_trend: MarketTrend,current_price: float,min_shift_pct: float = 0.03) -> bool:
        """
        BUY SHIFT:
        Reset BUY reference po przejściu UPTREND -> RANGE,
        ale tylko jeśli:
        - bot jest w trybie BUY
        - cena istotnie oddaliła się od starego BUY reference
        """
        shift = False

        if self.trend == MarketTrend.UPTREND and new_trend == MarketTrend.RANGE:
            price_diff_pct = (current_price - coin_buy_or_sell_price) / coin_buy_or_sell_price
            if price_diff_pct >= min_shift_pct:
                shift = True

        self.trend = new_trend
        return shift

    async def execute_trade_logic(self,stopLossTask:StopLossTask,in_prices_snapshot):
        try:
            prices_snapshot = in_prices_snapshot
            price = float(prices_snapshot[stopLossTask.pair])
            stopLossTask.CountCurrentProfitPercentage(price)

            market_signals:MarketSignals = self.computation_service.get_services_results()
            if stopLossTask.use_advanced_bot:
                if market_signals.current_trend == MarketTrend.UPTREND and stopLossTask.sell_or_buy == "SELL":
                    return None

                ifShift = self.CheckIfBuyShift(stopLossTask.coin_buy_or_sell_price,market_signals.current_trend, price, 0.015)
                if stopLossTask.sell_or_buy == "BUY":
                    if ifShift:
                        stopLossTask.ShiftBuyTask(price)

                if not ifShift:
                    if stopLossTask.sell_or_buy == "BUY" and market_signals.current_trend == MarketTrend.UPTREND:
                        if market_signals.is_compression:
                            stopLossTask.triggerBuyOrSell = True


            stopLossTask.SetTrailingLevel()
            stopLossTask.CheckIfSellOrBuyTrigger()

            if stopLossTask.triggerBuyOrSell == True:
                    if stopLossTask.sell_or_buy == "SELL":
                        qty_str = self.format_quantity_for_symbol(stopLossTask.pair,stopLossTask.coin_amount_to_sell)
                        try:
                            result = await self.place_sell_market_order(stopLossTask.pair, qty_str)
                        except Exception as e:
                            self.fail_task(stopLossTask,e)
                            return
                        if result[0] == True:
                            # self.log_sell_order(result[1], stopLossTask)
                            response = result[1]
                            sellPrice = float(response["fills"][0]["price"])
                            if not stopLossTask.if_one_sell:
                                quote_received = float(response["cummulativeQuoteQty"])

                                fee_in_quote = sum(
                                    float(f["commission"])
                                    for f in response["fills"]
                                    if f["commissionAsset"] == "USDC" or f["commissionAsset"] == "USDT"
                                )

                                real_quote = quote_received - fee_in_quote

                                stopLossTask.ChangeTaskToBuy(sellPrice, real_quote)
                                self.tasks_to_update.add(stopLossTask)
                            else:
                                stopLossTask.status = "executed_and_finished"
                                self.tasks_to_remove.add(stopLossTask)
                        else:
                            self.fail_task(stopLossTask, "result[0] is false !")
                            return

                    elif stopLossTask.sell_or_buy == "BUY":
                        # Dwie próby zakupu
                            try:
                                try:
                                    # 1 Próba zakupu
                                    result = await self.place_buy_market_order_for_usdc_amount_2(stopLossTask.pair,stopLossTask.coin_amount_to_buy_in_trade_currency)
                                except:
                                # 2 Próba zakupu z odjęciem fee - jeśli jest ten rzadki przypadek ze pobiera fee w USDC przy zakupie
                                    buy_amount_minus_fee = stopLossTask.coin_amount_to_buy_in_trade_currency - (stopLossTask.coin_amount_to_buy_in_trade_currency * 0.001)
                                    result = await self.place_buy_market_order_for_usdc_amount_2(stopLossTask.pair,buy_amount_minus_fee)
                            except Exception as e:
                                self.fail_task(stopLossTask,e)
                                return

                            if result[0] == True:
                                response = result[1]
                                buyPrice = float(response["fills"][0]["price"])

                                executed_qty = float(response["executedQty"])
                                net_qty = executed_qty

                                Coin = ""
                                if stopLossTask.pair.count("USDC") != 0:
                                    Coin = "USDC"
                                elif stopLossTask.pair.count("USDT") != 0:
                                    Coin = "USDT"
                                base_asset = stopLossTask.pair.replace(Coin, "")

                                for fill in response["fills"]:
                                    asset = fill["commissionAsset"]
                                    fee_amount = float(fill["commission"])
                                    if asset == base_asset:  # np. BTC
                                        net_qty -= fee_amount

                                stopLossTask.ChangeTaskToSell(buyPrice, net_qty)
                                self.tasks_to_update.add(stopLossTask)
                            else:
                                self.fail_task(stopLossTask, "result[0] is false !")
                                return

        except Exception as e:
            print("NANTUCKET_LOG: execute_trade_logic ",e)

    def get_lot_filters(self, symbol):
        try:
            info = self.symbol_cache[symbol]
            lot = next((f for f in info["filters"] if f["filterType"] == "LOT_SIZE"),None)

            # if not lot:
            #     print(f"LOT_SIZE filter not found for {symbol}")

            toReturn = {
                "step": Decimal(lot["stepSize"]),
                "min": Decimal(lot["minQty"]),
                "max": Decimal(lot["maxQty"]),
            }
            return toReturn
        except Exception as e:
            print("NANTUCKET_LOG: get_lot_filters ",e)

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
            print("NANTUCKET_LOG: format_quantity_for_symbol ",e)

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
        order = self.binanceApiClient.create_order(
            symbol=symbol,
            side=SIDE_SELL,
            type=ORDER_TYPE_MARKET,
            quantity=quantity
        )
        return True, order

    async def place_buy_market_order_for_usdc_amount_2(self, symbol, usdc_amount):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._place_buy_market_order_sync,
            symbol,
            usdc_amount
        )

    def _place_buy_market_order_sync(self, symbol, usdc_amount):
        precision = self.get_quote_asset_precision_from_cache(symbol)
        rounded_usdc = round(float(usdc_amount), precision)

        order = self.binanceApiClient.create_order(
            symbol=symbol,
            side=SIDE_BUY,
            type=ORDER_TYPE_MARKET,
            quoteOrderQty=str(rounded_usdc)
        )
        return True, order


    #  Nie robić circular dependency tylko stworzyć interfejs do komunikacji między botem a managerem !
    def remove_task_from_db(self,task_id):
        # self.manager.request_task_delete(task_id)
        pass

####### Tasks Management #######
    async def CreateNewStopLossTask(self,taskRequest: TaskPayload):
        try:
            if taskRequest.pair in self.symbol_cache.keys():
                priceTickSize = self.GetCoinStepSize(taskRequest.pair)
                found = any(task.id == taskRequest.id for task in self.tasks)
                if not found:
                    self.tasks.append(
                        StopLossTask(
                            taskRequest.id,
                            taskRequest.owner_id,
                            taskRequest.pair,
                            taskRequest.status,
                            taskRequest.task_fail_reason,
                            taskRequest.coin_amount_to_sell,
                            taskRequest.coin_buy_or_sell_price,
                            taskRequest.minimum_profit_percentage,
                            taskRequest.maximum_buy_negative_percentage,
                            taskRequest.task_auto_delete,
                            taskRequest.task_creation_date,
                            taskRequest.task_auto_delete_time,
                            priceTickSize,
                            taskRequest.if_one_sell,
                            taskRequest.sell_or_buy,
                            taskRequest.sell_lock_level_step,
                            taskRequest.sell_trigger_minus,
                            taskRequest.sell_start_lock,
                            taskRequest.buy_lock_level_step,
                            taskRequest.buy_trigger_minus,
                            taskRequest.buy_start_lock,
                            taskRequest.coin_amount_to_buy_in_trade_currency,
                            taskRequest.use_absolute_stop_loss,
                            taskRequest.absolute_stop_loss_value,
                            taskRequest.use_advanced_bot
                        )
                    )
        except Exception as e:
            print("NANTUCKET_LOG: bot: CreateNewStopLossTask: ",e)

    async def UpdateExistingStopLossTask(self,taskRequest: TaskPayload,stop_task = None):
        try:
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
                    taskRequest.status,
                    taskRequest.task_fail_reason,
                    taskRequest.coin_amount_to_sell,
                    taskRequest.coin_buy_or_sell_price,
                    taskRequest.minimum_profit_percentage,
                    taskRequest.maximum_buy_negative_percentage,
                    taskRequest.task_auto_delete,
                    taskRequest.task_creation_date,
                    taskRequest.task_auto_delete_time,
                    self.GetCoinStepSize(taskRequest.pair),
                    taskRequest.if_one_sell,
                    taskRequest.sell_or_buy,
                    taskRequest.sell_lock_level_step,
                    taskRequest.sell_trigger_minus,
                    taskRequest.sell_start_lock,
                    taskRequest.buy_lock_level_step,
                    taskRequest.buy_trigger_minus,
                    taskRequest.buy_start_lock,
                    taskRequest.coin_amount_to_buy_in_trade_currency,
                    taskRequest.use_absolute_stop_loss,
                    taskRequest.absolute_stop_loss_value,
                    taskRequest.use_advanced_bot
                )

                if stop_task is not None:
                    new_task.stop_task = stop_task

                self.tasks.append(new_task)
        except Exception as e:
            print(f"UpdateExistingStopLossTask ",e)

###### Self destruction ########
    def SelfDestruction(self):
        try:
            self.coinsPrices = {}
            self.tasks = []

            self.tasks_to_remove = set()
            self.tasks_to_update = set()
            self._tasks_lock = asyncio.Lock()

            self._running = False
            self._loopTask = None
            self.stoper = time.time()
            self.save_time = 3
        except Exception as e:
            print("NANTUCKET_LOG: bot: SelfDestruction: ",e)