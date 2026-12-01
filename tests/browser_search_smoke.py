"""Real search rendering, pagination, latency and out-of-order response checks."""
import json
from pathlib import Path
import socket
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn
from playwright.sync_api import sync_playwright
from api import app, search_engine
from api import live_search
live_search.enabled=False  # This regression suite tests local performance, not public sites.


def run():
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level='error', lifespan='off'))
    thread = threading.Thread(target=server.run, kwargs={'sockets':[listener]}, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='chrome',headless=True)
            page = browser.new_page(viewport={'width':1440,'height':1000})
            errors = []
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/?q=Maqsad',wait_until='domcontentloaded')
            page.wait_for_function("() => document.querySelectorAll('.result-card').length === 20")
            assert page.locator('#liveSearchStatus').count() == 0
            (ROOT/'.qa').mkdir(exist_ok=True)
            page.screenshot(path=str(ROOT/'.qa/search-desktop-compact.png'))
            feedback = page.locator('.result-feedback').first
            assert not feedback.get_attribute('open')
            feedback.locator('summary').click()
            assert feedback.locator('.rating-star').first.is_visible()
            feedback.locator('summary').click()
            page.locator('#loadMoreBtn').click()
            page.wait_for_function("() => document.querySelectorAll('.result-card').length === 40")
            links = page.locator('.result-title').evaluate_all('(items)=>items.map(item=>item.href)')
            assert len(set(links)) == 40, 'Pagination repeated a result'
            assert page.locator('#loadMoreBtn').evaluate('el=>el === el.parentElement.lastElementChild')
            timings = page.evaluate('''async () => {
                const times=[];
                for(let i=0;i<5;i++) {
                    const start=performance.now();
                    const response=await fetch('/api/search?q=Maqsad&limit=20&offset=0');
                    const data=await response.json();
                    if(data.results.length!==20) throw new Error('Missing real results');
                    times.push(Math.round((performance.now()-start)*100)/100);
                }
                return times;
            }''')
            # Delay only a genuine backend response to simulate an unreliable network.
            page.evaluate('''() => {
                const nativeFetch=window.fetch.bind(window);
                window.fetch=async (...args)=>{
                    const response=await nativeFetch(...args);
                    if(String(args[0]).startsWith('/api/search?q=Maqsad')) {
                        window.slowSearchReached=true;
                        await new Promise(resolve=>setTimeout(resolve,400));
                    }
                    return response;
                };
            }''')
            page.evaluate("window.triggerSearch('Maqsad')")
            page.wait_for_function('() => window.slowSearchReached === true')
            page.evaluate("window.triggerSearch('Toshkent')")
            page.wait_for_function("() => document.querySelectorAll('.result-card').length === 20")
            expected = page.evaluate("async()=> (await (await fetch('/api/search?q=Toshkent&limit=20')).json()).results.map(item=>item.url)")
            page.wait_for_timeout(500)
            assert page.locator('.result-title').evaluate_all('(items)=>items.map(item=>item.href)') == expected
            assert page.locator('#searchInput').input_value() == 'Toshkent'
            page.evaluate('window.slowSearchReached=false; window.triggerSearch("Maqsad")')
            page.wait_for_function('() => window.slowSearchReached === true')
            page.locator('#resultsLogo').click()
            page.wait_for_timeout(500)
            assert not page.locator('body').evaluate('el=>el.classList.contains("searched")')
            assert page.locator('.result-card').count() == 0
            assert '?' not in page.url
            page.goto(f'http://127.0.0.1:{port}/?q=Toshkent',wait_until='domcontentloaded')
            page.wait_for_function("() => document.querySelectorAll('.result-card').length === 20")
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile search overflow'
            (ROOT/'.qa').mkdir(exist_ok=True)
            page.screenshot(path=str(ROOT/'.qa/search-mobile.png'),full_page=True)
            assert not errors, errors
            print(json.dumps({'status':'PASS','repeated_api_ms':timings,'checks':['real results','pagination','stale response ignored','home navigation cancels pending search','mobile layout'],'page_errors':errors}))
            browser.close()
    finally:
        server.should_exit=True
        thread.join(timeout=10)
        listener.close()
        search_engine.close()


if __name__ == '__main__':
    run()
