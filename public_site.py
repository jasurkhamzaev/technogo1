"""Public domain metadata; independent of retrieval, ranking and crawler policy."""
import os
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, SubElement, tostring

from fastapi import APIRouter
from fastapi.responses import Response

ROOT = Path(__file__).resolve().parent
router = APIRouter(include_in_schema=False)
PUBLIC_PATHS = ('/', '/about', '/name', '/technology', '/features', '/coverage',
                '/help', '/privacy', '/terms')


def site_origin() -> str:
    origin = os.getenv('PUBLIC_SITE_URL', 'https://technogo.uz').rstrip('/')
    parts = urlsplit(origin)
    if (parts.scheme not in {'http', 'https'} or not parts.hostname
            or parts.username or parts.password or parts.query or parts.fragment
            or parts.path):
        raise ValueError('PUBLIC_SITE_URL must be an HTTP(S) origin without a path or credentials')
    return origin


def canonical_metadata(path: str) -> str:
    url = escape(site_origin() + path, quote=True)
    return f'<link rel="canonical" href="{url}">\n<meta property="og:url" content="{url}">'


@router.get('/robots.txt')
async def robots():
    text = (ROOT / 'robots.txt').read_text(encoding='utf-8')
    lines = [f'Sitemap: {site_origin()}/sitemap.xml' if line.startswith('Sitemap:') else line
             for line in text.splitlines()]
    return Response('\n'.join(lines) + '\n', media_type='text/plain',
                    headers={'Cache-Control': 'public, max-age=300'})


@router.get('/sitemap.xml')
async def sitemap():
    tree = Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for path in PUBLIC_PATHS:
        SubElement(SubElement(tree, 'url'), 'loc').text = site_origin() + path
    return Response(tostring(tree, encoding='utf-8', xml_declaration=True),
                    media_type='application/xml',
                    headers={'Cache-Control': 'public, max-age=300'})
