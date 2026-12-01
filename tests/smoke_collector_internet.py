"""Opt-in: real collect CLI -> persistent frontier -> real local TORA search."""
import json
import os
from pathlib import Path
import subprocess
import sys
from time import time_ns

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):
        stream.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
folder = ROOT / '.qa' / 'collector-internet' / str(time_ns())
folder.mkdir(parents=True)
env = {**os.environ, 'TECHNOGO_DB_PATH': str(folder / 'search.db'),
       'TECHNOGO_JSON_PATH': str(folder / 'index.json'),
       'TECHNOGO_CRAWLER_DB_PATH': str(folder / 'crawler.db'),
       'TECHNOGO_JSONL_PATH': str(folder / 'pages.jsonl'),
       'TECHNOGO_LIVE_SEEDS': '', 'TECHNOGO_COLLECTOR_BATCH_SIZE': '2',
       'TECHNOGO_COLLECTOR_BUDGET_SECONDS': '25', 'PYTHONIOENCODING': 'utf-8'}
completed = subprocess.run([sys.executable, 'main.py', 'collect', '--once', '--seed',
                            'https://en.wikipedia.org/wiki/Python_(programming_language)',
                            'https://www.python.org/about/'], cwd=ROOT, env=env,
                           capture_output=True, text=True, encoding='utf-8', timeout=65)
print(completed.stdout)
if completed.returncode:
    print(completed.stderr)
assert completed.returncode == 0
reports = [json.loads(line) for line in completed.stdout.splitlines() if line.startswith('{')]
assert reports and reports[-1]['indexed'] > 0, completed.stderr
assert reports[-1]['discovered'] > 0, 'No durable follow-up links were collected'

from realtime.frontier import CrawlQueue
from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine

queue = CrawlQueue(str(folder / 'search.db.frontier.db'))
assert queue.counts().get('pending', 0) > 0
db = TechnoGODatabase(db_path=str(folder / 'search.db'), json_path=str(folder / 'index.json'),
                     initial_sync=False, auto_sync=False)
engine = TechnoGOSearchEngine(db)
try:
    result = engine.search('Python')
    assert result['results'] and result['ranked_by'] == 'tora'
    print(json.dumps({'status': 'PASS', 'report': reports[-1], 'queue_after_restart': queue.counts(),
                      'results': [{'title': row['title'], 'url': row['url']} for row in result['results'][:2]],
                      'ranked_by': result['ranked_by']}, ensure_ascii=True))
finally:
    engine.close()
    db.close()
