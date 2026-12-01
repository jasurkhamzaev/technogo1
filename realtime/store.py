"""Live crawl metadata beside the existing documents and FTS index."""
from hashlib import sha256
from threading import RLock

from technogo_engine import normalize_text, normalize_url, now_iso
from utils import is_safe_url, is_safe_content


class LiveStore:
    def __init__(self, db):
        self.db = db
        self.lock = RLock()
        con = db._connect()
        try:
            con.execute('''CREATE TABLE IF NOT EXISTS live_documents (
                url TEXT PRIMARY KEY, indexed_at TEXT NOT NULL,
                checked_at TEXT NOT NULL, source TEXT NOT NULL)''')
            con.execute('CREATE INDEX IF NOT EXISTS idx_live_content_hash ON documents(content_hash)')
            # Existing importers keep working, but older snapshots cannot undo a live update.
            con.execute('''CREATE TRIGGER IF NOT EXISTS live_keep_newer_page
                BEFORE UPDATE ON documents
                WHEN EXISTS(SELECT 1 FROM live_documents WHERE url=OLD.url)
                 AND julianday(NEW.fetched_at)<julianday(OLD.fetched_at)
                BEGIN SELECT RAISE(IGNORE); END''')
            con.commit()
        finally:
            con.close()

    def save(self, record, final_url=None):
        url = normalize_url(final_url or record.canonical_url or record.url)
        if not url or not is_safe_url(url) or not all(is_safe_content(value) for value in (record.title, record.description, record.text)):
            return 'blocked'
        text = normalize_text(record.text)[:120000]
        digest = sha256(text.encode('utf-8')).hexdigest()
        with self.lock:
            con = self.db._connect()
            try:
                old = con.execute('SELECT content_hash,title,description FROM documents WHERE url=?', (url,)).fetchone()
                duplicate = con.execute('SELECT url FROM documents WHERE content_hash=? AND url<>? LIMIT 1', (digest,url)).fetchone()
                if duplicate and not old:
                    return 'duplicate'
                timestamp = now_iso()
                if old and old['content_hash'] == digest and old['title'] == record.title and old['description'] == record.description:
                    con.execute('UPDATE live_documents SET checked_at=? WHERE url=?',(timestamp,url))
                    con.commit()
                    return 'unchanged'
                saved = self.db._batch_save_to_sqlite([{'url':url, 'title':record.title,
                    'description':record.description, 'content':text, 'fetched_at':record.fetched_at,
                    'status_code':record.status}])
                if saved != 1:
                    raise RuntimeError('Live document could not be written to the existing index')
                con.execute('UPDATE documents SET language=? WHERE url=?',(record.language,url))
                con.execute('''INSERT INTO live_documents(url,indexed_at,checked_at,source) VALUES(?,?,?,?)
                    ON CONFLICT(url) DO UPDATE SET indexed_at=excluded.indexed_at,
                    checked_at=excluded.checked_at,source=excluded.source''',
                    (url,timestamp,timestamp,'TechnoGOBot'))
                con.commit()
                return 'updated' if old else 'inserted'
            finally:
                con.close()

    def annotate(self, result):
        con = self.db._connect()
        try:
            for item in result.get('results',[]):
                row = con.execute('SELECT indexed_at,checked_at,source FROM live_documents WHERE url=?',(item['url'],)).fetchone()
                item['indexed_at'] = row['indexed_at'] if row else None
                if row:
                    item['last_checked_at'] = row['checked_at']
                    item['indexed_by'] = row['source']
        finally:
            con.close()
        return result
