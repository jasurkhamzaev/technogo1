"""Continuous collection using native bot workers, policy and the existing index."""
import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from config import CRAWLER_DB_PATH
from technogo_crawler import canonicalize_url
from utils import is_safe_url
from .crawler import LiveCrawler
from .frontier import CrawlQueue

LOG = logging.getLogger(__name__)


class CollectingCrawler(LiveCrawler):
    def __init__(self, runtime, entries):
        super().__init__(runtime.store, runtime, max_pages=len(entries))
        self.entries = {row['url']: row for row in entries}
        self.discovered = {}
        self.completed = set()

    async def enqueue(self, url, depth=0, discovered_from='', force=False):
        canonical = canonicalize_url(url, discovered_from or None)
        if not canonical or self.should_skip_url(canonical) or discovered_from in self._nofollow:
            return
        if discovered_from:
            if len(self.discovered) < self.max_pages * 20:
                self.discovered.setdefault(canonical, (canonical, depth, discovered_from))
            return
        entry = self.entries.get(canonical, {})
        await super().enqueue(canonical, entry.get('depth', depth), '', force)

    async def write_record(self, record):
        previous = sum(self.outcomes[key] for key in ('inserted', 'updated', 'unchanged', 'duplicate'))
        await super().write_record(record)
        if sum(self.outcomes[key] for key in ('inserted', 'updated', 'unchanged', 'duplicate')) > previous:
            self.completed.add(record.url)


class ContinuousIndexer:
    def __init__(self, runtime):
        self.runtime = runtime
        path = os.getenv('TECHNOGO_FRONTIER_PATH', runtime.db.db_path + '.frontier.db')
        self.queue = CrawlQueue(path, max(100, int(os.getenv('TECHNOGO_COLLECTOR_QUEUE_LIMIT', '100000'))))
        self.batch_size = min(12, max(1, int(os.getenv('TECHNOGO_COLLECTOR_BATCH_SIZE', '4'))))
        self.budget = min(60, max(3, float(os.getenv('TECHNOGO_COLLECTOR_BUDGET_SECONDS', '25'))))
        self.interval = max(5, float(os.getenv('TECHNOGO_COLLECTOR_INTERVAL_SECONDS', '30')))
        self.refresh = max(3600, float(os.getenv('TECHNOGO_COLLECTOR_REFRESH_SECONDS', '86400')))
        self.task = None

    def enqueue(self, urls):
        entries = []
        for url in urls:
            canonical = canonicalize_url(url)
            if canonical and is_safe_url(canonical) and not self.runtime.guard.should_skip_url(canonical):
                entries.append((canonical, 0, 'discovery'))
        return self.queue.add(entries)

    def seed(self):
        urls = [url.strip() for url in os.getenv('TECHNOGO_LIVE_SEEDS', '').split(',') if url.strip()]
        # Resume discovery already performed by the original crawler. Read-only access.
        if Path(CRAWLER_DB_PATH).is_file():
            con = sqlite3.connect(Path(CRAWLER_DB_PATH).resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
            try:
                if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='urls'").fetchone():
                    urls.extend(row[0] for row in con.execute('SELECT url FROM urls LIMIT 1000'))
            finally:
                con.close()
        con = self.runtime.db._connect()
        try:
            urls.extend(row[0] for row in con.execute('SELECT url FROM documents LIMIT 100'))
        finally:
            con.close()
        return self.enqueue(urls)

    async def run_batch(self):
        entries = await asyncio.to_thread(self.queue.claim, self.batch_size, self.budget + 120)
        if not entries:
            return {'indexed': 0, 'claimed': 0, 'discovered': 0}
        await self.runtime.start()
        crawler = CollectingCrawler(self.runtime, entries)
        # All native workers in this runtime share robots, per-host pacing and cooldowns.
        report = await crawler.crawl([row['url'] for row in entries], self.budget)
        discovered = await asyncio.to_thread(self.queue.add, list(crawler.discovered.values()))
        for entry in entries:
            await asyncio.to_thread(self.queue.finish, entry['url'], entry['url'] in crawler.completed, self.refresh)
        report.update(indexed=report['inserted'] + report['updated'], claimed=len(entries), discovered=discovered)
        LOG.info('Collector batch %s', report)
        return report

    async def run(self):
        try:
            await asyncio.to_thread(self.seed)
        except (OSError, sqlite3.Error):
            LOG.exception('Initial seed import failed; continuing with the persisted queue')
        while True:
            try:
                await self.run_batch()
            except (OSError, sqlite3.Error, RuntimeError):
                LOG.exception('Collector batch failed; leased URLs remain recoverable')
            await asyncio.sleep(self.interval)

    def start(self):
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.run(), name='technogo-continuous-indexer')

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
