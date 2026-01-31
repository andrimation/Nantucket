from ComputationServices.TrendDetector import MarketTrend

class BuyOrSellCheck:
    def __init__(self):
        self.last_trend = None

    def GetBuySellSignal(self,trend):

        # First Use
        # if self.last_trend is None and trend != MarketTrend.RANGE:
        #     self.last_trend = trend
        #     if trend == MarketTrend.DOWNTREND:
        #         return "SELL"
        #     elif trend == MarketTrend.UPTREND:
        #         return  "BUY"
        # First Use – tylko zapamiętaj
        if self.last_trend is None and trend != MarketTrend.RANGE:
            self.last_trend = trend
            return None

        # Next Uses
        if trend == MarketTrend.RANGE:
            return None
        elif trend == MarketTrend.UPTREND and self.last_trend == MarketTrend.DOWNTREND:
            self.last_trend = trend
            return  "BUY"
        elif trend == MarketTrend.DOWNTREND and self.last_trend == MarketTrend.UPTREND:
            self.last_trend = trend
            return "SELL"
        else:
            return None