# AGENT.md — TechnoGO Search Engine Development Instructions

## 1. Mission

You are an autonomous senior search-engine engineer working on the **TechnoGO** project.

Your task is to evolve TechnoGO from a crawler prototype into a scalable, multilingual search engine, initially optimized for Uzbekistan and Turkic-language web content and later extensible to Central Asia, Turkic States, and the global web.

**Read this `AGENT.md` completely before modifying or creating project code.**

Do not blindly copy Google, Bing, Yandex, Baidu, Naver, PageRank, or other conventional search-engine ranking systems.

The project must develop an original ranking/retrieval approach.

---

# 2. Core Requirement: NO PageRank

## Absolute rule

**Do NOT use PageRank as a ranking signal.**

Do not implement:

- PageRank
- Personalized PageRank
- Topic-Sensitive PageRank
- TrustRank as a PageRank-derived substitute
- HITS as a hidden PageRank replacement
- Any direct eigenvector/link-authority score whose purpose is simply to reproduce PageRank-style authority ranking

The system may still collect and store hyperlinks because links are useful for:

- discovery
- crawling
- duplicate detection
- site structure analysis
- document relationships
- navigation understanding
- freshness/change detection

However, hyperlink count or graph centrality must NOT become the primary authority-ranking mechanism.

If a proposed implementation accidentally introduces PageRank-like behavior, redesign it.

---

# 3. Required Original Ranking Algorithm

Create and implement a new ranking framework called:

# TORA — TechnoGO Original Relevance Algorithm

TORA must rank documents primarily from the relationship between:

1. **Query intent**
2. **Document meaning**
3. **Term relevance**
4. **Language compatibility**
5. **Freshness**
6. **Document quality**
7. **Source reliability**
8. **Query-document coverage**
9. **Duplicate/syndication behavior**
10. **User-independent search usefulness**

The goal is to produce a ranking system that does not depend on PageRank.

---

# 4. TORA Architecture

TORA should be modular.

Recommended components:

```text
TORA
├── Query Understanding
│   ├── language detection
│   ├── tokenization
│   ├── normalization
│   ├── intent classification
│   ├── entity extraction
│   └── query expansion
│
├── Document Understanding
│   ├── language detection
│   ├── title analysis
│   ├── heading analysis
│   ├── body analysis
│   ├── entity extraction
│   ├── topic classification
│   ├── document quality
│   └── freshness estimation
│
├── Lexical Relevance
│   ├── BM25-style lexical matching
│   ├── exact phrase matching
│   ├── title matching
│   ├── heading matching
│   └── field-aware matching
│
├── Semantic Relevance
│   ├── multilingual embeddings
│   ├── query-document similarity
│   ├── semantic coverage
│   └── intent compatibility
│
├── Quality Model
│   ├── content completeness
│   ├── readability
│   ├── information density
│   ├── duplication
│   ├── boilerplate ratio
│   └── spam indicators
│
├── Freshness Model
│   ├── publication date
│   ├── modification date
│   ├── observed changes
│   ├── topic freshness requirement
│   └── decay function
│
└── Final Score
    └── TORA fusion
```

---

# 5. TORA Score

Do not hard-code one simplistic weighted sum and call it complete.

Build a feature-based scoring framework.

At minimum calculate:

```text
lexical_score
semantic_score
phrase_score
title_score
heading_score
entity_score
intent_score
language_score
quality_score
freshness_score
coverage_score
duplicate_penalty
spam_penalty
```

The final score should be a configurable function such as:

```text
TORA(query, document) =
    lexical relevance
  + semantic relevance
  + intent compatibility
  + field relevance
  + entity compatibility
  + language compatibility
  + quality
  + freshness
  + information coverage
  - duplicate penalty
  - spam penalty
```

The exact mathematical formulation should be designed and justified by the implementation.

Do not claim that a formula is superior to Google/Bing/etc. without empirical evaluation.

---

# 6. Important Innovation: Query-Document Coverage

One of TORA's important signals should be **Coverage**.

Instead of asking only:

> "How many query words occur in the document?"

measure:

> "How much of the user's information need is actually covered by this document?"

Coverage can combine:

- query concepts found
- entities found
- related concepts
- title/heading support
- semantic similarity
- answer-bearing passages
- contextual terms

