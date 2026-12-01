"""One entry point for the web app, search CLI and responsible crawler."""
from __future__ import annotations

import argparse
import asyncio
import sys

from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine


def print_results(engine: TechnoGOSearchEngine, query: str) -> None:
    response = engine.search(query, limit=10)
    if not response['results']:
        print("Ma'lumot topilmadi.")
    for position, row in enumerate(response['results'], 1):
        print(f"{position}. [{row['score']:.4f}] {row['title']}\n   {row['url']}")


def main() -> None:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description='TechnoGO Search Engine')
    commands = parser.add_subparsers(dest='command')
    commands.add_parser('serve', help='Web ilovani ishga tushirish')
    search = commands.add_parser('search', help='Indeksdan qidirish')
    search.add_argument('query', nargs='+')
    commands.add_parser('cli', help='Interaktiv qidiruv')
    commands.add_parser('sync', help='JSON, JSONL va crawler bazasini import qilish')
    crawl = commands.add_parser('crawl', help='Sahifalarni yig‘ish va indekslash')
    crawl.add_argument('url', nargs='+')
    crawl.add_argument('--max-pages', type=int, default=30)
    collect = commands.add_parser('collect', help='Internet sahifalarini uzluksiz yig‘ish va lokal indekslash')
    collect.add_argument('--seed', nargs='*', default=[], help='Boshlang‘ich ochiq URLlar')
    collect.add_argument('--once', action='store_true', help='Bir navbatni bajarib yakunlash')
    args = parser.parse_args()

    if args.command in {None, 'serve'}:
        from api import run_server
        run_server()
        return

    db = TechnoGODatabase(initial_sync=False, auto_sync=False)
    try:
        if args.command == 'sync':
            print(f"Sinxronlandi: {db.force_sync()} ta yozuv.")
        elif args.command == 'collect':
            import json
            import logging
            from realtime.service import LiveSearchService
            logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
            engine = TechnoGOSearchEngine(db)
            service = LiveSearchService(db, engine)

            async def collect_pages():
                try:
                    await asyncio.to_thread(service.collector.enqueue, args.seed)
                    if args.once:
                        await asyncio.to_thread(service.collector.seed)
                        print(json.dumps(await service.collector.run_batch(), ensure_ascii=False))
                    else:
                        await service.collector.run()
                finally:
                    await service.close()

            try:
                asyncio.run(collect_pages())
            except KeyboardInterrupt:
                print('Bot to‘xtadi; navbat diskda saqlandi.')
            finally:
                engine.close()
        elif args.command == 'crawl':
            from technogo_crawler import TechnoGOCrawler
            crawler = TechnoGOCrawler(args.url, output=db.jsonl_path,
                                      max_pages=max(1, args.max_pages), concurrency=2)
            asyncio.run(crawler.run())
            count = db._sync_from_jsonl(force=True)
            print(f"Yig'ildi: {crawler.stats.stored}; indeksga import: {count}.")
            if crawler.stats.stored == 0:
                raise SystemExit("Sahifa saqlanmadi. robots.txt, tarmoq va URLni tekshiring.")
        else:
            engine = TechnoGOSearchEngine(db)
            if args.command == 'search':
                print_results(engine, ' '.join(args.query))
            else:
                while True:
                    try:
                        query = input('Qidiruv (exit — chiqish): ').strip()
                    except (EOFError, KeyboardInterrupt):
                        break
                    if query.lower() in {'exit', 'quit'}:
                        break
                    if query:
                        print_results(engine, query)
    finally:
        db.close()


if __name__ == '__main__':
    main()
