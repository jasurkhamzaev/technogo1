"""Adapter; TechnoGOBot's fetch, parser, workers and exclusion rules are unchanged."""
import asyncio
from time import monotonic
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from dataclasses import replace
from urllib.parse import urljoin, urlsplit

import aiohttp
from bs4 import BeautifulSoup

from technogo_crawler import TechnoGOCrawler, canonicalize_url, hostname_of
from utils import is_safe_url


class LiveCrawler(TechnoGOCrawler):
    def __init__(self, store, runtime, max_pages=6):
        super().__init__(seeds=[],max_pages=max_pages,concurrency=2)
        self.store = store
        self.runtime = runtime
        self.rate_limiter = runtime.rate_limiter
        self.host_semaphores = runtime.host_semaphores
        self.session = runtime.session
        self.robots = runtime.robots
        self.outcomes = {'inserted':0,'updated':0,'unchanged':0,'duplicate':0,'blocked':0}
        self.final_urls = {}
        self._nofollow = set()

    async def enqueue(self, url, depth=0, discovered_from='', force=False):
        if discovered_from in self._nofollow:
            return
        await super().enqueue(url,depth,discovered_from,force)

    def should_skip_url(self, url):
        return super().should_skip_url(url) or not is_safe_url(url)

    async def fetch(self, url):
        if self.should_skip_url(url) or not canonicalize_url(url):
            self.outcomes['blocked'] += 1
            return None
        if monotonic() < self.runtime._host_cooldown.get(hostname_of(url),0):
            return None
        try:
            async with asyncio.timeout(self.runtime.page_timeout):
                result = await super().fetch(url)
            if not result:
                return None
            status, content_type, raw = result
            soup = BeautifulSoup(raw,'html.parser')
            directives = ' '.join(str(tag.get('content','')) for tag in soup.find_all('meta',attrs={'name':lambda name: name and name.lower() in {'robots','technogobot'}})).lower()
            final, header_directives = self.runtime.responses.pop(asyncio.current_task(),(url,''))
            all_directives=directives+' '+header_directives.lower()
            if any(flag in all_directives for flag in ('noindex','none','noarchive','nosnippet','max-snippet:0')):
                self.outcomes['blocked'] += 1
                return None
            self.final_urls[url] = final
            if 'nofollow' in all_directives:
                self._nofollow.update((url,final))
            return status,content_type,raw
        except TimeoutError:
            self.stats.errors += 1
            return None
        finally:
            self.runtime.responses.pop(asyncio.current_task(),None)

    async def write_record(self, record):
        final = self.final_urls.get(record.url,record.url)
        canonical = record.canonical_url
        # A publisher's canonical hint cannot redirect indexing to another host.
        if hostname_of(canonical) != hostname_of(final) or self.should_skip_url(canonical):
            canonical = final
        if record.url in self._nofollow:
            self._nofollow.add(canonical)
        allowed,_ = await self.robots.can_fetch(canonical)
        if not allowed:
            self.outcomes['blocked'] += 1
            return
        language = 'ar' if any('\u0600' <= ch <= '\u06ff' for ch in record.text[:1000]) else record.language
        writing = asyncio.create_task(asyncio.to_thread(self.store.save, replace(record,language=language), canonical))
        try:
            result = await asyncio.shield(writing)
        except asyncio.CancelledError:
            result = await writing
            self.outcomes[result] += 1
            raise
        self.outcomes[result] += 1

    async def crawl(self, urls, budget):
        for url in urls:
            await self.enqueue(url)
        workers = [asyncio.create_task(self.worker(i)) for i in range(2)]
        timed_out = False
        try:
            async with asyncio.timeout(budget):
                await self.frontier.join()
        except TimeoutError:
            timed_out = True
        finally:
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers,return_exceptions=True)
        self.outcomes['duplicate'] += self.stats.duplicate_content
        return {**self.outcomes,'robots_blocked':self.stats.robots_blocked,
                'errors':self.stats.errors,'timed_out':timed_out}


def trace_config(runtime):
    trace = aiohttp.TraceConfig()
    async def redirect(session,context,params):
        location = params.response.headers.get('Location','')
        target = canonicalize_url(urljoin(str(params.url),location))
        if not target or not is_safe_url(target) or runtime.guard.should_skip_url(target):
            raise aiohttp.ClientError('Redirect excluded by existing crawler rules')
        if urlsplit(str(params.url)).path == '/robots.txt':
            if urlsplit(target).path != '/robots.txt':
                raise aiohttp.ClientError('Unsafe robots redirect')
        else:
            allowed,delay = await runtime.robots.can_fetch(target)
            if not allowed:
                raise aiohttp.ClientError('Redirect disallowed by robots.txt')
            await runtime.rate_limiter.wait(hostname_of(target),delay)
    async def response(session,context,params):
        runtime.responses[asyncio.current_task()] = (str(params.response.url),params.response.headers.get('X-Robots-Tag',''))
        if params.response.status in {429,503}:
            retry=params.response.headers.get('Retry-After','60')
            try:
                seconds=float(retry)
            except ValueError:
                try:
                    seconds=(parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds()
                except (ValueError,TypeError):
                    seconds=60
            runtime._host_cooldown[hostname_of(str(params.response.url))]=monotonic()+max(1,seconds)
            await asyncio.to_thread(runtime.collector.queue.postpone_host,
                                    hostname_of(str(params.response.url)), max(1,seconds))
    trace.on_request_redirect.append(redirect)
    trace.on_request_end.append(response)
    return trace
