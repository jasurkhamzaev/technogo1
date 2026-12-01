"""Durable crawl scheduling, separate from the search index and its cache revision."""
from pathlib import Path
import asyncio
import sqlite3
import time


class CrawlQueue:
    def __init__(self, path: str, capacity: int = 100000):
        self.path, self.capacity = str(path), capacity
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        con = self.connect()
        try:
            con.execute('PRAGMA journal_mode=WAL')
            con.execute('''CREATE TABLE IF NOT EXISTS crawl_queue (
                url TEXT PRIMARY KEY, depth INTEGER NOT NULL, source TEXT NOT NULL,
                due REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                state TEXT NOT NULL DEFAULT 'pending', last_outcome TEXT NOT NULL DEFAULT '')''')
            con.execute('CREATE INDEX IF NOT EXISTS crawl_due ON crawl_queue(due,depth)')
            con.execute('''CREATE TABLE IF NOT EXISTS host_pacing (
                host TEXT PRIMARY KEY, last_slot REAL NOT NULL, delay REAL NOT NULL,
                blocked_until REAL NOT NULL DEFAULT 0)''')
            con.commit()
        finally:
            con.close()

    def connect(self):
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    def add(self, entries):
        """Insert new canonical URLs only; never reset existing retry/refresh deadlines."""
        con = self.connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            remaining = max(0, self.capacity - con.execute('SELECT count(*) FROM crawl_queue').fetchone()[0])
            inserted = 0
            for url, depth, source in entries:
                if inserted >= remaining:
                    break
                inserted += con.execute('INSERT OR IGNORE INTO crawl_queue(url,depth,source,due) VALUES(?,?,?,?)',
                                        (url, depth, source, time.time())).rowcount
            con.commit()
            return inserted
        finally:
            con.close()

    def claim(self, limit=4, lease_seconds=120):
        """Lease atomically across workers; expired leases recover after a restart."""
        con = self.connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            rows = con.execute('SELECT * FROM crawl_queue WHERE due<=? ORDER BY due,depth LIMIT ?',
                               (time.time(), limit)).fetchall()
            for row in rows:
                con.execute("UPDATE crawl_queue SET state='running',due=? WHERE url=?",
                            (time.time() + lease_seconds, row['url']))
            con.commit()
            return [dict(row) for row in rows]
        finally:
            con.close()

    def finish(self, url, success, refresh_seconds=86400):
        con = self.connect()
        try:
            row = con.execute('SELECT attempts FROM crawl_queue WHERE url=?', (url,)).fetchone()
            if row is None:
                return
            attempts = 0 if success else row['attempts'] + 1
            delay = refresh_seconds if success else min(21600, 300 * 2 ** min(attempts, 6))
            con.execute('UPDATE crawl_queue SET state=?,due=?,attempts=?,last_outcome=? WHERE url=?',
                        ('done' if success else 'retry', time.time() + delay, attempts,
                         'indexed' if success else 'not_indexed', url))
            con.commit()
        finally:
            con.close()

    def counts(self):
        con = self.connect()
        try:
            return dict(con.execute('SELECT state,count(*) FROM crawl_queue GROUP BY state').fetchall())
        finally:
            con.close()

    def reserve_host(self, host, delay):
        con = self.connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM host_pacing WHERE host=?', (host,)).fetchone()
            now = time.time()
            spacing = max(delay, row['delay'] if row else 0)
            slot = max(now, row['last_slot'] + spacing, row['blocked_until']) if row else now
            con.execute('''INSERT INTO host_pacing(host,last_slot,delay) VALUES(?,?,?)
                ON CONFLICT(host) DO UPDATE SET last_slot=excluded.last_slot,delay=excluded.delay''',
                        (host, slot, spacing))
            con.commit()
            return max(0, slot - now)
        finally:
            con.close()

    def postpone_host(self, host, seconds):
        con = self.connect()
        try:
            con.execute('''INSERT INTO host_pacing(host,last_slot,delay,blocked_until) VALUES(?,0,0,?)
                ON CONFLICT(host) DO UPDATE SET blocked_until=max(blocked_until,excluded.blocked_until)''',
                        (host, time.time() + seconds))
            con.commit()
        finally:
            con.close()


class SharedHostRateLimiter:
    """Retain native pacing and coordinate it with the standalone collector."""
    def __init__(self, native, queue):
        self.native, self.queue = native, queue

    @property
    def default_delay(self):
        return self.native.default_delay

    @default_delay.setter
    def default_delay(self, value):
        self.native.default_delay = value

    async def wait(self, host, robots_delay=0):
        await self.native.wait(host, robots_delay)
        wait = await asyncio.to_thread(self.queue.reserve_host, host, max(self.default_delay, robots_delay))
        if wait > 0:
            await asyncio.sleep(wait)