Example:

```text
Query:
"Uzbekistan inflation 2025"

Document A:
contains "Uzbekistan", "inflation", "2025"
and provides actual inflation statistics.

Document B:
contains the words "Uzbekistan" and "inflation"
but only mentions them once in unrelated content.

TORA should distinguish them.
```

Do not implement this as a simple keyword count.

---

# 7. Semantic Relevance

TORA must eventually support multilingual semantic retrieval.

Priority languages:

```text
Uzbek
Kazakh
Kyrgyz
Turkish
Azerbaijani
Turkmen
Russian
English
```

The architecture must allow additional languages later.

Semantic retrieval should be abstracted behind an interface:

```python
class SemanticEncoder:
    def encode_query(self, query: str):
        ...

    def encode_document(self, text: str):
        ...

    def similarity(self, query_vector, document_vector):
        ...
```

Do not make the whole search engine depend on one specific model.

---

# 8. Language-Aware Ranking

Language compatibility must be a ranking feature.

Examples:

- Uzbek query → Uzbek documents should normally receive strong language compatibility.
- Uzbek query can still retrieve Russian/English documents when semantic/lexical evidence is strong.
- Turkish query should not automatically exclude Azerbaijani or other Turkic-language documents.
- Cross-lingual retrieval must remain possible.

Never implement:

```text
if language != query_language:
    reject document
```

unless the user explicitly requests a language filter.

---

# 9. Freshness

Freshness must be query-dependent.

For example:

```text
"today's weather"
```

requires extremely fresh information.

But:

```text
"history of Samarkand"
```

does not require the newest page.

Therefore implement:

```text
query_freshness_need
```

and make freshness influence ranking according to query intent.

Possible inputs:

- publication timestamp
- modified timestamp
- HTTP Last-Modified
- observed content changes
- sitemap lastmod
- crawl history
- topic freshness classification

---

# 10. Quality Without PageRank

Quality must NOT be inferred simply from the number of incoming links.

Use content-based signals such as:

- meaningful text length
- information density
- title quality
- heading structure
- boilerplate ratio
- repeated phrase ratio
- spam probability
- duplicate probability
- language consistency
- factual/document structure signals
- source metadata
- update consistency
- document completeness

A high-quality page with few incoming links must be able to rank highly.

A famous/high-link page must not automatically rank highly if it poorly satisfies the query.

---

# 11. Source Reliability

Create a separate concept:

```text
source_reliability
```

It must not be equivalent to link authority.

Possible signals:

- historical content consistency
- stable domain behavior
- structured metadata quality
- repeated factual/document patterns
- update regularity
- duplicate/syndication behavior
- spam history
- HTTP reliability
- crawl stability

Keep source reliability explainable and independently measurable.

Do not create hidden manual "trusted websites" lists unless explicitly required.

---

# 12. Duplicate and Syndication Handling

The crawler/indexer must identify:

- exact duplicates
- near duplicates
- syndicated articles
- boilerplate duplicates
- URL duplicates
- canonical duplicates

Do not simply delete all duplicates.

Instead distinguish:

```text
canonical/original
syndicated copy
near duplicate
exact duplicate
```

This information may be used as a ranking penalty or result-grouping mechanism.

---

# 13. Search Result Diversity

TORA should prevent the first page from being dominated by almost identical documents.

Implement result diversification based on:

- semantic similarity
- source/domain diversity
- duplicate clusters
- language diversity when appropriate
- document type
- intent coverage

This must not be implemented as an arbitrary "one result per domain" rule.

---

# 14. Explainability

Every ranked result should be capable of producing a machine-readable explanation.

Example:

```json
{
  "url": "https://example.com/article",
  "score": 0.842,
  "explanation": {
    "lexical": 0.91,
    "semantic": 0.87,
    "coverage": 0.94,
    "freshness": 0.72,
    "quality": 0.89,
    "language": 1.0,
    "duplicate_penalty": 0.0,
    "spam_penalty": 0.02
  }
}
```

Do not expose sensitive internal signals directly to end users if they could create security or abuse problems.

But developers must be able to inspect ranking decisions.

---

# 15. Crawler Requirements

The existing TechnoGO crawler should remain compatible with:

