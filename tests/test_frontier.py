"""Durable crawl queue: retries, crash recovery, deduplication and bounds."""
from realtime.frontier import CrawlQueue


def test_queue_survives_restart_and_does_not_reset_a_lease(tmp_path, monkeypatch):
    monkeypatch.setattr('realtime.frontier.time.time', lambda: 1000)
    path = str(tmp_path / 'frontier.db')
    queue = CrawlQueue(path)
    entry = ('https://example.org/research', 2, 'https://example.org/')
    assert queue.add([entry, entry]) == 1
    assert queue.claim(1, lease_seconds=60)[0]['depth'] == 2
    restarted = CrawlQueue(path)
    assert restarted.add([entry]) == 0
    assert restarted.claim() == []
    monkeypatch.setattr('realtime.frontier.time.time', lambda: 1061)
    assert restarted.claim(1)[0]['url'] == entry[0]


def test_queue_workers_do_not_claim_the_same_url_and_retry_is_delayed(tmp_path, monkeypatch):
    now = [1000]
    monkeypatch.setattr('realtime.frontier.time.time', lambda: now[0])
    path = str(tmp_path / 'frontier.db')
    first, second = CrawlQueue(path), CrawlQueue(path)
    first.add([('https://example.org/a', 0, ''), ('https://example.org/b', 0, '')])
    first_url = first.claim(1)[0]['url']
    second_url = second.claim(1)[0]['url']
    assert first_url != second_url
    first.finish(first_url, False)
    second.finish(second_url, True, refresh_seconds=3600)
    assert first.claim() == []
    now[0] += 601
    rows = first.claim()
    assert len(rows) == 1 and rows[0]['url'] == first_url
    assert rows[0]['attempts'] == 1
    assert first.counts() == {'done': 1, 'running': 1}


def test_queue_capacity_limits_discovery(tmp_path):
    queue = CrawlQueue(str(tmp_path / 'frontier.db'), capacity=2)
    assert queue.add([(f'https://example.org/{index}', 0, '') for index in range(20)]) == 2
    assert len(queue.claim(20)) == 2


def test_host_pacing_and_retry_after_are_shared_across_workers(tmp_path, monkeypatch):
    monkeypatch.setattr('realtime.frontier.time.time', lambda: 1000)
    path = str(tmp_path / 'frontier.db')
    first, second = CrawlQueue(path), CrawlQueue(path)
    assert first.reserve_host('example.org', 1) == 0
    assert second.reserve_host('example.org', 3) == 3
    assert first.reserve_host('example.org', 1) == 6
    assert first.reserve_host('another.example', 1) == 0
    second.postpone_host('example.org', 120)
    assert first.reserve_host('example.org', 1) == 120
