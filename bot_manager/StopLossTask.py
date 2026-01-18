from binance.client import Client
from binance.enums import *
from binance import ThreadedWebsocketManager
import time
import StopLossLevels
from decimal import Decimal, InvalidOperation
import json
import uuid
import datetime
import requests
from decimal import Decimal, ROUND_DOWN
# from Stoper import Stoper
from StopLossLevels import generate_stop_loss_levels
import tkinter as tk

class StopLossTask:

    def __init__(self,
                 id,
                 ownerUserId,
                 pairToTrack,
                 status,
                 task_fail_reason,
                 coinAmountToSell,
                 coinBuyOrSellPrice,
                 minimumProfitPercentage,
                 maximumBuyNegativePercentage,
                 task_auto_delete,
                 task_creation_date,
                 task_auto_delete_time,
                 priceTickSize=0,
                 ifOneSell=False,
                 sellOrBuy="SELL",
                 SellLockLevelStep = 2.5,
                 SellTriggerMinus = 1.5,
                 SellStartLock = 3.5,
                 BuyLockLevelStep=2.5,
                 BuyTriggerMinus=1.5,
                 BuyStartLock=3.5,
                 coin_amount_to_buy_in_trade_currency=0,
                 use_absolute_stop_loss = False,
                 absolute_stop_loss_value = 0,
                 ):
        # Tu brakowało coin amount to buy in trade currency - wiec jak odtwarzaliśmy taska, to nie przypisywało tej wartości
        self.id = id
        self.owner_id = ownerUserId
        self.pair = pairToTrack
        self.status = status
        self.task_fail_reason = task_fail_reason
        self.coin_amount_to_sell = coinAmountToSell
        self.coin_amount_to_buy_in_trade_currency = coin_amount_to_buy_in_trade_currency
        self.coin_buy_or_sell_price = coinBuyOrSellPrice
        self.current_profit_percentage = 0
        self.current_trailing_level = 0
        self.price_tick_size = priceTickSize
        self.if_one_sell = ifOneSell
        # self.coolDownStoper = Stoper(60*60)
        self.sell_or_buy = sellOrBuy

        self.minimum_profit_percentage = minimumProfitPercentage
        self.maximum_buy_negative_percentage = maximumBuyNegativePercentage

        self.task_auto_delete = task_auto_delete
        self.task_creation_date = task_creation_date
        self.task_auto_delete_time = task_auto_delete_time

        self.sell_lock_level_step = SellLockLevelStep
        self.sell_trigger_minus = SellTriggerMinus
        self.sell_start_lock = SellStartLock
        self.buy_lock_level_step = BuyLockLevelStep
        self.buy_trigger_minus = BuyTriggerMinus
        self.buy_start_lock = BuyStartLock

        self.triggerBuyOrSell = False
        self.stop_task = False

        self.use_absolute_stop_loss = use_absolute_stop_loss
        self.absolute_stop_loss_value = absolute_stop_loss_value


        # triggerBuyOrSell: bool
        # coolDownStoper: int

        # DODAĆ TWORZENIE TRAILINGÓW W JAKIMŚ ODPOWIEDNIM MIEJSCU!!!!!
        # self.trailingLevelsSell = generate_stop_loss_levels(SellLockLevelStep,SellTriggerMinus,SellStartLock)
        # self.trailingLevelsBuy = generate_stop_loss_levels(BuyLockLevelStep,BuyTriggerMinus,BuyStartLock,lessThanZero=True)

    def CountCurrentProfitPercentage(self, currentPrice):
        try:
            if float(self.coin_buy_or_sell_price) == 0:
                self.current_trailing_level = 0  # uniknij dzielenia przez zero
                return

            change = currentPrice - float(self.coin_buy_or_sell_price)
            profit_percent = (change / float(self.coin_buy_or_sell_price)) * 100
            self.current_profit_percentage = profit_percent
        except Exception as e:
            print(f"###########\n\nCountCurrentProfitPercentage\n {e}  \n\n\n###########")
            print("current price",currentPrice)
            print("buy sell price",self.coin_buy_or_sell_price)

    def CheckIfSellOrBuyTrigger(self):
        try:
            # Absolute stop loss
            if self.sell_or_buy == "SELL":
                if self.use_absolute_stop_loss and self.current_profit_percentage <= -abs(self.absolute_stop_loss_value):
                    self.triggerBuyOrSell = True
                    return

            if self.current_trailing_level > 0:
                if self.sell_or_buy == "SELL":
                    trailingLevelPercentage = self.sell_start_lock + (self.sell_lock_level_step * (self.current_trailing_level - 1))
                    if self.current_profit_percentage <= (trailingLevelPercentage - self.sell_trigger_minus) and self.current_profit_percentage > self.minimum_profit_percentage:
                        self.triggerBuyOrSell = True

                elif self.sell_or_buy == "BUY":
                    buyTriggerPercentByLevel = abs(self.buy_start_lock) + (abs(self.buy_lock_level_step) * (self.current_trailing_level - 1))
                    if abs(self.current_profit_percentage) <= (buyTriggerPercentByLevel - abs(self.buy_trigger_minus)) and abs(self.current_profit_percentage) > abs(self.maximum_buy_negative_percentage):
                        self.triggerBuyOrSell = True
        except Exception as e:
            print(f"###########\n\nCheckIfSellOrBuyTrigger\n {e}  \n\n\n###########")

    def SetTrailingLevel(self):
        wasLevelChanged = False
        try:
            if self.sell_or_buy == "SELL":
                if self.current_profit_percentage > 0:
                    # print(self.currentProfitPercentage,self.SellStartLock)
                    if self.current_profit_percentage >= self.sell_start_lock:
                        reached_level = 1
                        percent_above_start = self.current_profit_percentage - self.sell_start_lock
                        reached_level += percent_above_start // self.sell_lock_level_step

                        if reached_level > self.current_trailing_level:
                            self.current_trailing_level = reached_level
                            wasLevelChanged = True

            elif self.sell_or_buy == "BUY":
                if self.current_profit_percentage < 0:
                    if abs(self.current_profit_percentage) >= abs(self.buy_start_lock):
                        reached_level = 1
                        percent_above_start = abs(self.current_profit_percentage) - abs(self.buy_start_lock)
                        reached_level += percent_above_start // abs(self.buy_lock_level_step)

                        if reached_level > self.current_trailing_level:
                            self.current_trailing_level = reached_level
                            wasLevelChanged = True
        except Exception as e:
            print(f"###########\n\nSetTrailingLevel\n {e}  \n\n\n###########")

        return wasLevelChanged

    def CheckHugeLoss(self):
        save = False
        if self.isHugeLoss == False and self.sell_or_buy == "SELL":
            if self.current_profit_percentage < -35:
                self.isHugeLoss = True
                #telegramNotifier.send_message(f"Uwaga task {self.pair} spadl ponizej -30% ! \n ID: {self.id},  \nCoinAmmount: {self.coinAmountToSell}  \nBuyPrice: {self.coinBuyOrSellPrice}")
                save = True
        elif self.isHugeLoss == True and self.sell_or_buy == "SELL":
            if self.current_profit_percentage > -15:
                self.isHugeLoss = False
                #telegramNotifier.send_message(f"Uwaga ODBICIE UTRACONEGO task {self.pair} spadl ponizej -30%, teraz wszedl powyzej -15%  \nto moze byc okazja do odzyskania czegos!  \n ID: {self.id},  \nCoinAmmount: {self.coinAmountToSell}  \nBuyPrice: {self.coinBuyOrSellPrice}")
                save = True

        return save

    def ChangeTaskToBuy(self, sellPrice, recievedCurrency):
        try:
            # self.coolDownStoper.start()
            self.sell_or_buy = "BUY"
            self.current_trailing_level = 0
            self.coin_amount_to_sell = 0
            self.current_profit_percentage = 0
            self.triggerBuyOrSell = False
            self.coin_buy_or_sell_price = sellPrice
            self.coin_amount_to_buy_in_trade_currency = recievedCurrency
        except Exception as e:
            print(f"###########\n\nChangeTaskToBuy\n {e}  \n\n\n###########")

    def ChangeTaskToSell(self, buyPrice, buyAmmount):
        try:
            self.sell_or_buy = "SELL"
            self.current_trailing_level = 0
            self.coin_amount_to_sell = buyAmmount
            self.current_profit_percentage = 0
            self.triggerBuyOrSell = False
            self.coin_buy_or_sell_price = buyPrice
            self.coin_amount_to_buy_in_trade_currency = 0
        except Exception as e:
            print(f"###########\n\nChangeTaskToSell\n {e}  \n\n\n###########")

    def RoundDownWithStep(self, val):
        try:
            # Upewniamy się, że priceTickSize to liczba ze stringa lub float
            step_raw = self.price_tick_size
            if isinstance(step_raw, float):
                step_str = format(step_raw, 'f')  # np. "0.00001000"
            else:
                step_str = str(step_raw)

            v = Decimal(str(val))
            s = Decimal(step_str)

            result = (v // s) * s
            return float(result)
        except (InvalidOperation, TypeError) as e:
            print(f"###########\n\nRoundDownWithStep\n {e}  \n\n\n###########")
            print(f"[!] RoundDownWithStep error: val={val}, step={self.price_tick_size}", e)
            return float(val)  # fallback — zwraca oryginalną wartość

    def round_quote_amount_to_step(self):
        try:
            value = Decimal(str(self.coin_amount_to_buy_in_trade_currency))
            step = Decimal(str(self.price_tick_size))

            precision = abs(step.as_tuple().exponent)
            quantize_str = '1.' + '0' * precision

            self.coin_amount_to_buy_in_trade_currency = value.quantize(Decimal(quantize_str), rounding=ROUND_DOWN)
        except Exception as e:
            print(f"###########\n\nround_quote_amount_to_step\n {e}  \n\n\n###########")

    def to_dict(self):
        return {
            "pair": self.pair,
            "coinAmountToSell": self.coin_amount_to_sell,
            "coinBuyOrSellPrice": self.coin_buy_or_sell_price,
            "currentProfitPercentage": self.current_profit_percentage,
            "currentTrailingLevel": self.current_trailing_level,
            "minimumProfitPercentage": self.minimum_profit_percentage,
            "priceTickSize": self.price_tick_size,
            "triggerBuyOrSell": self.triggerBuyOrSell,
            "SellOrBuy": self.sell_or_buy,
            "coinAmountToBuyInTradeCurrency": self.coin_amount_to_buy_in_trade_currency,
            "isHugeLoss":self.isHugeLoss,
            "ifOneSell":self.if_one_sell,
            "SellLockLevelStep": self.sell_lock_level_step,
            "SellTriggerMinus":self.sell_trigger_minus,
            "SellStartLock": self.sell_start_lock,
            "BuyLockLevelStep":self.buy_lock_level_step,
            "BuyTriggerMinus":self.buy_trigger_minus,
            "BuyStartLock":self.buy_start_lock
        }

    def __repr__(self):
        return (
            f"[{self.pair}],\n"
            # f"Side= {self.SellOrBuy},\n"
            # f"TaskId= {self.id!r},\n"
            # f"coinAmountToSell= {self.coinAmountToSell},\n"
            # f"coinBuyOrSellPrice= {self.coinBuyOrSellPrice},\n"
            # f"currentTrailingLevel= {self.currentTrailingLevel},\n"
            # f"triggerBuyOrSell= {self.triggerBuyOrSell},\n"
            # f"ifOneSell={self.ifOneSell},\n"
            # f"coinAmountToBuyInTradeCurrency={self.coinAmountToBuyInTradeCurrency},\n"
            # f"minimumProfitPercent = {self.minimumProfitPercentage},\n"
            # f"currentProfitPercentage={self.currentProfitPercentage},\n"
            # f"SellLockLevelStep={ self.SellLockLevelStep},\n"
            # f"SellTriggerMinus= {self.SellTriggerMinus},\n"
            # f"SellStartLock= {self.SellStartLock},\n"
            # f"BuyLockLevelStep= {self.BuyLockLevelStep},\n"
            # f"BuyTriggerMinus= {self.BuyTriggerMinus},\n"
            # f"BuyStartLock= {self.BuyStartLock}"
        )

    def get_long_or_short_term_trailing_levels(self):
        pass
