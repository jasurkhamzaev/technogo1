"""Opt-in real Internet + browser test, with a completely separate local index."""
import json
import os
from pathlib import Path
import socket
import sys
import threading
from time import time_ns

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
for stream in (sys.stdout,sys.stderr):
    if hasattr(stream,'reconfigure'):
        stream.reconfigure(encoding='utf-8',errors='replace')
folder=ROOT/'.qa'/'browser-live'/str(time_ns())
folder.mkdir(parents=True,exist_ok=True)
os.environ['TECHNOGO_DB_PATH']=str(folder/'search.db')
os.environ['TECHNOGO_JSON_PATH']=str(folder/'index.json')
os.environ['TECHNOGO_CRAWLER_DB_PATH']=str(folder/'crawler.db')
os.environ['TECHNOGO_JSONL_PATH']=str(folder/'pages.jsonl')
os.environ['TECHNOGO_LIVE_SEEDS']='https://www.python.org/about/'
os.environ['TECHNOGO_LIVE_BUDGET_SECONDS']='20'

import uvicorn
from playwright.sync_api import sync_playwright
import api


def run():
    listener=socket.socket()
    listener.bind(('127.0.0.1',0))
    port=listener.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(api.app,log_level='error',lifespan='off'))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(channel='chrome',headless=True)
            page=browser.new_page(viewport={'width':1440,'height':1000})
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/?q=Python+programming',wait_until='domcontentloaded')
            with page.expect_response(lambda response: '/api/search/live?' in response.url, timeout=45000) as live_response:
                # Start a fresh search while listening for the real indexing response.
                page.reload(wait_until='domcontentloaded')
            live_result=live_response.value.json()
            assert live_result['live']['indexed']>0, live_result['live']
            page.locator('.result-indexed-at').first.wait_for(timeout=10000)
            assert page.locator('#liveSearchStatus').count()==0
            assert page.locator('.result-title').count()>0
            assert page.locator('.result-indexed-at').count()>0
            page.screenshot(path=str(folder/'live-search-desktop.png'))
            result=page.request.get(f'http://127.0.0.1:{port}/api/search?q=Python+programming').json()
            assert result['ranked_by']=='tora'
            assert any(item.get('indexed_by')=='TechnoGOBot' for item in result['results'])
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(folder/'live-search-mobile.png'))
            assert not errors,errors
            print(json.dumps({'status':'PASS','real_results':len(result['results']),'ranked_by':result['ranked_by'],
                              'live':live_result['live'],'page_errors':errors,'artifacts':str(folder)},ensure_ascii=True))
            browser.close()
    finally:
        server.should_exit=True
        thread.join(timeout=15)
        listener.close()
        # Closing the event loop shuts down the already completed HTTP session.
        api.search_engine.close()


if __name__=='__main__':
    run()
