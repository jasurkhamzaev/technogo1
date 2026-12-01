"""Bounded ranked-query cache, invalidated by committed SQLite changes."""

from collections import OrderedDict
from concurrent.futures import Future
from pathlib import Path
import sqlite3
from threading import RLock
from time import monotonic


class RankedQueryCache:
    def __init__(self, database_path: str, *, capacity: int = 32, ttl: float = 15):
        self.path = database_path
        self.capacity = capacity
        self.ttl = ttl
        self._lock = RLock()
        self._connection = None
        self._identity = None
        self._version = None
        self._entries = OrderedDict()
        self._pending = {}

    def _revision(self):
        identity = Path(self.path).stat().st_ino
        if self._connection is None or identity != self._identity:
            if self._connection is not None:
                self._connection.close()
            self._connection = sqlite3.connect(self.path, check_same_thread=False, timeout=1)
            self._identity = identity
            self._entries.clear()
        # Unlike file timestamps, this also detects same-size updates in WAL mode.
        return identity, self._connection.execute('PRAGMA data_version').fetchone()[0]

    def get_or_compute(self, query, compute):
        with self._lock:
            revision = self._revision()
            if revision != self._version:
                self._entries.clear()
                self._version = revision
            cached = self._entries.get(query)
            if cached is not None and monotonic() < cached[0]:
                self._entries.move_to_end(query)
                return cached[1]
            key = (revision, query)
            future = self._pending.get(key)
            leader = future is None
            if leader:
                future = self._pending[key] = Future()
        if not leader:
            return future.result()
        try:
            value = compute()
            with self._lock:
                if self._revision() == revision:
                    self._entries[query] = (monotonic() + self.ttl, value)
                    self._entries.move_to_end(query)
                    while len(self._entries) > self.capacity:
                        self._entries.popitem(last=False)
            future.set_result(value)
            return value
        except BaseException as error:
            future.set_exception(error)
            raise
        finally:
            with self._lock:
                self._pending.pop(key, None)

    def close(self):
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
            self._entries.clear()
