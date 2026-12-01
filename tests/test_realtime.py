"""Exercise real bot workers and real SQLite/FTS with controlled HTTP responses."""
import asyncio
from collections import defaultdict
from dataclasses import replace
from types import SimpleNamespace

import aiohttp
import pytest

from realtime.crawler import LiveCrawler, trace_config
from realtime.service import LiveSearchService, query_language
from technogo_crawler import RobotsManager, DEFAULT_USER_AGENT, utc_now
from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine


TEXT='Testtopic is a practical technology research project. The website explains its architecture, development, learning resources and programming tools. This useful article contains detailed information and examples for readers around the world.'


class Content:
    def __init__(self, body): self.body=body
    async def read(self, size): return self.body[:size]
    async def iter_chunked(self,size):
        for i in range(0,len(self.body),size): yield self.body[i:i+size]


class Response:
    def __init__(self,url,body,status=200,content_type='text/html'):
        self.status=status
        self.url=url
        self.charset='utf-8'
        self.headers={'Content-Type':content_type}
        self.content=Content(body.encode())
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass


class HttpFixture:
    closed=False
    def __init__(self):
        self.calls=[]
        self.pages={}
        self.robots='User-agent: *\nDisallow: /blocked'
    def get(self,url,**kwargs):
        self.calls.append(url)
        if url.endswith('/robots.txt'):
            return Response(url,self.robots,content_type='text/plain')
        return Response(url,self.pages.get(url,'not found'),status=200 if url in self.pages else 404)
    async def close(self): self.closed=True


def page(text=TEXT,meta=''):
    return f'<html lang="en"><head><title>Testtopic research</title>{meta}</head><body><main><h1>Testtopic</h1><p>{text}</p></main></body></html>'


@pytest.fixture
def live(tmp_path):
    db=TechnoGODatabase(db_path=str(tmp_path/'live.db'),auto_sync=False,initial_sync=False)
    engine=TechnoGOSearchEngine(db)
    service=LiveSearchService(db,engine)
    service.session=HttpFixture()
    service.robots=RobotsManager(service.session,DEFAULT_USER_AGENT)
    yield service
    service.local.close()
    engine.close()
    db.close()


def run_crawl(service,urls):
    async def work():
        bot=LiveCrawler(service.store,service,max_pages=6)
        return await bot.crawl(urls,5)
    return asyncio.run(work())


def test_continuous_collector_follows_links_persists_and_ranks(live):
    root, child = 'https://example.org/start', 'https://example.org/detail'
    live.session.pages[root] = page().replace('</main>', f'<a href="{child}">Detailed research</a></main>')
    live.session.pages[child] = page(TEXT + ' Renewable energy research explains solar systems in detail.')
    assert live.collector.enqueue([root, root, 'https://youtube.com/watch?v=bad', 'http://127.0.0.1/private']) == 1

    async def work():
        first = await live.collector.run_batch()
        assert first['indexed'] == 1 and first['discovered'] == 1
        second = await live.collector.run_batch()
        assert second['indexed'] == 1
        assert live.engine.search('renewable energy')['results'][0]['url'] == child
        assert live.collector.queue.counts() == {'done': 2}
        assert live.collector.queue.claim() == []
    asyncio.run(work())


def test_collector_preserves_robots_noindex_and_nofollow(live):
    blocked = 'https://example.org/blocked'
    hidden = 'https://example.org/hidden'
    nofollow = 'https://example.org/nofollow'
    child = 'https://example.org/not-followed'
    live.session.pages[hidden] = page(meta='<meta name="robots" content="noindex">')
    live.session.pages[nofollow] = page(meta='<meta name="robots" content="nofollow">').replace('</main>', f'<a href="{child}">Link</a></main>')
    live.collector.enqueue([blocked, hidden, nofollow])
    report = asyncio.run(live.collector.run_batch())
    assert report['robots_blocked'] >= 1
    assert report['indexed'] == 1
    assert report['discovered'] == 0
    assert blocked not in live.session.calls and child not in live.session.calls
    assert live.collector.queue.counts() == {'done': 1, 'retry': 2}


