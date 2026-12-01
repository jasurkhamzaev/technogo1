"""Domain discovery and HTTPS authentication integration checks."""
from xml.etree.ElementTree import fromstring

import pytest
from fastapi.testclient import TestClient

from api import app
from auth import database
from auth.auth_security import delete_session
from public_site import PUBLIC_PATHS, site_origin
from security.rate_limit import global_rate_limiter


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('PUBLIC_SITE_URL', 'https://technogo.uz')
    monkeypatch.setattr(database, 'DB_FILE', str(tmp_path / 'users.json'))
    monkeypatch.setattr(global_rate_limiter, 'history', {})
    connection = TestClient(app, base_url='https://technogo.uz', follow_redirects=False)
    yield connection
    token = connection.cookies.get('technogo_token')
    if token:
        delete_session(token)
    connection.close()


def test_sitemap_contains_only_public_routes(client):
    response = client.get('/sitemap.xml')
    assert response.status_code == 200
    urls = [node.text for node in fromstring(response.content).iter()
            if node.tag.endswith('}loc')]
    assert urls == ['https://technogo.uz' + path for path in PUBLIC_PATHS]
    for url in urls:
        page = client.get(url)
        assert page.status_code == 200
        assert f'<link rel="canonical" href="{url}">' in page.text


def test_robots_keeps_exclusions_and_advertises_real_domain(client):
    response = client.get('/robots.txt')
    assert response.status_code == 200
    assert 'Sitemap: https://technogo.uz/sitemap.xml' in response.text
    assert 'yourdomain' not in response.text
    for path in ['/admin/', '/private/', '/api/', '/login', '/register', '/dashboard']:
        assert f'Disallow: {path}' in response.text


def test_query_pages_are_not_advertised_for_indexing(client):
    response = client.get('/?q=hello')
    assert response.headers['x-robots-tag'] == 'noindex, follow'
    assert 'https://technogo.uz/?q=' not in response.text
    assert 'https://untrusted.example' not in client.get('/', headers={'host': 'untrusted.example'}).text


@pytest.mark.parametrize('origin', ['https://example.com/path', 'https://user:pass@example.com',
                                  'https://example.com?q=hello', 'javascript:alert(1)'])
def test_site_origin_rejects_non_origins(monkeypatch, origin):
    monkeypatch.setenv('PUBLIC_SITE_URL', origin)
    with pytest.raises(ValueError):
        site_origin()


def test_https_login_cookie_and_account_access(client):
    credentials = {'email': 'domain@example.com', 'password': 'DomainPassword123'}
    assert client.post('/api/v1/auth/register', json={'username': 'domain_user', **credentials}).status_code == 200
    response = client.post('/api/v1/auth/login', json=credentials)
    assert response.status_code == 200
    assert '; secure' in response.headers['set-cookie'].lower()
    assert '; httponly' in response.headers['set-cookie'].lower()
    assert client.get('/account').status_code == 200


def test_site_indexer_never_enqueues_account_or_external_pages():
    from index_site import PublicSiteCrawler
    # URL restriction runs before any fetch or persistence.
    bot = object.__new__(PublicSiteCrawler)
    bot.public_urls = {'https://technogo.uz/'}
    for url in ['https://technogo.uz/account', 'https://technogo.uz/?q=test', 'https://other.example/']:
        assert bot.should_skip_url(url)
