"""Keyless discovery → existing TechnoGOBot → existing index → unchanged TORA."""
import asyncio
from collections import OrderedDict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic
from urllib.parse import quote, unquote, urlsplit

import aiohttp

from config import CRAWLER_DB_PATH
from searchcore.network import PublicTCPConnector
from technogo_crawler import (TechnoGOCrawler, RobotsManager, HostRateLimiter,
                              DEFAULT_USER_AGENT, canonicalize_url, hostname_of)
from tora.language import detect_language
from utils import is_safe_content, is_safe_url, filter_search_results
from .crawler import LiveCrawler, trace_config
from .store import LiveStore
from .local import LocalSearch
from .collector import ContinuousIndexer
from .frontier import SharedHostRateLimiter

LOG = logging.getLogger(__name__)


def query_language(query, hint='uz'):
    if re.search('[\u0600-\u06ff]',query):
        return 'ar'
    language,_ = detect_language(query)
    return language if language in {'uz','ru','en','tr'} else hint if hint in {'uz','ru','en','tr','ar'} else 'uz'


class LiveSearchService:
    def __init__(self, db, engine):
        self.db, self.engine = db, engine
        self.store = LiveStore(db)
        self.local = LocalSearch(db,engine)
        self.search_local = self.local.search
        self.enabled = os.getenv('TECHNOGO_LIVE_ENABLED','true').lower() in {'1','true','yes'}
        self.open_discovery = os.getenv('TECHNOGO_LIVE_OPEN_DISCOVERY','true').lower() in {'1','true','yes'}
        self.budget = min(30,max(3,float(os.getenv('TECHNOGO_LIVE_BUDGET_SECONDS','12'))))
        self.page_timeout = min(15,max(2,float(os.getenv('TECHNOGO_LIVE_PAGE_SECONDS','7'))))
        self.max_pages = min(12,max(1,int(os.getenv('TECHNOGO_LIVE_MAX_PAGES','6'))))
        self.guard = TechnoGOCrawler(seeds=[])
        self.rate_limiter = HostRateLimiter(self.guard.default_delay)
        self.host_semaphores = self.guard.host_semaphores
        self.session = None
        self.robots = None
        self.responses = {}
        self._start_lock = asyncio.Lock()
        self._slots = asyncio.Semaphore(2)
        self._api_slots = asyncio.Semaphore(2)
        self._pending = {}
        self._recent = OrderedDict()
        self._cooldown = {}
        self._host_cooldown = {}
        self._sitemaps = OrderedDict()
        self.collector = ContinuousIndexer(self)
        self.rate_limiter = SharedHostRateLimiter(self.rate_limiter, self.collector.queue)

    def start_collector(self):
        if os.getenv('TECHNOGO_COLLECTOR_ENABLED', 'false' if os.getenv('VERCEL') else 'true').lower() in {'1','true','yes'}:
            self.collector.start()

    async def sitemap_urls(self, roots, query):
        bot=LiveCrawler(self.store,self,max_pages=1)
        urls=[]
        terms=re.findall(r'[^\W_]+',query.casefold())[:6]
        for root in roots[:1]:
            cached=self._sitemaps.get(root)
            if cached and monotonic()<cached[0]:
                discovered=cached[1]
            else:
                discovered=[]
                try:
                    async with asyncio.timeout(2):
                        for sitemap in (await bot.discover_sitemaps(root))[:1]:
                            sitemap=canonicalize_url(sitemap)
                            if not sitemap or bot.should_skip_url(sitemap):
                                continue
                            allowed,delay=await self.robots.can_fetch(sitemap)
                            if allowed:
                                await self.rate_limiter.wait(hostname_of(sitemap),delay)
                                discovered=(await bot.read_sitemap(sitemap))[:1000]
                except (TimeoutError,aiohttp.ClientError):
                    LOG.debug('Sitemap discovery timed out')
                self._sitemaps[root]=(monotonic()+600,discovered)
                while len(self._sitemaps)>32:
                    self._sitemaps.popitem(last=False)
            urls.extend(url for url in discovered if any(term in unquote(url).casefold() for term in terms))
        self.responses.pop(asyncio.current_task(),None)
        return urls[:8]

    async def start(self):
        async with self._start_lock:
            if self.session is not None and not self.session.closed:
                return
            self.session = aiohttp.ClientSession(
                connector=PublicTCPConnector(limit=8,limit_per_host=2),
                headers={'User-Agent':DEFAULT_USER_AGENT,'Accept-Language':'uz,ru,en,tr,ar;q=0.8'},
                timeout=aiohttp.ClientTimeout(total=8,connect=3),
                trace_configs=[trace_config(self)])
            self.robots = RobotsManager(self.session,DEFAULT_USER_AGENT)

    async def close(self):
        await self.collector.close()
        tasks=list(self._pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        if self.session:
            await self.session.close()
        self.local.close()

    def frontier_urls(self, query):
        """Use the startup's existing discovered-URL database, read-only."""
        if not Path(CRAWLER_DB_PATH).is_file():
            return []
        words = re.findall(r'[^\W_]+',query.lower())[:6]
        if not words:
            return []
        clauses = ' OR '.join('url LIKE ?' for _ in words)
        try:
            con = sqlite3.connect(Path(CRAWLER_DB_PATH).resolve().as_uri()+'?mode=ro',uri=True,timeout=1)
            try:
                return [row[0] for row in con.execute(f'SELECT url FROM urls WHERE {clauses} LIMIT 12', [f'%{word}%' for word in words])]
            finally:
                con.close()
        except sqlite3.Error:
            LOG.warning('Live discovery could not read the existing crawler frontier')
            return []

    async def open_search(self, query, language):
        """Official public MediaWiki search API; discover URLs, never index SERP snippets."""
        if not self.open_discovery:
            return []
        endpoint = f'https://{language}.wikipedia.org/w/api.php'
        if monotonic() < self._cooldown.get(endpoint,0):
            return []
        async with self._api_slots:
            await self.rate_limiter.wait(hostname_of(endpoint))
            try:
                async with self.session.get(endpoint,params={'action':'query','list':'search',
                        'srsearch':query,'srlimit':3,'srprop':'','format':'json','utf8':'1'},
                        timeout=aiohttp.ClientTimeout(total=4)) as response:
                    if response.status in {429,503}:
                        retry=response.headers.get('Retry-After','60')
                        try:
                            delay=float(retry)
                        except ValueError:
                            try:
                                delay=(parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds()
                            except (ValueError,TypeError):
                                delay=60
                        self._cooldown[endpoint]=monotonic()+max(delay,1)
                        return []
                    if response.status != 200:
                        return []
                    body=await response.content.read(1024*1024+1)
                    if len(body)>1024*1024:
                        return []
                    data=json.loads(body)
                    return [f'https://{language}.wikipedia.org/wiki/{quote(item["title"].replace(" ","_"),safe="")}'
                            for item in data.get('query',{}).get('search',[]) if is_safe_content(item.get('title',''))]
            except (aiohttp.ClientError,TimeoutError,ValueError):
                LOG.warning('Public live discovery is temporarily unavailable for language %s',language)
                return []
            finally:
                self.responses.pop(asyncio.current_task(),None)

    async def discover(self, query, language, local):
        languages=list(dict.fromkeys([language,'en']))
        jobs=[asyncio.create_task(self.open_search(query,lang)) for lang in languages]
        local=await local
        frontier=await asyncio.to_thread(self.frontier_urls,query)
        local_urls=[item['url'] for item in filter_search_results(local.get('results',[]))[:3]]
        direct=canonicalize_url(query)
        found=[]
        try:
            async with asyncio.timeout(4.5):
                for result in await asyncio.gather(*jobs):
                    found.extend(result)
        except TimeoutError:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs,return_exceptions=True)
        seeds=[url.strip() for url in os.getenv('TECHNOGO_LIVE_SEEDS','').split(',') if url.strip()]
        candidates=([direct] if direct else [])+seeds+found+frontier+local_urls
        roots=[]
        for source in seeds+local_urls:
            safe_source=canonicalize_url(source)
            if safe_source and is_safe_url(safe_source) and not self.guard.should_skip_url(safe_source):
                parts=urlsplit(safe_source)
                root=f'{parts.scheme}://{parts.netloc}/'
                if root not in roots:
                    roots.append(root)
        candidates.extend(await self.sitemap_urls(roots,query))
        # Seed homepages discover links with the bot's own worker; no search-engine scraping.
        candidates.extend(seeds)
        seen=set()
        safe=[]
        for url in candidates:
            normalized=canonicalize_url(url)
            if normalized and normalized not in seen and not self.guard.should_skip_url(normalized):
                if is_safe_url(normalized):
                    safe.append(normalized)
                    seen.add(normalized)
        return safe[:self.max_pages*2]

    async def refresh(self, query, language, local):
        await self.start()
        async with self._slots:
            start=monotonic()
            candidates=await self.discover(query,language,local)
            await asyncio.to_thread(self.collector.enqueue, candidates)
            crawler=LiveCrawler(self.store,self,max_pages=self.max_pages)
            if not candidates:
                return {'state':'unavailable','indexed':0,'discovered':0,'message':'Yangi internet manbasi topilmadi yoki ulanish mavjud emas.'}
            report=await crawler.crawl(candidates,max(1,self.budget-(monotonic()-start)))
            report.update(state='complete',indexed=report['inserted']+report['updated'],discovered=len(candidates),
                          elapsed_ms=round((monotonic()-start)*1000),provider='TechnoGOBot + public MediaWiki discovery')
            LOG.info('Live indexing discovered=%d indexed=%d blocked=%d',len(candidates),report['indexed'],report['blocked']+report['robots_blocked'])
            return report

    async def search(self, query, limit=20, offset=0, language='uz'):
        query=query.strip()
        if not query:
            return {'status':'success','query':'','results':[],'total':0,'has_more':False,
                    'live':{'state':'empty','indexed':0}}
        if not is_safe_content(query):
            return {'status':'success','query':query,'results':[],'total':0,'has_more':False,
                    'live':{'state':'blocked','indexed':0}}
        local_task=asyncio.create_task(asyncio.to_thread(self.search_local,query,limit,offset))
        if not self.enabled:
            local=await local_task
            local['results']=filter_search_results(local.get('results',[]))
            local['live']={'state':'disabled','indexed':0}
            return await asyncio.to_thread(self.store.annotate,local)
        key=(query.strip(),query_language(query,language))
        cached=self._recent.get(key)
        if cached and monotonic()<cached[0]:
            report={**cached[1],'cached':True}
        else:
            task=self._pending.get(key)
            if task is None:
                if len(self._pending)>=8:
                    local=await local_task
                    local['results']=filter_search_results(local.get('results',[]))
                    local['live']={'state':'busy','indexed':0}
                    return await asyncio.to_thread(self.store.annotate,local)
                task=asyncio.create_task(self.refresh(query,key[1],local_task))
                self._pending[key]=task
                def completed(done):
                    self._pending.pop(key,None)
                    if not done.cancelled() and done.exception() is None:
                        self._recent[key]=(monotonic()+30,done.result())
                        while len(self._recent)>64:
                            self._recent.popitem(last=False)
                task.add_done_callback(completed)
            try:
                report=await asyncio.shield(task)
            except (aiohttp.ClientError,TimeoutError,OSError):
                LOG.warning('Live refresh unavailable; returning real local results')
                report={'state':'unavailable','indexed':0}
        await local_task
        result=await asyncio.to_thread(self.search_local,query,limit,offset)
        result['results']=filter_search_results(result.get('results',[]))
        result['live']=report
        return await asyncio.to_thread(self.store.annotate,result)
