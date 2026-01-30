from enum import Enum
from collections import deque
import numpy as np

class MarketTrend(Enum):
    UPTREND = "UPTREND"
    DOWNTREND = "DOWNTREND"
    RANGE = "RANGE"

class TrendDetector:
    def __init__(
        self,
        window: int = 50,
        slope_threshold: float = 0.00009,
        pullback_threshold: float = 0.7,
        exit_slope_multiplier: float = 0.2,
        exit_pullback_multiplier: float = 1.5,
        min_trend_bars: int = 55,
        vote_window: int = 45,
        vote_majority: int = 15,
    ):
        self.window = window
        self.slope_threshold = slope_threshold
        self.pullback_threshold = pullback_threshold
        self.exit_slope = slope_threshold * exit_slope_multiplier
        self.exit_pullback = pullback_threshold * exit_pullback_multiplier
        self.min_trend_bars = min_trend_bars

        self.prices = deque(maxlen=window)

        self.last_high = None
        self.last_low = None

        self.current_trend = MarketTrend.RANGE
        self.trend_age = 0

        self.trend_votes = deque(maxlen=vote_window)
        self.vote_majority = vote_majority

        # 🔥 NOWE: siła trendu
        self.last_trend_strength: float = 0.0

    def __call__(self, price: float) -> MarketTrend:
        self.prices.append(price)
        print("trend detector prices: ",self.prices)
        if len(self.prices) < self.window:
            print("trend detector return due length: ", len(self.prices))
            self.last_trend_strength = 0.0
            return MarketTrend.RANGE

        prices_np = np.array(self.prices)

        # 1️⃣ Nachylenie (regresja liniowa)
        x = np.arange(len(prices_np))
        slope, _ = np.polyfit(x, prices_np, 1)
        slope_norm = slope / prices_np.mean()

        # 🔥 SIŁA TRENDU (ciągła wartość)
        self.last_trend_strength = abs(slope_norm) / self.slope_threshold

        # 2️⃣ Struktura HH / HL / LH / LL
        current_high = prices_np.max()
        current_low = prices_np.min()

        if self.last_high is None:
            self.last_high = current_high
            self.last_low = current_low
            self.last_trend_strength = 0.0
            return MarketTrend.RANGE

        hh = current_high > self.last_high
        hl = current_low > self.last_low
        lh = current_high < self.last_high
        ll = current_low < self.last_low

        self.last_high = current_high
        self.last_low = current_low

        # 3️⃣ Pullback
        pullback = (current_high - price) / current_high

        # =====================================================
        # 🔒 UTRZYMANIE AKTUALNEGO TRENDU
        # =====================================================

        if self.current_trend == MarketTrend.UPTREND:
            self.trend_age += 1

            if self.trend_age < self.min_trend_bars:
                return self._vote(MarketTrend.UPTREND)

            if slope_norm < self.exit_slope or pullback > self.exit_pullback:
                self._reset_trend()
            else:
                return self._vote(MarketTrend.UPTREND)

        if self.current_trend == MarketTrend.DOWNTREND:
            self.trend_age += 1

            if self.trend_age < self.min_trend_bars:
                return self._vote(MarketTrend.DOWNTREND)

            if slope_norm > -self.exit_slope or pullback > self.exit_pullback:
                self._reset_trend()
            else:
                return self._vote(MarketTrend.DOWNTREND)

        # =====================================================
        # 🚀 WYKRYCIE NOWEGO TRENDU
        # =====================================================

        if (
            slope_norm > self.slope_threshold
            and hh
            and hl
            and pullback < self.pullback_threshold
        ):
            self._set_trend(MarketTrend.UPTREND)
            return self._vote(MarketTrend.UPTREND)

        if (
            slope_norm < -self.slope_threshold
            and lh
            and ll
        ):
            self._set_trend(MarketTrend.DOWNTREND)
            return self._vote(MarketTrend.DOWNTREND)

        self._reset_trend()
        return self._vote(MarketTrend.RANGE)

    # =====================================================
    # 🔧 METODY POMOCNICZE
    # =====================================================

    def _set_trend(self, trend: MarketTrend):
        if self.current_trend != trend:
            self.current_trend = trend
            self.trend_age = 0

    def _reset_trend(self):
        self.current_trend = MarketTrend.RANGE
        self.trend_age = 0
        self.last_trend_strength = 0.0

    def _vote(self, trend: MarketTrend) -> MarketTrend:
        self.trend_votes.append(trend)

        if self.trend_votes.count(MarketTrend.UPTREND) >= self.vote_majority:
            return MarketTrend.UPTREND

        if self.trend_votes.count(MarketTrend.DOWNTREND) >= self.vote_majority:
            return MarketTrend.DOWNTREND

        return MarketTrend.RANGE

    # =====================================================
    # 🔓 PUBLICZNY ACCESSOR
    # =====================================================

    def get_trend_strength(self) -> float:
        """
        Zwraca siłę ostatnio wykrywanego trendu.

        0.0   -> brak trendu
        ~1.0  -> ledwo trend
        2–3   -> zdrowy trend
        >3.0  -> silny impuls
        """
        return self.last_trend_strength

class TrendHoldFilter:
    """
    WARSTWA WYJŚCIOWA – stabilizuje zwracany trend.
    """

    def __init__(self, hold_bars: int = 10):
        self.hold_bars = hold_bars
        self.hold_counter = 0
        self.held_trend = MarketTrend.RANGE

    def __call__(self, computed_trend: MarketTrend) -> MarketTrend:
        # 🔁 Jeśli wykryto realny trend – reset hold
        if computed_trend in (MarketTrend.UPTREND, MarketTrend.DOWNTREND):
            self.held_trend = computed_trend
            self.hold_counter = self.hold_bars
            return self.held_trend

        # ⏳ Jeśli jesteśmy w holdzie – ignorujemy RANGE
        if self.hold_counter > 0:
            self.hold_counter -= 1
            return self.held_trend

        # 🟡 Brak holda – oddaj to co faktycznie wykryto
        return computed_trend