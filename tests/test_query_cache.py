"""Cached search must remain fresh, isolated and deterministic across pages."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Event

import pytest

from searchcore.query_cache import RankedQueryCache
from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine


@pytest.fixture
def cache_database(tmp_path):
    path = str(tmp_path / 'cache.db')
    connection = sqlite3.connect(path)
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('CREATE TABLE values_table(value TEXT)')
    connection.execute("INSERT INTO values_table VALUES ('first')")
    connection.commit()
    yield path, connection
    connection.close()


def test_cached_value_invalidates_only_after_commit(cache_database):
    path, writer = cache_database
    cache = RankedQueryCache(path)
    calls = []
    def compute():
        calls.append(True)
        with sqlite3.connect(path) as reader:
            return reader.execute('SELECT value FROM values_table').fetchone()[0]
    try:
        assert cache.get_or_compute('query', compute) == 'first'
        writer.execute("UPDATE values_table SET value='other'")
        assert cache.get_or_compute('query', compute) == 'first'
        assert len(calls) == 1
        writer.commit()
        assert cache.get_or_compute('query', compute) == 'other'
        assert len(calls) == 2
    finally:
        cache.close()


def test_ttl_and_capacity_are_bounded(cache_database, monkeypatch):
    path, _ = cache_database
    clock = [100.0]
    monkeypatch.setattr('searchcore.query_cache.monotonic', lambda: clock[0])
    cache = RankedQueryCache(path, capacity=2, ttl=5)
    calls = []
    def compute():
        calls.append(True)
        return len(calls)
    try:
        assert cache.get_or_compute('a', compute) == 1
        assert cache.get_or_compute('a', compute) == 1
        clock[0] += 6
        assert cache.get_or_compute('a', compute) == 2
        cache.get_or_compute('b', compute)
        cache.get_or_compute('c', compute)
        assert cache.get_or_compute('a', compute) == 5
    finally:
        cache.close()


def test_simultaneous_identical_requests_share_work(cache_database):
    path, _ = cache_database
    cache = RankedQueryCache(path)
    started, release = Event(), Event()
    calls = []
    def compute():
        calls.append(True)
        started.set()
        assert release.wait(timeout=5)
        return 'ranked'
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(cache.get_or_compute, 'query', compute)
            assert started.wait(timeout=5)
            second = executor.submit(cache.get_or_compute, 'query', compute)
            release.set()
            assert first.result(timeout=5) == second.result(timeout=5) == 'ranked'
            assert len(calls) == 1
    finally:
        release.set()
        cache.close()


def test_engine_pagination_mutation_and_new_documents(tmp_path):
    db = TechnoGODatabase(db_path=str(tmp_path/'search.db'), auto_sync=False, initial_sync=False)
    engine = TechnoGOSearchEngine(db)
    def document(number):
        return {'url':f'https://example.com/article/{number}', 'title':f'Testtopic article {number}',
                'content':f'Testtopic information for article {number}. Research and information about this topic.',
                'description':f'Testtopic details {number}'}
    try:
        db._batch_save_to_sqlite([document(i) for i in range(5)])
        first = engine.search('testtopic', limit=2)
        second = engine.search('testtopic', limit=2, offset=2)
        assert first['total'] == second['total'] == 5
        assert not ({item['url'] for item in first['results']} & {item['url'] for item in second['results']})
        original_title = first['results'][0]['title']
        first['results'][0]['title'] = 'caller changed the response'
        assert engine.search('testtopic', limit=2)['results'][0]['title'] == original_title
        db._batch_save_to_sqlite([document(6)])
        assert engine.search('testtopic', limit=2)['total'] == 6
    finally:
        engine.close()
        db.close()