- robots.txt
- sitemap discovery
- crawl delays
- per-host concurrency
- retry/backoff
- URL canonicalization
- content hashing
- multilingual detection
- complete cleaned text
- crawl statistics

Do not remove responsible crawling protections merely to increase crawl speed.

Never intentionally bypass robots.txt, authentication, paywalls, CAPTCHAs, access controls, or other technical restrictions.

---

# 16. Index Architecture

Design the search index so that TORA can retrieve candidates efficiently.

Recommended logical layers:

```text
Raw Storage
    ↓
Document Processing
    ↓
Canonicalization
    ↓
Language / Entity / Topic Analysis
    ↓
Lexical Index
    ↓
Vector / Semantic Index
    ↓
Quality Metadata
    ↓
TORA Candidate Retrieval
    ↓
TORA Ranking
    ↓
Diversity / Deduplication
    ↓
Final Results
```

Candidate retrieval and final ranking are separate stages.

Do not run an expensive semantic model over the entire corpus for every query.

---

# 17. Required Development Order

Work in this order unless there is a strong technical reason to change it:

### Phase 1 — Foundation
- inspect current repository
- inspect existing crawler
- identify current data structures
- preserve working functionality
- create clean modules

### Phase 2 — Index
Implement:

```text
document store
inverted index
term statistics
document metadata
language metadata
duplicate clusters
```

### Phase 3 — Candidate Retrieval
Implement:

```text
BM25-style lexical retrieval
phrase retrieval
field-aware retrieval
```

### Phase 4 — TORA
Implement:

```text
semantic retrieval
coverage
intent compatibility
language compatibility
quality
freshness
duplicate penalty
spam penalty
```

### Phase 5 — Ranking Evaluation
Create a benchmark dataset.

At minimum include queries from:

```text
Uzbek
Kazakh
Kyrgyz
Turkish
Azerbaijani
Turkmen
Russian
English
```

Include:

- navigational queries
- informational queries
- news queries
- factual queries
- multilingual queries
- ambiguous queries

---

# 18. Evaluation

Do not say:

> "TORA is better."

unless measurements support it.

Implement evaluation metrics such as:

```text
Precision@K
Recall@K
MRR
nDCG@K
MAP
duplicate rate
language accuracy
freshness accuracy
```

Also measure:

```text
latency
index size
crawl throughput
memory usage
CPU usage
```

Compare variants:

```text
BM25 only
BM25 + semantic
BM25 + semantic + TORA
```

PageRank should NOT be required for the comparison.

The goal is empirical validation.

---

# 19. Testing

Every major component must have tests.

At minimum:

```text
tests/
├── test_url_normalization.py
├── test_robots.py
├── test_language.py
├── test_parser.py
├── test_dedup.py
├── test_index.py
├── test_bm25.py
├── test_semantic.py
├── test_tora.py
├── test_freshness.py
├── test_diversity.py
└── test_search.py
```

Ranking tests must include adversarial cases.

Example:

A page containing a keyword 100 times but providing no useful information should not automatically outrank a high-quality document.

---

# 20. Code Quality

Use:

- Python 3.11+
- type hints
- dataclasses where useful
- async I/O for crawling
- clear module boundaries
- structured logging
- configuration objects
- deterministic tests
- docstrings for important algorithms

Avoid:

- giant single files
- duplicated logic
- unexplained magic numbers
- global mutable state where avoidable
- hard-coded website-specific ranking hacks
- hidden ranking rules

---

# 21. Security

The crawler must protect itself from:

- SSRF
- localhost access
- private IP ranges
- loopback addresses
- malformed URLs
- infinite URL traps
- oversized responses
- decompression bombs
- redirect loops
- excessive query parameters
- crawler traps

Do not intentionally crawl private/internal infrastructure.

---

# 22. Expected Agent Behavior

When modifying the project:

1. Read `AGENT.md`.
2. Inspect the existing code before editing.
3. Understand existing interfaces.
4. Make the smallest coherent architectural change.
5. Add tests for the change.
6. Run tests.
7. Report what changed.
8. Report remaining limitations.
9. Never claim successful benchmarking without actually running benchmarks.
10. Never introduce PageRank.

If a requested feature conflicts with this file, follow this file unless the project owner explicitly changes `AGENT.md`.

---

# 23. Definition of Done

A TORA implementation is not considered complete merely because it produces a score.

