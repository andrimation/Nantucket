from collections import deque
from dataclasses import dataclass

@dataclass
class Candle:
    high: float
    low: float
    close: float
    atr: float
    trend_strength: float


class CompressionDetector:
    def __init__(
        self,
        window: int = 15,
        max_range_pct: float = 5.0,
        atr_flat_threshold: float = 3.9,
        trend_strength_max: float = 9.5,
        confirm_bars: int = 5,   # <-- NOWE
    ):
        self.window = window
        self.max_range_pct = max_range_pct
        self.atr_flat_threshold = atr_flat_threshold
        self.trend_strength_max = trend_strength_max
        self.confirm_bars = confirm_bars

        self.buffer = deque(maxlen=window)
        self._confirm_counter = 0

    def update(
        self,
        high: float,
        low: float,
        close: float,
        atr: float,
        trend_strength: float,
    ):
        """Wywołuj na każdej ZAMKNIĘTEJ świecy"""
        self.buffer.append(
            Candle(
                high=high,
                low=low,
                close=close,
                atr=atr,
                trend_strength=trend_strength,
            )
        )

        # aktualizacja licznika potwierdzeń
        if self.is_in_compression():
            self._confirm_counter += 1
        else:
            self._confirm_counter = 0

    def is_in_compression(self) -> bool:
        """
        Surowa detekcja:
        Czy OSTATNIE `window` świec tworzy strefę kompresji
        """

        if len(self.buffer) < self.window:
            return False

        highs = [c.high for c in self.buffer]
        lows = [c.low for c in self.buffer]
        atrs = [c.atr for c in self.buffer]
        trends = [c.trend_strength for c in self.buffer]

        max_high = max(highs)
        min_low = min(lows)
        mid_price = (max_high + min_low) / 2

        # 1️⃣ Zakres ceny jest wąski
        price_range_pct = (max_high - min_low) / mid_price * 100
        if price_range_pct > self.max_range_pct:
            return False

        # 2️⃣ Zmienność jest niska / malejąca
        avg_atr = sum(atrs) / len(atrs)
        if avg_atr > atrs[0] * self.atr_flat_threshold:
            return False

        # 3️⃣ Brak trendu
        if max(trends) > self.trend_strength_max:
            return False

        return True

    def is_in_confirmed_compression(self) -> bool:
        """
        Kompresja POTWIERDZONA:
        surowa kompresja utrzymuje się przez >= confirm_bars świec
        """
        return self._confirm_counter >= self.confirm_bars
