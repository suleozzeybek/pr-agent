"""Bellek içi iş kuyruğu: tek worker, PR başına birleştirme.

- Tek worker: aynı anda tek ajan çalışır (Docker ve API maliyeti sınırlı,
  aynı dala iki paralel push olmaz).
- Birleştirme: bir PR kuyrukta beklerken yeni push gelirse sadece en son olay
  işlenir.
Sınır: süreç yeniden başlarsa bekleyen işler kaybolur. Kalıcılık için Redis/RQ gerekir.
"""

import queue
import threading


class PRQueue:
    def __init__(self, handler, log=print):
        self.handler = handler
        self.log = log
        self._pending: dict[tuple[str, int], dict] = {}
        self._keys: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()

    def submit(self, event: dict) -> bool:
        """Yeni iş eklendiyse True, bekleyen işle birleştirildiyse False döner."""
        key = (event["repository"]["full_name"], event["pull_request"]["number"])
        with self._lock:
            is_new = key not in self._pending
            self._pending[key] = event
        if is_new:
            self._keys.put(key)
        return is_new

    def join(self) -> None:
        self._keys.join()

    def _worker(self) -> None:
        while True:
            key = self._keys.get()
            with self._lock:
                event = self._pending.pop(key)
            try:
                self.log(self.handler(event))
            except Exception as e:  # worker thread'i ölmesin
                self.log(f"job {key} crashed: {e}")
            finally:
                self._keys.task_done()