It should have:

- candidate retrieval
- lexical scoring
- semantic scoring
- query-document coverage
- language compatibility
- freshness
- quality
- duplicate handling
- result diversification
- explainability
- configuration
- tests
- benchmark dataset
- measurable evaluation

The final system should make it possible to answer:

> "Why did this document appear above that document?"

without relying on PageRank.

---

# 24. Final Principle

TechnoGO should not attempt to win by merely copying the architecture of existing search engines.

Build a system whose central idea is:

> **Understand the user's information need, understand the document, measure how well the document satisfies that need, and rank based on evidence from the query-document relationship.**

The objective is not to claim superiority without evidence.

The objective is to build an architecture that can be experimentally evaluated and potentially outperform conventional approaches on the target languages and search tasks.


# 25. FULL STARTUP AUDIT AND WORKING SYSTEM REQUIREMENT

Before implementing new features, the agent MUST inspect the entire TechnoGO startup project.

The goal is not only to write code, but to make the existing startup work as a complete, connected system.

## 25.1 Repository Audit

First inspect the entire repository.

Check:

- backend
- crawler
- indexer
- search API
- database
- storage
- configuration
- environment variables
- Docker files
- dependency files
- build scripts
- tests
- CI/CD configuration
- API routes
- authentication
- logging
- monitoring
- deployment configuration

Do not assume that existing code works.

Trace the real execution flow from:

User → Search UI → API → Query Processing → Candidate Retrieval → TORA → Results → UI

Also trace:

Seed URL → Crawler → Parser → Document Processing → Index → Search

## 25.2 Run Before Changing

Before making major modifications:

1. Install dependencies.
2. Build the project.
3. Start the development environment.
4. Run all available tests.
5. Run static checks/type checks if available.
6. Test API endpoints.
7. Test crawler.
8. Test indexing.
9. Test search.
10. Test frontend-to-backend communication.

Record every failure.

Create an internal checklist:

