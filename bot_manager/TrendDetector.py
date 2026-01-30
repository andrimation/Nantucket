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
        window: int = 150,
        slope_threshold: float = 0.00009,
        pullback_threshold: float = 0.7,
        exit_slope_multiplier: float = 0.2,
        exit_pullback_multiplier: float = 1.5,
        min_trend_bars: int = 55,
        vote_window: int = 45,
        vote_majority: int = 15,
    ):
        print("[INIT] create new trend detector")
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

        self.last_trend_strength: float = 0.0

    def __call__(self, price: float) -> MarketTrend:
        print("\n[CALL] price =", price)
        print("[STATE BEFORE] len(prices) =", len(self.prices),
              "current_trend =", self.current_trend,
              "trend_age =", self.trend_age,
              "last_high =", self.last_high,
              "last_low =", self.last_low,
              "trend_votes =", list(self.trend_votes))

        self.prices.append(price)
        print("[STEP 1] appended price, len(prices) =", len(self.prices))

        if len(self.prices) < self.window:
            self.last_trend_strength = 0.0
            print("[RETURN A] len(prices) < window → RANGE, strength=0.0")
            return MarketTrend.RANGE

        prices_np = np.array(self.prices)

        # 1️⃣ SLOPE
        x = np.arange(len(prices_np))
        slope, _ = np.polyfit(x, prices_np, 1)
        slope_norm = slope / prices_np.mean()

        self.last_trend_strength = abs(slope_norm) / self.slope_threshold

        print("[STEP 2] slope =", slope,
              "slope_norm =", slope_norm,
              "trend_strength =", self.last_trend_strength)

        # 2️⃣ HH / HL / LH / LL
        current_high = prices_np.max()
        current_low = prices_np.min()

        print("[STEP 3] current_high =", current_high,
              "current_low =", current_low)

        if self.last_high is None:
            self.last_high = current_high
            self.last_low = current_low
            self.last_trend_strength = 0.0
            print("[RETURN B] last_high is None → init highs, RANGE, strength=0.0")
            return MarketTrend.RANGE

        hh = current_high > self.last_high
        hl = current_low > self.last_low
        lh = current_high < self.last_high
        ll = current_low < self.last_low

        print("[STEP 4] hh =", hh, "hl =", hl, "lh =", lh, "ll =", ll)

        self.last_high = current_high
        self.last_low = current_low

        # 3️⃣ Pullback
        pullback = (current_high - price) / current_high
        print("[STEP 5] pullback =", pullback,
              "pullback_threshold =", self.pullback_threshold)

        # =====================================================
        # 🔒 UTRZYMANIE TRENDU
        # =====================================================

        if self.current_trend == MarketTrend.UPTREND:
            self.trend_age += 1
            print("[STEP 6A] IN UPTREND, trend_age =", self.trend_age)

            if self.trend_age < self.min_trend_bars:
                print("[RETURN C] hold UPTREND (min_trend_bars)")
                return self._vote(MarketTrend.UPTREND)

            if slope_norm < self.exit_slope or pullback > self.exit_pullback:
                print("[STEP 6B] EXIT UPTREND → reset")
                self._reset_trend()
            else:
                print("[RETURN D] keep UPTREND")
                return self._vote(MarketTrend.UPTREND)

        if self.current_trend == MarketTrend.DOWNTREND:
            self.trend_age += 1
            print("[STEP 7A] IN DOWNTREND, trend_age =", self.trend_age)

            if self.trend_age < self.min_trend_bars:
                print("[RETURN E] hold DOWNTREND (min_trend_bars)")
                return self._vote(MarketTrend.DOWNTREND)

            if slope_norm > -self.exit_slope or pullback > self.exit_pullback:
                print("[STEP 7B] EXIT DOWNTREND → reset")
                self._reset_trend()
            else:
                print("[RETURN F] keep DOWNTREND")
                return self._vote(MarketTrend.DOWNTREND)

        # =====================================================
        # 🚀 NOWY TREND
        # =====================================================

        if (
            slope_norm > self.slope_threshold
            and hh
            and hl
            and pullback < self.pullback_threshold
        ):
            print("[STEP 8] NEW UPTREND detected")
            self._set_trend(MarketTrend.UPTREND)
            print("[RETURN G] vote UPTREND")
            return self._vote(MarketTrend.UPTREND)

        if (
            slope_norm < -self.slope_threshold
            and lh
            and ll
        ):
            print("[STEP 9] NEW DOWNTREND detected")
            self._set_trend(MarketTrend.DOWNTREND)
            print("[RETURN H] vote DOWNTREND")
            return self._vote(MarketTrend.DOWNTREND)

        print("[STEP 10] NO TREND CONDITIONS MET → reset")
        self._reset_trend()
        print("[RETURN I] RANGE after reset, strength =", self.last_trend_strength)
        return self._vote(MarketTrend.RANGE)

    # =====================================================
    # 🔧 HELPERS
    # =====================================================

    def _set_trend(self, trend: MarketTrend):
        print("[SET TREND]", trend)
        if self.current_trend != trend:
            self.current_trend = trend
            self.trend_age = 0

    def _reset_trend(self):
        print("[RESET TREND] reset to RANGE, strength=0.0")
        self.current_trend = MarketTrend.RANGE
        self.trend_age = 0
        self.last_trend_strength = 0.0

    def _vote(self, trend: MarketTrend) -> MarketTrend:
        self.trend_votes.append(trend)
        print("[VOTE] appended", trend,
              "votes =", list(self.trend_votes))

        if self.trend_votes.count(MarketTrend.UPTREND) >= self.vote_majority:
            print("[VOTE RESULT] UPTREND")
            return MarketTrend.UPTREND

        if self.trend_votes.count(MarketTrend.DOWNTREND) >= self.vote_majority:
            print("[VOTE RESULT] DOWNTREND")
            return MarketTrend.DOWNTREND

        print("[VOTE RESULT] RANGE")
        return MarketTrend.RANGE

    def get_trend_strength(self) -> float:
        print("[GET STRENGTH]", self.last_trend_strength)
        return self.last_trend_strength


class TrendHoldFilter:
    """
    WARSTWA WYJŚCIOWA – stabilizuje zwracany trend.
    """

    def __init__(self, hold_bars: int = 100):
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