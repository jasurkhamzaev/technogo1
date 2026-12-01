"""Arabic retrieval adapter: keep the original tokenizer and TORA source intact."""
from copy import deepcopy
import re

import technogo_engine
from searchcore.query_cache import RankedQueryCache


class LocalSearch:
    def __init__(self, db, engine):
        self.db, self.engine = db, engine
        self.cache = RankedQueryCache(db.db_path)

    def search(self, query, limit=20, offset=0):
        # Existing languages continue through exactly the existing retrieval/ranking path.
        if not re.search('[\u0600-\u06ff]',query):
            return self.engine.search(query,limit,offset)
        ranked=self.cache.get_or_compute(query,lambda:self._arabic_candidates(query))
        return {**ranked,'results':deepcopy(ranked['results'][offset:offset+limit]),
                'limit':limit,'offset':offset,'has_more':offset+limit<len(ranked['results'])}

    def _arabic_candidates(self, query):
        words=re.findall(r'[^\W_]+',query)[:15]
        match=' OR '.join('"'+word.replace('"','')+'"*' for word in words if len(word)>1)
        if not match or technogo_engine._tora_engine is None:
            return {'status':'success','query':query,'results':[],'total':0,'matched_total':0,'ranked_by':'tora'}
        con=self.db._connect()
        try:
            rows=con.execute('''SELECT d.* FROM documents_fts
                JOIN documents d ON d.id=documents_fts.rowid WHERE documents_fts MATCH ?
                ORDER BY bm25(documents_fts,8.0,3.0,1.0) LIMIT 300''',(match,)).fetchall()
            matched=con.execute('SELECT count(*) FROM documents_fts WHERE documents_fts MATCH ?',(match,)).fetchone()[0]
        finally:
            con.close()
        # Identical ranking implementation and diversification; no provider ranking/boost.
        scored=technogo_engine._tora_engine.rank(query,[dict(row) for row in rows],limit=0,diversify=True)
        results=[]
        for item in scored:
            raw=item.raw
            results.append({'url':item.url,'title':raw.get('title',item.url),
                'description':raw.get('description',''),
                'content_preview':self.engine._make_preview(raw.get('description') or raw.get('content',''),query),
                'domain':raw.get('domain',''),'score':round(item.score,6),
                'is_verified':bool(raw.get('is_verified',False)), 'fetched_at':raw.get('fetched_at',''),
                'tora_explanation':item.explanation})
        return {'status':'success','query':query,'results':results,'total':len(results),'matched_total':matched,'ranked_by':'tora'}

    def close(self):
        self.cache.close()