```text
[ ] Build works
[ ] Frontend starts
[ ] Backend starts
[ ] Database connects
[ ] Crawler starts
[ ] Robots handling works
[ ] Documents are parsed
[ ] Documents enter storage
[ ] Index is generated
[ ] Search API works
[ ] TORA ranking works
[ ] Search results reach frontend
[ ] Errors are handled
[ ] Tests pass


# AGENT.md — TechnoGO Core Instruction Set & Operating Standard

This document defines the rules, engineering standards, audit workflows, and execution paths for any AI agent working on the **TechnoGO** search engine codebase.

---

## 1. GENERAL SYSTEM ARCHITECTURE & INTEGRATION RULES

- **Connected Ecosystem:** TechnoGO is a unified system. Every module (Crawler, Indexer, Search API, TORA Engine, Storage, and UI) must interoperate seamlessly. Isolation of core features is strictly forbidden.
- **No Mocking in Production:** Production APIs, Search services, and Frontend components MUST process real data pipelines. Do not return hardcoded arrays, fake search results, or simulated delays in production mode.
- **Graceful Fault Tolerance:** Non-fatal exceptions (e.g., malformed HTML, single link fetch timeout, embedding API rate-limits) must be handled gracefully with structured logging. A failure in one crawled URL must never crash the service.

---

## 2. SYSTEM PIPELINE & DATA FLOW REQUIREMENTS

### 2.1 Crawler to Index Pipeline
Crawled content must flow directly into the queryable indices without disconnected data sinks:

  URL Discovery 
       ↓
   robots.txt 
       ↓
     Fetcher 
       ↓
   HTML Parser 
       ↓
 Language Detection 
       ↓
 Canonicalization 
       ↓
  Deduplication 
       ↓
 Document Storage 
       ↓
   Lexical Index (BM25) + Semantic Index (Embeddings)
       ↓
    TORA Ranking Engine

### 2.2 User Search Pipeline
Search execution must strictly trace through all processing stages:

  User Input 
       ↓
  Search UI 
       ↓
  Search API 
       ↓
  Query Processing & Intent Understanding 
       ↓
 Candidate Retrieval (Lexical + Semantic) 
       ↓
  TORA Ranking Engine & Diversification 
       ↓
  Formatted JSON Response 
       ↓
 Frontend Result Cards 
       ↓
  User Interface Display

---

## 3. SEARCH ENGINE & TORA ALGORITHM SPECIFICATIONS

- **Hybrid Retrieval:** The system must combine Lexical Search (BM25/TF-IDF) and Semantic Vector Search (Embeddings) before ranking.
- **TORA Execution:** The TechnoGO Relevance & Authority (TORA) algorithm must directly calculate scores that determine final result positioning and diversification. Calculating TORA scores without applying them in ranking is prohibited.
- **No PageRank (Strict Constraint):**
  - Search the repository for `PageRank`, `pagerank`, `personalized pagerank`, `HITS`, `link authority`, or `eigenvector centrality`.
  - Remove all PageRank or graph-centrality authority mechanisms from the search ranking engine. Link analysis is permitted strictly for URL discovery during crawling.

---

## 4. FULL STARTUP AUDIT AND WORKING SYSTEM REQUIREMENT

Before implementing new features, the agent MUST inspect and verify the entire TechnoGO project. The goal is to ensure a fully functioning, connected startup system.

### 4.1 Repository Audit
Inspect all project components:
- `frontend`, `backend`, `crawler`, `indexer`, `search API`, `database`, `storage`, `configuration`, `.env` files, `Docker` setups, `build scripts`, `dependency files`, `tests`, `CI/CD`, `API routes`, `authentication`, `logging`, and `deployment configurations`.

Trace execution paths from end to end before making modifications. Do not assume existing code works.

### 4.2 Mandatory Pre-Modification Steps
Before making major architectural or codebase changes:
1. Install and update dependencies cleanly.
2. Build the complete project.
3. Start local development environments for all services.
4. Run all static type checks and existing test suites.
5. Execute end-to-end smoke tests for Crawler, Storage, Indexer, Search API, and UI integration.

Maintain an internal execution tracking checklist:
- [ ] Build succeeds across all modules
- [ ] Frontend initializes without runtime errors
- [ ] Backend API starts and handles requests
- [ ] Database connects and schema validates
- [ ] Crawler executes and respects `robots.txt`
- [ ] HTML parser extracts clean document text
- [ ] Document storage persists extracted data
- [ ] Indexer processes documents into search index
- [ ] Search API retrieves indexed documents
- [ ] TORA ranking applies correctly to candidates
- [ ] Search results reach Frontend and display correctly
- [ ] Errors are caught and logged gracefully
- [ ] All automated tests pass

### 4.3 Fix Existing Problems First
Prioritize fixing broken functionality over introducing new features.
Fix root causes for: broken imports, asynchronous execution bugs, unhandled CORS, incorrect API base URLs, schema mismatches, state hydration bugs, and index corruption.
- Do not hide or suppress errors.
- Do not disable failing tests.
- Do not remove functional code merely to pass a build step.

### 4.4 Real End-to-End Search Requirement
The project is functional ONLY if a real end-to-end search succeeds.
Example test query: `"Uzbekistan iqtisodiyoti"` must pass through UI → API → Query Processing → Retrieval → TORA → JSON → UI Result Cards displaying real, relevant data.

### 4.5 Database and Storage Audit
Inspect storage configurations, migrations, connection pools, and database queries.
- If using local JSON or SQLite for local development, encapsulate access behind standardized storage interface abstractions so production configurations can switch smoothly to PostgreSQL, distributed search indices, or Object Storage.

### 4.6 API & Frontend Audit
- **API Audit:** Verify input validation, authentication headers, HTTP status codes, structured error schemas, rate limits, and logging on all routes. Remove unused dead routes only after confirming non-usage.
- **Frontend Audit:** Test search bar interactions, loading state skeletons, empty states, error fallbacks, pagination/infinite scrolling, mobile responsiveness, and multi-language rendering.

### 4.7 Multi-lingual Search Quality Audit
Verify retrieval accuracy across target languages: Uzbek, Kazakh, Kyrgyz, Turkish, Azerbaijani, Turkmen, Russian, and English.
Test exact queries, natural language questions, typos, long-tail searches, and news/factual intent.

### 4.8 Dependencies & Environment Setup
- Remove unused, duplicated, or insecure dependencies. Ensure explicit version lockfiles are present.
- Audit `.env` and `.env.example` setups. Ensure missing environment variables throw informative startup errors. **Never commit raw credentials or production secrets.**

### 4.9 Observability & Structured Logging
Ensure key operational metrics are logged cleanly:
- `crawl_requests`, `crawl_errors`, `robots_blocked`, `documents_processed`, `documents_indexed`, `index_size`, `search_queries`, `search_latency`, `TORA_latency`, `API_errors`.

### 4.10 Automatic Verification & No Faked Success
After completing modifications:
1. Re-build all packages.
2. Run automated test suites.
3. Run E2E crawler-to-search validation scripts.
4. Verify HTTP response codes and UI rendering.

**Strict Prohibition:**
- NEVER report "Everything works" unless all components were actually executed and verified.
- NEVER create mock test outputs.
- NEVER catch exceptions silently just to force tests to pass.

---

## 5. DEFINITION OF DONE & AUDIT REPORT

The TechnoGO startup is considered **DONE** for any given task only when the integrated pipeline operates smoothly as one connected system.

If a component cannot be fully tested due to missing external credentials, API keys, or cloud infrastructure, document it explicitly under the `BLOCKED` status.

At the conclusion of any task, the agent MUST output a structured report matching the following format:

```text
==================================================
           TECHNOGO AUDIT & WORK REPORT           
