import time
import threading
from collections import deque
from datetime import datetime


class OrderRateCounter:
    def __init__(
        self,
        window_sec: int = 60,
        log_threshold: int = 600,
        log_file: str = "ordersCount.txt",
        min_log_interval: int = 5,   # sekundy
    ):
        self.window_sec = window_sec
        self.log_threshold = log_threshold
        self.min_log_interval = min_log_interval

        self.events = deque()
        self.lock = threading.Lock()

        self._last_log_ts = 0.0

        # otwieramy plik RAZ
        self._log_fp = open(log_file, "a", buffering=1)  # line-buffered

    def add(self):
        now = time.time()
        with self.lock:
            self.events.append(now)
            self._cleanup(now)
            self._check_and_log(now)

    def rate(self) -> int:
        now = time.time()
        with self.lock:
            self._cleanup(now)
            return len(self.events)

    def _cleanup(self, now: float):
        cutoff = now - self.window_sec
        while self.events and self.events[0] < cutoff:
            self.events.popleft()

    def _check_and_log(self, now: float):
        rate = len(self.events)

        if rate <= self.log_threshold:
            return

        if now - self._last_log_ts < self.min_log_interval:
            return

        self._last_log_ts = now

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._log_fp.write(f"{ts} | orders_last_{self.window_sec}s={rate}\n")

    def close(self):
        self._log_fp.close()
