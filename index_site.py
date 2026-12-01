"""Index this site's public pages with the existing bot and existing local index.

Run after DNS and HTTPS are live: python index_site.py
No alternate DNS, localhost override or crawler-policy bypass is used.
"""
import asyncio
import json

from config import DB_PATH, INDEX_JSON_PATH
from public_site import PUBLIC_PATHS, site_origin
from realtime.crawler import LiveCrawler
from realtime.service import LiveSearchService
from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine


class PublicSiteCrawler(LiveCrawler):
    """Limit this administrative crawl to the explicitly public site pages."""
    def __init__(self, store, runtime):
        self.public_urls = {site_origin() + path for path in PUBLIC_PATHS}
        super().__init__(store, runtime, max_pages=len(self.public_urls))

    def should_skip_url(self, url):
        return url not in self.public_urls or super().should_skip_url(url)


async def main() -> int:
    db = TechnoGODatabase(db_path=DB_PATH, json_path=INDEX_JSON_PATH,
                         initial_sync=False, auto_sync=False)
    engine = TechnoGOSearchEngine(db)
    service = LiveSearchService(db, engine)
    try:
        await service.start()
        bot = PublicSiteCrawler(service.store, service)
        report = await bot.crawl([site_origin() + path for path in PUBLIC_PATHS], budget=60)
        report['site'] = site_origin()
        print(json.dumps(report, ensure_ascii=True))
        return 0 if report['inserted'] + report['updated'] + report['unchanged'] else 2
    finally:
        await service.close()
        engine.close()
        db.close()


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