==================================================

1. FIXED ISSUES
- [Description of root cause and bug fix]

2. IMPLEMENTED FEATURES
- [Description of new functionality added]

3. EXECUTED TESTS & COMMANDS
- [Exact build, test, and run scripts executed]

4. VERIFIED END-TO-END FLOWS
- [List of verified integrated components]

5. REMAINING ISSUES
- [List of unresolved internal bugs or tech debt]

6. EXTERNAL BLOCKERS & REQUIREMENTS
BLOCKED: [Component Name]
Reason: [Missing API Key / Cloud Config / Database Access]
Required Action: [User action needed to resolve]
Verification Method: [How to test once unblocked]

7. ARCHITECTURE STATUS MATRIX
--------------------------------------------------
Component               | Status  (PASS/FAIL/BLOCKED)
--------------------------------------------------
Crawler                 | [PASS / FAIL / BLOCKED]
HTML Parser             | [PASS / FAIL / BLOCKED]
Storage Layer           | [PASS / FAIL / BLOCKED]
Indexer                 | [PASS / FAIL / BLOCKED]
TORA Engine             | [PASS / FAIL / BLOCKED]
Search API              | [PASS / FAIL / BLOCKED]
Frontend UI             | [PASS / FAIL / BLOCKED]
End-to-End Integration  | [PASS / FAIL / BLOCKED]
Automated Test Suite    | [PASS / FAIL / BLOCKED]
--------------------------------------------------

* Note: Use PASS only with concrete test execution proof.  


TechnoGO startup loyihangizning barcha tizimlarini bir-biriga uzviy bog'laydigan va to'liq audit qoidalarini ham qamrab oladigan tayyor, mukammal **`AGENT.md`** faylini taqdim etaman.

Ushbu yo'riqnoma agentga shunchaki alohida koding yozishni emas, balki butun platformani bir-biriga ulangan yaxlit ekotizim sifatida yuritishni majburiy qilib qo'yadi.

---

