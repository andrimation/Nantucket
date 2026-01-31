from collections import deque

class ATRCalculator:
    def __init__(self, period: int = 50):
        self.period = period
        self.tr_values = deque(maxlen=period)
        self.prev_close = None
        self.atr = None

    def reset(self):
        self.tr_values.clear()
        self.prev_close = None
        self.atr = None

    def update(self, high: float, low: float, close: float) -> float | None:
        """
        Wywołuj na ZAMKNIĘCIU świecy.
        Zwraca aktualne ATR albo None, jeśli jeszcze za mało danych.
        """

        if self.prev_close is None:
            # pierwsza świeca – nie da się policzyć TR
            self.prev_close = close
            return None

        tr = max(
            high - low,
            abs(high - self.prev_close),
            abs(low - self.prev_close),
        )

        self.tr_values.append(tr)
        self.prev_close = close

        if len(self.tr_values) < self.period:
            return None

        # klasyczny ATR = średnia z TR
        self.atr = sum(self.tr_values) / self.period
        return self.atr

    def get_atr(self) -> float | None:
        return self.atr
