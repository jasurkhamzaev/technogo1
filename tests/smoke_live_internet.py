"""Opt-in REAL Internet smoke test. Uses an isolated SQLite index, not production data."""
import asyncio
import json
import os
from pathlib import Path
import sys
from time import time_ns

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
for stream in (sys.stdout,sys.stderr):
    if hasattr(stream,'reconfigure'):
        stream.reconfigure(encoding='utf-8',errors='replace')
os.environ.setdefault('TECHNOGO_LIVE_SEEDS','https://www.python.org/about/')
os.environ.setdefault('TECHNOGO_LIVE_BUDGET_SECONDS','20')

from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine
from realtime.service import LiveSearchService


async def main():
    folder=ROOT/'.qa'/'live-internet'/str(time_ns())
    folder.mkdir(parents=True,exist_ok=True)
    db=TechnoGODatabase(db_path=str(folder/'search.db'),json_path=str(folder/'index.json'),initial_sync=False,auto_sync=False)
    engine=TechnoGOSearchEngine(db)
    service=LiveSearchService(db,engine)
    try:
        result=await service.search('Python programming',language='en')
        print(json.dumps({'live':result['live'],'total':result['total'],
              'results':[{'title':r['title'],'url':r['url'],'indexed_at':r.get('indexed_at')} for r in result['results'][:3]]},ensure_ascii=True))
        assert result['total']>0 and result['results'], 'Real Internet crawl did not produce queryable results'
        assert result['live']['indexed']>0, 'Crawl did not complete indexing'
        assert any(item.get('indexed_by')=='TechnoGOBot' for item in result['results'])
        assert engine.search('Python programming')['results'], 'Indexed pages did not persist in local search'
        print('PASS: REAL INTERNET -> TechnoGOBot -> existing SQLite/FTS -> TORA -> local retrieval')
    finally:
        await service.close()
        engine.close()
        db.close()


if __name__=='__main__':
    asyncio.run(main())