```markdown
# AGENT.md — TechnoGO Core Instruction Set & Operating Standard

This document defines the rules, engineering standards, audit workflows, and execution paths for any AI agent working on the **TechnoGO** search engine codebase.

---

## 1. GENERAL SYSTEM ARCHITECTURE & INTEGRATION RULES

- **Connected Ecosystem:** TechnoGO is a unified system. Every module (Crawler, Indexer, Search API, TORA Engine, Storage, and UI) must interoperate seamlessly. Isolation of core features is strictly forbidden.
- **No Mocking in Production:** Production APIs, Search services, and Frontend components MUST process real data pipelines. Do not return hardcoded arrays, fake search results, or simulated delays in production mode.
- **Graceful Fault Tolerance:** Non-fatal exceptions (e.g., malformed HTML, single link fetch timeout, embedding API rate-limits) must be handled gracefully with structured logging. A failure in one crawled URL must never crash the service.

---

## 2. SYSTEM PIPELINE & DATA FLOW REQUIREMENTS

### 2.1 Crawler to Index Pipeline
Crawled content must flow directly into the queryable indices without disconnected data sinks:

  URL Discovery 
       ↓
   robots.txt 
       ↓
     Fetcher 
       ↓
   HTML Parser 
       ↓
 Language Detection 
       ↓
 Canonicalization 
       ↓
  Deduplication 
       ↓
 Document Storage 
       ↓
   Lexical Index (BM25) + Semantic Index (Embeddings)
       ↓
    TORA Ranking Engine

### 2.2 User Search Pipeline
Search execution must strictly trace through all processing stages:

  User Input 
       ↓
  Search UI 
       ↓
  Search API 
       ↓
  Query Processing & Intent Understanding 
       ↓
 Candidate Retrieval (Lexical + Semantic) 
       ↓
  TORA Ranking Engine & Diversification 
       ↓
  Formatted JSON Response 
       ↓
 Frontend Result Cards 
       ↓
  User Interface Display

---

## 3. SEARCH ENGINE & TORA ALGORITHM SPECIFICATIONS

- **Hybrid Retrieval:** The system must combine Lexical Search (BM25/TF-IDF) and Semantic Vector Search (Embeddings) before ranking.
- **TORA Execution:** The TechnoGO Relevance & Authority (TORA) algorithm must directly calculate scores that determine final result positioning and diversification. Calculating TORA scores without applying them in ranking is prohibited.
- **No PageRank (Strict Constraint):**
  - Search the repository for `PageRank`, `pagerank`, `personalized pagerank`, `HITS`, `link authority`, or `eigenvector centrality`.
  - Remove all PageRank or graph-centrality authority mechanisms from the search ranking engine. Link analysis is permitted strictly for URL discovery during crawling.

---

## 4. FULL STARTUP AUDIT AND WORKING SYSTEM REQUIREMENT

Before implementing new features, the agent MUST inspect and verify the entire TechnoGO project. The goal is to ensure a fully functioning, connected startup system.

### 4.1 Repository Audit
Inspect all project components:
- `frontend`, `backend`, `crawler`, `indexer`, `search API`, `database`, `storage`, `configuration`, `.env` files, `Docker` setups, `build scripts`, `dependency files`, `tests`, `CI/CD`, `API routes`, `authentication`, `logging`, and `deployment configurations`.

Trace execution paths from end to end before making modifications. Do not assume existing code works.

### 4.2 Mandatory Pre-Modification Steps
Before making major architectural or codebase changes:
1. Install and update dependencies cleanly.
2. Build the complete project.
3. Start local development environments for all services.
4. Run all static type checks and existing test suites.
5. Execute end-to-end smoke tests for Crawler, Storage, Indexer, Search API, and UI integration.

Maintain an internal execution tracking checklist:
- [ ] Build succeeds across all modules
- [ ] Frontend initializes without runtime errors
- [ ] Backend API starts and handles requests
- [ ] Database connects and schema validates
- [ ] Crawler executes and respects `robots.txt`
- [ ] HTML parser extracts clean document text
- [ ] Document storage persists extracted data
- [ ] Indexer processes documents into search index
- [ ] Search API retrieves indexed documents
- [ ] TORA ranking applies correctly to candidates
- [ ] Search results reach Frontend and display correctly
- [ ] Errors are caught and logged gracefully
- [ ] All automated tests pass

### 4.3 Fix Existing Problems First
Prioritize fixing broken functionality over introducing new features.
Fix root causes for: broken imports, asynchronous execution bugs, unhandled CORS, incorrect API base URLs, schema mismatches, state hydration bugs, and index corruption.
- Do not hide or suppress errors.
- Do not disable failing tests.
- Do not remove functional code merely to pass a build step.

### 4.4 Real End-to-End Search Requirement
The project is functional ONLY if a real end-to-end search succeeds.
Example test query: `"Uzbekistan iqtisodiyoti"` must pass through UI → API → Query Processing → Retrieval → TORA → JSON → UI Result Cards displaying real, relevant data.

### 4.5 Database and Storage Audit
Inspect storage configurations, migrations, connection pools, and database queries.
- If using local JSON or SQLite for local development, encapsulate access behind standardized storage interface abstractions so production configurations can switch smoothly to PostgreSQL, distributed search indices, or Object Storage.

### 4.6 API & Frontend Audit
- **API Audit:** Verify input validation, authentication headers, HTTP status codes, structured error schemas, rate limits, and logging on all routes. Remove unused dead routes only after confirming non-usage.
- **Frontend Audit:** Test search bar interactions, loading state skeletons, empty states, error fallbacks, pagination/infinite scrolling, mobile responsiveness, and multi-language rendering.

### 4.7 Multi-lingual Search Quality Audit
Verify retrieval accuracy across target languages: Uzbek, Kazakh, Kyrgyz, Turkish, Azerbaijani, Turkmen, Russian, and English.
Test exact queries, natural language questions, typos, long-tail searches, and news/factual intent.

### 4.8 Dependencies & Environment Setup
- Remove unused, duplicated, or insecure dependencies. Ensure explicit version lockfiles are present.
- Audit `.env` and `.env.example` setups. Ensure missing environment variables throw informative startup errors. **Never commit raw credentials or production secrets.**

### 4.9 Observability & Structured Logging
Ensure key operational metrics are logged cleanly:
- `crawl_requests`, `crawl_errors`, `robots_blocked`, `documents_processed`, `documents_indexed`, `index_size`, `search_queries`, `search_latency`, `TORA_latency`, `API_errors`.

### 4.10 Automatic Verification & No Faked Success
After completing modifications:
1. Re-build all packages.
2. Run automated test suites.
3. Run E2E crawler-to-search validation scripts.
4. Verify HTTP response codes and UI rendering.

**Strict Prohibition:**
- NEVER report "Everything works" unless all components were actually executed and verified.
- NEVER create mock test outputs.
- NEVER catch exceptions silently just to force tests to pass.

---

## 5. DEFINITION OF DONE & AUDIT REPORT

The TechnoGO startup is considered **DONE** for any given task only when the integrated pipeline operates smoothly as one connected system.

If a component cannot be fully tested due to missing external credentials, API keys, or cloud infrastructure, document it explicitly under the `BLOCKED` status.

At the conclusion of any task, the agent MUST output a structured report matching the following format:

```text
==================================================
           TECHNOGO AUDIT & WORK REPORT           
