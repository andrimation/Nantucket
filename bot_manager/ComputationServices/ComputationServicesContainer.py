from ComputationServices.TrendDetector import TrendDetector,MarketTrend,TrendHoldFilter
from ComputationServices.BuySellPossibleCheck import BuyOrSellCheck
from ComputationServices.CompressionDetector import CompressionDetector
from ComputationServices.ATRCalculator import ATRCalculator
from price_listener_15m import Candle15m
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True, slots=True)
class MarketSignals:
    current_trend_strength: float
    current_trend:MarketTrend
    is_compression: bool

class ComputationServicesContainer:
    def __init__(self):
        self.trendDetector: TrendDetector = TrendDetector(
        window= 150,
        slope_threshold= 0.00009,
        pullback_threshold= 0.7,
        exit_slope_multiplier= 0.2,
        exit_pullback_multiplier= 1.5,
        min_trend_bars= 55,
        vote_window= 45,
        vote_majority= 15
)
        self.hold_filter: TrendHoldFilter = TrendHoldFilter()
        self.buy_check_signal:BuyOrSellCheck = BuyOrSellCheck()
        self.atr_calc:ATRCalculator = ATRCalculator()
        self.compression_detector:CompressionDetector = CompressionDetector()

        self.current_trend_strength = 0
        self.current_trend = MarketTrend.RANGE
        self.current_compression = False

    def add_candle(self,InCandle:Candle15m):
        print(f"add_candle {type(InCandle.close)}   {type(InCandle.low)}")
        computed = self.trendDetector(np.float64(InCandle.close))
        self.current_trend_strength = self.trendDetector.get_trend_strength()
        self.current_trend = self.hold_filter(computed)

        signal = self.buy_check_signal.GetBuySellSignal(self.current_trend)
        atr = self.atr_calc.update(
            high=np.float64(InCandle.high),
            low=np.float64(InCandle.low),
            close=np.float64(InCandle.close)
        )

        if atr is not None:
            self.compression_detector.update(
                high=np.float64(InCandle.high),
                low=np.float64(InCandle.low),
                close=np.float64(InCandle.close),
                atr=atr,
                trend_strength=self.current_trend_strength
            )
        self.current_compression = self.compression_detector.is_in_confirmed_compression()

        print("trend strength ",self.current_trend_strength)
        print("current trend  ",self.current_trend)
        print("compression ",self.current_compression)


    def get_services_results(self)-> MarketSignals:

        outSignal = MarketSignals(
            current_trend_strength=self.current_trend_strength,
            current_trend=self.current_trend,
            is_compression=self.current_compression
        )

        return outSignal
