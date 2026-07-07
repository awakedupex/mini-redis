import threading
import time
from typing import Optional


N_SHARDS = 16


class Shard:
    __slots__ = ("lock", "data")

    def __init__(self):
        self.lock = threading.Lock()
        self.data = {}


class Store:
    def __init__(self, n_shards: int = N_SHARDS):
        self.N_SHARDS = n_shards
        self.shards = [Shard() for _ in range(n_shards)]
        self._evictor_running = False
        self._evictor_thread = None

    def _shard(self, key: str) -> Shard:
        return self.shards[hash(key) & (self.N_SHARDS - 1)]

    def get(self, key: str) -> Optional[str]:
        shard = self._shard(key)
        with shard.lock:
            entry = shard.data.get(key)
            if entry is None:
                return None
            value, expiry = entry
            if expiry is not None and time.time() >= expiry:
                del shard.data[key]
                return None
            return value

    def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        shard = self._shard(key)
        expiry = None if ttl is None else time.time() + ttl
        with shard.lock:
            shard.data[key] = (value, expiry)

    def delete(self, key: str) -> bool:
        shard = self._shard(key)
        with shard.lock:
            if key not in shard.data:
                return False
            del shard.data[key]
            return True

    def expire(self, key: str, seconds: int) -> bool:
        shard = self._shard(key)
        with shard.lock:
            entry = shard.data.get(key)
            if entry is None:
                return False
            value, _ = entry
            shard.data[key] = (value, time.time() + seconds)
            return True

    def ttl(self, key: str) -> int:
        shard = self._shard(key)
        with shard.lock:
            entry = shard.data.get(key)
            if entry is None:
                return -2
            value, expiry = entry
            if expiry is None:
                return -1
            remaining = int(expiry - time.time())
            if remaining <= 0:
                del shard.data[key]
                return -2
            return remaining

    def save(self, path: str = "dump.db") -> None:
        from .persistence import save
        save(self, path)

    def load(self, path: str = "dump.db") -> None:
        from .persistence import load
        load(self, path)

    def start_evictor(self, interval_ms: int = 100) -> None:
        if self._evictor_running:
            return
        self._evictor_running = True

        def _evict_loop():
            while self._evictor_running:
                time.sleep(interval_ms / 1000.0)
                now = time.time()
                for shard in self.shards:
                    with shard.lock:
                        expired = [k for k, (_, exp) in shard.data.items()
                                   if exp is not None and now >= exp]
                        for k in expired:
                            del shard.data[k]

        self._evictor_thread = threading.Thread(target=_evict_loop, daemon=True)
        self._evictor_thread.start()

    def stop_evictor(self) -> None:
        self._evictor_running = False
        if self._evictor_thread and self._evictor_thread.is_alive():
            self._evictor_thread.join(timeout=2)