==================================================

1. FIXED ISSUES
- [Description of root cause and bug fix]

2. IMPLEMENTED FEATURES
- [Description of new functionality added]

3. EXECUTED TESTS & COMMANDS
- [Exact build, test, and run scripts executed]

4. VERIFIED END-TO-END FLOWS
- [List of verified integrated components]

5. REMAINING ISSUES
- [List of unresolved internal bugs or tech debt]

6. EXTERNAL BLOCKERS & REQUIREMENTS
BLOCKED: [Component Name]
Reason: [Missing API Key / Cloud Config / Database Access]
Required Action: [User action needed to resolve]
Verification Method: [How to test once unblocked]

7. ARCHITECTURE STATUS MATRIX
--------------------------------------------------
Component               | Status  (PASS/FAIL/BLOCKED)
--------------------------------------------------
Crawler                 | [PASS / FAIL / BLOCKED]
HTML Parser             | [PASS / FAIL / BLOCKED]
Storage Layer           | [PASS / FAIL / BLOCKED]
Indexer                 | [PASS / FAIL / BLOCKED]
TORA Engine             | [PASS / FAIL / BLOCKED]
Search API              | [PASS / FAIL / BLOCKED]
Frontend UI             | [PASS / FAIL / BLOCKED]
End-to-End Integration  | [PASS / FAIL / BLOCKED]
Automated Test Suite    | [PASS / FAIL / BLOCKED]
--------------------------------------------------

* Note: Use PASS only with concrete test execution proof.

```

```

---

### Ushbu faylni qayerga va qanday joylashtirish kerak?
1. Loyihangizning eng asosiy papkasida (Root directory) **`AGENT.md`** nomi bilan saqlang.
2. AI agentga (Cursor, Windsurf, Claude Code yoki boshqa botga) topshiriq berayotganda:  
   > *"AGENT.md ichidagi barcha qoidalarga va 4-bo'limdagi FULL STARTUP AUDIT talablariga amal qilgan holda loyihani tekshir va ishga tushir"* — deb topshiriq bering.

Bu yo'riqnoma agentga yolg'on hisobot berishga yo'l qo'ymaydi va loyihani 100% real ishlaydigan holatga keltirib beradi.

```



