"""
SQLite-backed search index.

Layers (one database file):

    documents      document store + per-document metadata
    docs_fts       inverted index over folded text (FTS5: title, headings,
                   description, content, host)
    docs_vocab     term statistics (document frequencies)
    title_ngrams   trigram index over folded titles (fuzzy retrieval channel)
    sources        per-domain reliability measurements
    host_fetch     per-host crawl outcomes reported by the crawler
    meta           collection statistics
    ratings        user feedback (stored, not used for ranking)

``IndexStore`` is the only module that speaks SQL, so the backend can be
replaced (PostgreSQL, OpenSearch, …) by re-implementing this class.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from tora.document_understanding import DUP_CANONICAL, DUP_EXACT, DUP_NEAR, DUP_SYNDICATED

from searchcore.documents import IndexDocument, sketch_resemblance, sketch_values

SCHEMA_VERSION = 1
NEAR_DUPLICATE_RESEMBLANCE = 0.8
SKETCH_BUCKET_KEYS = 4
RELIABILITY_PRIOR = 0.5
RELIABILITY_PRIOR_DOCS = 10
"""A domain needs about this many documents before its own record outweighs the prior."""

# bm25() column weights for (title, headings, description, content, host).
FTS_WEIGHTS = (6.0, 3.0, 2.5, 1.0, 4.0)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    canonical_url TEXT NOT NULL,
    domain TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    headings TEXT NOT NULL,
    content TEXT NOT NULL,
    language TEXT NOT NULL,
    language_confidence REAL NOT NULL,
    content_hash TEXT NOT NULL,
    sketch BLOB,
    dup_cluster INTEGER,
    dup_role TEXT NOT NULL DEFAULT 'canonical',
    published_at TEXT,
    fetched_at TEXT,
    title_len INTEGER NOT NULL,
    heading_len INTEGER NOT NULL,
    description_len INTEGER NOT NULL,
    body_len INTEGER NOT NULL,
    word_count INTEGER NOT NULL,
    unique_word_count INTEGER NOT NULL,
    boilerplate_ratio REAL NOT NULL,
    top_token_share REAL NOT NULL,
    spam_probability REAL NOT NULL,
    vector BLOB,
    source TEXT NOT NULL,
    indexed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_domain ON documents(domain);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(content_hash);
CREATE INDEX IF NOT EXISTS idx_documents_cluster ON documents(dup_cluster);

CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
    title, headings, description, content, host,
    tokenize = 'unicode61'
);
CREATE VIRTUAL TABLE IF NOT EXISTS docs_vocab USING fts5vocab(docs_fts, 'row');
CREATE VIRTUAL TABLE IF NOT EXISTS title_ngrams USING fts5(text, tokenize = 'trigram');

CREATE TABLE IF NOT EXISTS sources (
    domain TEXT PRIMARY KEY,
    documents INTEGER NOT NULL,
    reliability REAL NOT NULL,
    metadata_completeness REAL NOT NULL,
    content_consistency REAL NOT NULL,
    duplicate_ratio REAL NOT NULL,
    fetch_success REAL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS host_fetch (
    domain TEXT PRIMARY KEY,
    fetched INTEGER NOT NULL,
    errors INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL,
    rating INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""

_DOC_COLUMNS = (
    "url", "canonical_url", "domain", "title", "description", "headings", "content",
    "language", "language_confidence", "content_hash", "sketch", "published_at",
    "fetched_at", "title_len", "heading_len", "description_len", "body_len",
    "word_count", "unique_word_count", "boilerplate_ratio", "top_token_share",
    "spam_probability", "vector", "source", "indexed_at",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _UnionFind:
    def __init__(self) -> None:
        self.parent: Dict[int, int] = {}

    def find(self, x: int) -> int:
        parent = self.parent
        root = x
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


class IndexStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        with self.connection() as con:
            con.executescript(_SCHEMA)
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                        (str(SCHEMA_VERSION),))

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    # ── Writing ───────────────────────────────────────────────────────────────

    def upsert(self, documents: Iterable[IndexDocument]) -> Dict[str, int]:
        """Insert new documents and replace changed ones.  Call ``finalize`` afterwards."""
        counts = {"inserted": 0, "updated": 0, "unchanged": 0}
        now = _now()
        with self._write_lock, self.connection() as con:
            for doc in documents:
                row = con.execute(
                    "SELECT id, content_hash, title, description FROM documents WHERE url = ?",
                    (doc.url,),
                ).fetchone()
                values = self._values(doc, now)
                if row is None:
                    cursor = con.execute(
                        f"INSERT INTO documents ({', '.join(_DOC_COLUMNS)}) "
                        f"VALUES ({', '.join('?' * len(_DOC_COLUMNS))})",
                        values,
                    )
                    doc_id = cursor.lastrowid
                    counts["inserted"] += 1
                elif (row["content_hash"], row["title"], row["description"]) == (
                        doc.content_hash, doc.title, doc.description):
                    con.execute("UPDATE documents SET fetched_at = COALESCE(?, fetched_at) WHERE id = ?",
                                (doc.fetched_at, row["id"]))
                    counts["unchanged"] += 1
                    continue
                else:
                    doc_id = row["id"]
                    con.execute(
                        f"UPDATE documents SET {', '.join(c + ' = ?' for c in _DOC_COLUMNS)} WHERE id = ?",
                        (*values, doc_id),
                    )
                    con.execute("DELETE FROM docs_fts WHERE rowid = ?", (doc_id,))
                    con.execute("DELETE FROM title_ngrams WHERE rowid = ?", (doc_id,))
                    counts["updated"] += 1
                con.execute(
                    "INSERT INTO docs_fts(rowid, title, headings, description, content, host) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (doc_id, doc.folded_title, doc.folded_headings, doc.folded_description,
                     doc.folded_content, doc.folded_host),
                )
                con.execute("INSERT INTO title_ngrams(rowid, text) VALUES (?, ?)",
                            (doc_id, doc.folded_title))
        return counts

    @staticmethod
    def _values(doc: IndexDocument, now: str) -> tuple:
        return (
            doc.url, doc.canonical_url, doc.domain, doc.title, doc.description,
            json.dumps(doc.headings, ensure_ascii=False), doc.content, doc.language,
            doc.language_confidence, doc.content_hash, doc.sketch, doc.published_at,
            doc.fetched_at, doc.title_len, doc.heading_len, doc.description_len, doc.body_len,
            doc.word_count, doc.unique_word_count, doc.boilerplate_ratio, doc.top_token_share,
            doc.spam_probability, doc.vector, doc.source, now,
        )

    def record_host_fetch(self, outcomes: Dict[str, Tuple[int, int]]) -> None:
        """Store per-host (fetched, errors) counts reported by a crawler."""
        with self._write_lock, self.connection() as con:
            con.executemany(
                "INSERT INTO host_fetch(domain, fetched, errors) VALUES (?, ?, ?) "
                "ON CONFLICT(domain) DO UPDATE SET fetched = excluded.fetched, errors = excluded.errors",
                [(domain, fetched, errors) for domain, (fetched, errors) in outcomes.items()],
            )

    def finalize(self) -> Dict[str, int]:
        """Recompute duplicate clusters, source reliability and collection statistics."""
        with self._write_lock, self.connection() as con:
            clusters = self._assign_duplicates(con)
            self._measure_sources(con)
            stats = con.execute(
                "SELECT COUNT(*) AS n, AVG(title_len) AS title, AVG(heading_len) AS heading, "
                "AVG(description_len) AS description, AVG(body_len) AS body FROM documents"
            ).fetchone()
            meta = {
                "n_docs": stats["n"],
                "avg_title_len": stats["title"] or 0.0,
                "avg_heading_len": stats["heading"] or 0.0,
                "avg_description_len": stats["description"] or 0.0,
                "avg_body_len": stats["body"] or 0.0,
                "updated_at": _now(),
            }
            con.executemany(
                "INSERT INTO meta(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(k, str(v)) for k, v in meta.items()],
            )
            con.execute("INSERT INTO docs_fts(docs_fts) VALUES ('optimize')")
        return {"documents": stats["n"], "duplicate_clusters": clusters}

    def _assign_duplicates(self, con: sqlite3.Connection) -> int:
        """
        Group exact duplicates (same content hash), canonical-link duplicates
        and near duplicates (sketch resemblance), then label one member of
        each group canonical and the rest by how they relate to it.
        """
        rows = con.execute(
            "SELECT id, url, canonical_url, domain, content_hash, sketch, published_at, word_count "
            "FROM documents"
        ).fetchall()
        groups = _UnionFind()
        by_hash: Dict[str, int] = {}
        by_url = {row["url"]: row["id"] for row in rows}
        buckets: Dict[int, List[int]] = defaultdict(list)
        sketches: Dict[int, List[int]] = {}
        for row in rows:
            doc_id = row["id"]
            first = by_hash.setdefault(row["content_hash"], doc_id)
            if first != doc_id:
                groups.union(first, doc_id)
            target = by_url.get(row["canonical_url"])
            if target is not None and target != doc_id:
                groups.union(target, doc_id)
            values = sketch_values(row["sketch"])
            if values:
                sketches[doc_id] = values
                for key in values[:SKETCH_BUCKET_KEYS]:
                    buckets[key].append(doc_id)
        for members in buckets.values():
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    if groups.find(a) != groups.find(b) and (
                            sketch_resemblance(sketches[a], sketches[b]) >= NEAR_DUPLICATE_RESEMBLANCE):
                        groups.union(a, b)

        clusters: Dict[int, List[sqlite3.Row]] = defaultdict(list)
        for row in rows:
            clusters[groups.find(row["id"])].append(row)

        canonical_targets = {row["canonical_url"] for row in rows if row["canonical_url"] != row["url"]}
        updates: List[Tuple[Optional[int], str, int]] = []
        cluster_count = 0
        for root, members in clusters.items():
            if len(members) == 1:
                updates.append((None, DUP_CANONICAL, members[0]["id"]))
                continue
            cluster_count += 1
            # Original first: an explicit canonical link target, then the
            # earliest publication, then the fullest text.
            canonical = min(members, key=lambda r: (
                r["url"] not in canonical_targets,
                r["published_at"] or "9999",
                -r["word_count"],
                r["id"],
            ))
            for row in members:
                if row["id"] == canonical["id"]:
                    role = DUP_CANONICAL
                elif row["domain"] != canonical["domain"]:
                    role = DUP_SYNDICATED
                elif row["content_hash"] == canonical["content_hash"]:
                    role = DUP_EXACT
                else:
                    role = DUP_NEAR
                updates.append((root, role, row["id"]))
        con.executemany("UPDATE documents SET dup_cluster = ?, dup_role = ? WHERE id = ?", updates)
        return cluster_count

    def _measure_sources(self, con: sqlite3.Connection) -> None:
        """
        Per-domain reliability from independently measurable behaviour:

        metadata_completeness  share of pages with both a title and a description
        content_consistency    1 - mean spam probability
        duplicate_ratio        share of pages that copy another page
        fetch_success          share of crawl attempts that succeeded (if known)

        The raw mean is shrunk towards a neutral prior for domains with few
        pages.  No link data and no hand-picked site lists are involved.
        """
        fetch = {r["domain"]: (r["fetched"], r["errors"]) for r in con.execute("SELECT * FROM host_fetch")}
        rows = con.execute(
            "SELECT domain, COUNT(*) AS n, "
            "AVG(title != '' AND description != '') AS metadata, "
            "AVG(spam_probability) AS spam, "
            "AVG(dup_role != 'canonical') AS duplicates "
            "FROM documents GROUP BY domain"
        ).fetchall()
        now = _now()
        con.execute("DELETE FROM sources")
        for row in rows:
            parts = [row["metadata"], 1.0 - row["spam"], 1.0 - row["duplicates"]]
            fetch_success = None
            fetched, errors = fetch.get(row["domain"], (0, 0))
            if fetched + errors > 0:
                fetch_success = fetched / (fetched + errors)
                parts.append(fetch_success)
            raw = sum(parts) / len(parts)
            trust = row["n"] / (row["n"] + RELIABILITY_PRIOR_DOCS)
            reliability = RELIABILITY_PRIOR + trust * (raw - RELIABILITY_PRIOR)
            con.execute(
                "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (row["domain"], row["n"], reliability, row["metadata"], 1.0 - row["spam"],
                 row["duplicates"], fetch_success, now),
            )

    def add_rating(self, url: str, rating: int) -> None:
        with self._write_lock, self.connection() as con:
            con.execute("INSERT INTO ratings(url, rating, created_at) VALUES (?, ?, ?)",
                        (url, rating, _now()))

    # ── Reading ───────────────────────────────────────────────────────────────

    def meta(self) -> Dict[str, str]:
        with self.connection() as con:
            return {row["key"]: row["value"] for row in con.execute("SELECT key, value FROM meta")}

    def doc_freq(self, token: str, stem: Optional[str] = None) -> int:
        """Documents containing *token*, or any word starting with *stem* if given."""
        with self.connection() as con:
            if stem is None:
                row = con.execute("SELECT doc FROM docs_vocab WHERE term = ?", (token,)).fetchone()
                return row["doc"] if row else 0
            row = con.execute(
                "SELECT COUNT(*) AS n FROM docs_fts WHERE docs_fts MATCH ?", (f'"{stem}"*',)
            ).fetchone()
            return row["n"]

    def match(self, fts_query: str, limit: int) -> List[Tuple[int, float]]:
        """(document id, bm25 score) for an FTS5 query, best first."""
        weights = ", ".join(str(w) for w in FTS_WEIGHTS)
        with self.connection() as con:
            rows = con.execute(
                f"SELECT rowid, bm25(docs_fts, {weights}) AS score FROM docs_fts "
                "WHERE docs_fts MATCH ? ORDER BY score LIMIT ?",
                (fts_query, limit),
            ).fetchall()
        return [(row["rowid"], -row["score"]) for row in rows]

    def count_matches(self, fts_query: str) -> int:
        with self.connection() as con:
            return con.execute(
                "SELECT COUNT(*) FROM docs_fts WHERE docs_fts MATCH ?", (fts_query,)
            ).fetchone()[0]

    def match_title_ngrams(self, trigram_query: str, limit: int) -> List[int]:
        with self.connection() as con:
            rows = con.execute(
                "SELECT rowid FROM title_ngrams WHERE title_ngrams MATCH ? "
                "ORDER BY bm25(title_ngrams) LIMIT ?",
                (trigram_query, limit),
            ).fetchall()
        return [row["rowid"] for row in rows]

    def fetch(self, ids: Sequence[int]) -> List[Dict[str, Any]]:
        """Full records (display fields, folded fields, metadata) for document ids."""
        if not ids:
            return []
        marks = ", ".join("?" * len(ids))
        with self.connection() as con:
            rows = con.execute(
                "SELECT d.*, f.title AS folded_title, f.headings AS folded_headings, "
                "f.description AS folded_description, f.content AS folded_content, "
                "s.reliability AS source_reliability "
                "FROM documents d JOIN docs_fts f ON f.rowid = d.id "
                "LEFT JOIN sources s ON s.domain = d.domain "
                f"WHERE d.id IN ({marks})",
                list(ids),
            ).fetchall()
        return [dict(row) for row in rows]

    def suggest(self, folded_prefix: str, limit: int) -> List[str]:
        """Titles containing a word that starts with the given folded text."""
        with self.connection() as con:
            rows = con.execute(
                "SELECT d.title FROM docs_fts f JOIN documents d ON d.id = f.rowid "
                "WHERE docs_fts MATCH ? AND d.dup_role = 'canonical' AND d.title != '' "
                "ORDER BY bm25(docs_fts) LIMIT ?",
                (folded_prefix, limit * 3),
            ).fetchall()
        seen, titles = set(), []
        for row in rows:
            key = row["title"].lower()
            if key not in seen:
                seen.add(key)
                titles.append(row["title"])
        return titles[:limit]

    def domain_summary(self, domain: str) -> Optional[Dict[str, Any]]:
        with self.connection() as con:
            row = con.execute("SELECT * FROM sources WHERE domain = ?", (domain,)).fetchone()
        return dict(row) if row else None

    def stats(self) -> Dict[str, Any]:
        with self.connection() as con:
            total = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            domains = con.execute("SELECT COUNT(DISTINCT domain) FROM documents").fetchone()[0]
            languages = {r[0]: r[1] for r in con.execute(
                "SELECT language, COUNT(*) FROM documents GROUP BY language ORDER BY 2 DESC")}
            roles = {r[0]: r[1] for r in con.execute(
                "SELECT dup_role, COUNT(*) FROM documents GROUP BY dup_role")}
            terms = con.execute("SELECT COUNT(*) FROM docs_vocab").fetchone()[0]
        path = Path(self.path)
        return {
            "documents": total,
            "domains": domains,
            "languages": languages,
            "duplicate_roles": roles,
            "terms": terms,
            "index_bytes": path.stat().st_size if path.exists() else 0,
            "index_path": self.path,
        }
