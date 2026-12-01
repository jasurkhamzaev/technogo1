"""Run with python3 tests/browser_identity_smoke.py for isolated visual/flow QA."""
import json
import socket
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn
from playwright.sync_api import sync_playwright
from auth import database
from api import app
from api import live_search
live_search.enabled=False  # Account-flow QA must not crawl production URLs.


def run():
    artifacts = ROOT / '.qa'
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='identity-users-') as temporary:
        database.DB_FILE = str(Path(temporary) / 'users.json')
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level='error', lifespan='off'))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel='chrome', headless=True)
                page = browser.new_page(viewport={'width': 1512, 'height': 1100}, device_scale_factor=1)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                base = f'http://127.0.0.1:{port}'
                page.goto(base + '/register', wait_until='domcontentloaded')
                assert 'TechnoID' not in page.inner_text('body')
                page.screenshot(path=str(artifacts / 'technoid-register-desktop.png'), full_page=True)
                page.set_viewport_size({'width':360,'height':800})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Register mobile overflow'
                page.screenshot(path=str(artifacts / 'account-register-mobile.png'), full_page=True)
                page.set_viewport_size({'width':1512,'height':1100})
                page.locator('[name=username]').fill('visual_test')
                page.locator('[name=email]').fill('visual@example.com')
                page.locator('[name=password]').fill('StrongPassword123')
                page.locator('[name=terms]').check()
                page.locator('#authSubmit').click()
                page.locator('#onboardingServices').wait_for(state='visible')
                page.locator('#saveOnboarding').click()
                page.locator('#onboardingReady').wait_for(state='visible')
                page.locator('#readyLink').click()
                page.wait_for_url('**/account')
                page.locator('.account-banner').wait_for()
                assert page.locator('.service-tile svg').count() >= 3, 'Local service icons are missing'
                assert page.locator('.account-sidebar nav svg').count() >= 9, 'Sidebar icons are missing'
                page.screenshot(path=str(artifacts / 'technoid-account-desktop.png'), full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Desktop overflow'
                assert 'TechnoID' not in page.inner_text('body')
                page.locator('#accountSettingsSearch').fill('parol')
                page.locator('#settingsResults a').first.wait_for()
                assert '/account/security' in page.locator('#settingsResults a').first.get_attribute('href')
                page.locator('#accountSettingsSearch').press('Enter')
                page.wait_for_url('**/account/security')
                page.locator('#passwordForm').wait_for()
                page.goto(base + '/account/profile', wait_until='domcontentloaded')
                page.locator('[name=display_name]').fill('Visual Account')
                page.locator('[name=bio]').fill('A real browser flow test')
                page.locator('[data-color=orange]').click()
                page.locator('#profileForm button[type=submit]').click()
                page.locator('#accountToast').wait_for(state='visible')
                page.reload(wait_until='domcontentloaded')
                page.locator('[name=display_name]').wait_for()
                assert page.locator('[name=display_name]').input_value() == 'Visual Account'
                page.goto(base + '/account/services', wait_until='domcontentloaded')
                page.locator('[data-toggle-service=images]').click()
                page.locator('[data-toggle-service=images]').filter(has_text='Hisobdan').wait_for()
                page.goto(base + '/account', wait_until='domcontentloaded')
                page.locator('.account-banner').wait_for()
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(artifacts / 'technoid-account-mobile.png'), full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile overflow'
                assert page.locator('.account-mobile-nav').is_visible()
                page.locator('.account-mobile-nav a[data-mobile-section=profile]').click()
                page.wait_for_url('**/account/profile')
                page.locator('#profileForm').wait_for()
                page.screenshot(path=str(artifacts / 'account-profile-mobile.png'), full_page=True)
                page.locator('.account-mobile-nav a[data-mobile-section=overview]').click()
                page.wait_for_url('**/account')
                page.locator('.account-banner').wait_for()
                for width in [360,768]:
                    page.set_viewport_size({'width':width,'height':844})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Account overflow at {width}px'
                page.set_viewport_size({'width':390,'height':844})
                page.locator('#accountMenu').click()
                assert page.locator('#accountSidebar').is_visible()
                assert page.locator('#accountBackdrop').is_visible()
                page.locator('#closeAccountMenu').click()
                assert not page.locator('#accountSidebar').is_visible()
                page.locator('#accountMenu').click()
                page.locator('#accountSidebar [data-section=security]').click()
                page.locator('#passwordForm').wait_for()
                page.goto(base + '/', wait_until='domcontentloaded')
                page.locator('#searchInput').fill('Toshkent')
                page.wait_for_timeout(800)
                assert page.locator('.tora-badge').evaluate("el => getComputedStyle(el).visibility === 'hidden'")
                assert page.locator('.explore-link').count() == 0
                page.goto(base + '/?q=Salom&cat=translate',wait_until='domcontentloaded')
                page.locator('#translationStatus').filter(has_text='hali ulanmagan').wait_for()
                assert page.locator('#transOutputText').input_value() == ''
                # Existing-account login must also work with password-manager autofill
                # in registration-only controls, not only register-then-auto-login.
                page.request.post(base + '/api/v1/auth/logout')
                page.goto(base + '/login?next=/account/profile',wait_until='domcontentloaded')
                assert page.locator('[name=username]').is_disabled()
                assert page.locator('[name=terms]').is_disabled()
                page.evaluate("document.querySelector('[name=username]').value='visual@example.com'")
                page.locator('[name=email]').fill('visual@example.com')
                page.locator('[name=password]').fill('WrongPassword123')
                page.locator('#authSubmit').click()
                page.locator('#authFeedback.error').wait_for(state='visible')
                assert not page.locator('#authSubmit').is_disabled()
                page.locator('[name=password]').fill('StrongPassword123')
                page.locator('#authSubmit').click()
                page.wait_for_url('**/account/profile')
                page.locator('#profileForm').wait_for()
                assert page.locator('[name=display_name]').input_value() == 'Visual Account'
                page.goto(base + '/account',wait_until='domcontentloaded')
                page.locator('.account-banner').wait_for()
                assert page.request.get(base + '/api/v1/account').status == 200
                page.screenshot(path=str(artifacts / 'landing-suggestions-mobile.png'), full_page=True)
                assert not errors, errors
                print(json.dumps({'status':'PASS','flows':['registration','onboarding','existing-account login with autofill','wrong password retry','cookie session','login return URL','profile persistence','service activation','mobile sidebar','suggestions layering'],'page_errors':errors,'artifacts':str(artifacts)}))
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            listener.close()


if __name__ == '__main__':
    run()