def test_native_worker_indexes_updates_and_deduplicates(live):
    url='https://example.org/research'
    live.session.pages[url]=page()
    report=run_crawl(live,[url])
    assert report['inserted']==1
    assert live.engine.search('testtopic')['total']==1
    report=run_crawl(live,[url])
    assert report['unchanged']==1
    live.session.pages[url]=page(TEXT+' A new scientific update about renewable energy was published.')
    report=run_crawl(live,[url])
    assert report['updated']==1
    assert live.engine.search('renewable energy')['results']
    copy='https://another.example.org/copy'
    live.session.pages[copy]=live.session.pages[url]
    assert run_crawl(live,[copy])['duplicate']==1
    assert live.engine.search('testtopic')['total']==1
    result=live.store.annotate(live.engine.search('testtopic'))
    assert result['results'][0]['indexed_at']
    assert result['results'][0]['indexed_by']=='TechnoGOBot'
    # A later sync of an OLD crawler/JSON snapshot cannot replace the live content.
    live.db._batch_save_to_sqlite([{'url':url,'title':'Old version','content':'Old snapshot',
                                    'fetched_at':'2000-01-01T00:00:00+00:00'}])
    assert live.engine.search('renewable energy')['results']


def test_existing_blocks_robots_and_noindex_are_preserved(live):
    blocked='https://example.org/blocked'
    noindex='https://example.org/private'
    unsafe='https://example.org/unsafe'
    live.session.pages[blocked]=page()
    live.session.pages[noindex]=page(meta='<meta name="robots" content="noindex">')
    live.session.pages[unsafe]=page(TEXT+' casino')
    report=run_crawl(live,[blocked,noindex,unsafe,'https://youtube.com/watch?v=123','http://127.0.0.1/private'])
    assert report['robots_blocked']>=1
    assert blocked not in live.session.calls
    assert not any('youtube.com' in url or '127.0.0.1' in url for url in live.session.calls)
    assert live.engine.search('testtopic')['total']==0


def test_redirect_cannot_bypass_existing_exclusions(live):
    async def run():
        hook=trace_config(live).on_request_redirect[0]
        for destination in ['http://127.0.0.1/admin','https://youtube.com/watch?v=1','https://example.org/blocked']:
            params=SimpleNamespace(url='https://example.org/research',response=SimpleNamespace(headers={'Location':destination}))
            with pytest.raises(aiohttp.ClientError):
                await hook(None,None,params)
    asyncio.run(run())


def test_five_query_languages_do_not_drop_non_latin_text():
    assert query_language('ما هو الذكاء الاصطناعي','uz')=='ar'
    assert query_language('новости и образование для всех','uz')=='ru'
    assert query_language('the history and science of technology','uz')=='en'
    assert query_language('O‘zbekiston haqida ma’lumot','uz')=='uz'
    assert query_language('Türkiye için yeni eğitim ve teknoloji','tr')=='tr'


def test_arabic_page_is_queryable_without_changing_tora(live):
    url='https://example.org/arabic'
    text='الذكاء الاصطناعي هو مجال من مجالات علوم الحاسوب يهتم بتطوير الأنظمة والبرامج التي تستطيع التعلم وفهم المعلومات ومعالجة اللغة. '+('هذه مقالة تعليمية تشرح المعرفة والتكنولوجيا وتطبيقاتها في المجتمع والعلوم. '*5)
    live.session.pages[url]=f'<html lang="ar"><head><title>الذكاء الاصطناعي</title></head><body><main>{text}</main></body></html>'
    assert run_crawl(live,[url])['inserted']==1
    result=live.search_local('الذكاء الاصطناعي')
    assert result['results'][0]['url']==url
    con=live.db._connect()
    try:
        assert con.execute('SELECT language FROM documents WHERE url=?',(url,)).fetchone()[0]=='ar'
    finally:
        con.close()


def test_nofollow_prevents_worker_link_discovery(live):
    url='https://example.org/article'
    child='https://example.org/child'
    live.session.pages[url]=page(meta='<meta name="robots" content="nofollow">').replace('</main>',f'<a href="{child}">Another article</a></main>')
    live.session.pages[child]=page(TEXT+' Additional content.')
    assert run_crawl(live,[url])['inserted']==1
    assert child not in live.session.calls


def test_empty_discovery_keeps_local_results_without_fake_sources(live,monkeypatch):
    async def start(): pass
    async def discover(query,language,local):
        await local
        return []
    monkeypatch.setattr(live,'start',start)
    monkeypatch.setattr(live,'discover',discover)
    result=asyncio.run(live.search('unknown query',language='en'))
    assert result['results']==[]
    assert result['live']['state']=='unavailable'
