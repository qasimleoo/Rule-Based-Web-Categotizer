"""
Core rule-based categorizer.
Reads ALL rules from PostgreSQL, caches them in memory.
"""

import time
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Dict, List, Optional, Tuple
from url_parser import parse_url, URLFeatures
from config import DB_CONFIG


class RuleEngine:

    def __init__(self, cache_ttl: int = 300):
        """
        Parameters:
            cache_ttl: Seconds to cache rules in memory.
            Default 300 = reload rules every 5 minutes.
        """
        self.cache_ttl = cache_ttl
        self._known_domains: Dict[str, str] = {}
        self._keywords: Dict[str, List[Tuple[str, float]]] = {}
        self._negatives: Dict[str, List[Tuple[str, float]]] = {}
        self._tld_hints: Dict[str, Tuple[str, float]] = {}
        self._last_reload = 0
        self._reload_rules()

    def _get_conn(self):
        return psycopg2.connect(**DB_CONFIG)

    def _reload_rules(self):
        """Load all rules from PostgreSQL into memory."""
        now = time.time()
        if now - self._last_reload < self.cache_ttl:
            return

        conn = self._get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        # Known domains
        cur.execute("SELECT sld, category FROM v_domain_lookup")
        self._known_domains = {}
        for row in cur.fetchall():
            self._known_domains[row['sld']] = row['category']

        # Keywords (positive)
        cur.execute("""
            SELECT keyword, category, weight 
            FROM v_keyword_lookup 
            WHERE is_negative = FALSE
        """)
        self._keywords = {}
        for row in cur.fetchall():
            cat = row['category']
            self._keywords.setdefault(cat, []).append(
                (row['keyword'], row['weight'])
            )

        # Keywords (negative)
        cur.execute("""
            SELECT keyword, category, weight 
            FROM v_keyword_lookup 
            WHERE is_negative = TRUE
        """)
        self._negatives = {}
        for row in cur.fetchall():
            cat = row['category']
            self._negatives.setdefault(cat, []).append(
                (row['keyword'], row['weight'])
            )

        # TLD hints
        cur.execute("SELECT tld, category, weight FROM v_tld_lookup")
        self._tld_hints = {}
        for row in cur.fetchall():
            self._tld_hints[row['tld']] = (row['category'], row['weight'])

        cur.close()
        conn.close()
        self._last_reload = now

    def categorize(self, raw_url: str, log: bool = True) -> Dict:
        """Categorize a URL using all rules from the database."""
        start = time.time()
        self._reload_rules()
        features = parse_url(raw_url)
        scores: Dict[str, float] = {}

        # -- 1. Known domain (+15) --------------------
        known = self._known_domains.get(features.sld)
        if known:
            scores[known] = scores.get(known, 0) + 15.0

        # -- 2. TLD hint ------------------------------
        tld_r = self._tld_hints.get(features.tld)
        if tld_r:
            scores[tld_r[0]] = scores.get(tld_r[0], 0) + tld_r[1]

        # -- 3. Keyword matching ----------------------
        tokens = set(
            t.lower() for t in features.split_tokens + features.all_tokens
        )
        for cat, kw_list in self._keywords.items():
            for kw, weight in kw_list:
                if kw in tokens:
                    scores[cat] = scores.get(cat, 0) + weight

        # -- 4. Negative keywords ---------------------
        for cat, neg_list in self._negatives.items():
            if cat in scores:
                for kw, weight in neg_list:
                    if kw in tokens:
                        scores[cat] = scores.get(cat, 0) - weight

        # -- 5. Subdomain hints -----------------------
        if features.subdomain:
            sub_tokens = set(features.subdomain.lower().split('.'))
            for cat, kw_list in self._keywords.items():
                for kw, weight in kw_list:
                    if kw in sub_tokens:
                        scores[cat] = scores.get(cat, 0) + weight * 0.5

        # -- 6. Cleanup & normalize -------------------
        scores = {k: v for k, v in scores.items() if v > 0}

        if not scores:
            result = {
                "url": raw_url, "category": "uncategorized",
                "confidence": 0.0, "method": "no_match",
                "all_scores": {}, "matched_tokens": features.split_tokens,
            }
        else:
            total = sum(scores.values())
            norm = {k: round(v / total, 4) for k, v in scores.items()}
            best = max(scores, key=scores.get)
            result = {
                "url": raw_url, "category": best,
                "confidence": round(norm[best], 4),
                "method": "known_domain" if known == best else "keyword_match",
                "all_scores": dict(sorted(norm.items(), key=lambda x: -x[1])),
                "matched_tokens": features.split_tokens,
                "sld": features.sld,
            }

        # -- 7. Log to database -----------------------
        latency = (time.time() - start) * 1000
        if log:
            self._log(result, features, scores, latency)

        result['latency_ms'] = round(latency, 2)
        return result

    def _log(self, result, features, raw_scores, latency):
        try:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO categorization_log 
                (url, sld, category_name, confidence, method, matched_tokens, raw_scores, latency_ms)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                result['url'], features.sld,
                result['category'], result['confidence'],
                result['method'],
                features.split_tokens,
                json.dumps(raw_scores),
                latency,
            ))
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            pass  # Don't crash on log failure

    def batch_categorize(self, urls: List[str]) -> List[Dict]:
        return [self.categorize(u) for u in urls]

    def add_domain(self, sld: str, category: str, source: str = "api"):
        """Add a known domain at runtime (persisted to DB)."""
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id FROM categories WHERE name = %s", (category,))
        row = cur.fetchone()
        if not row:
            cur.close()
            conn.close()
            raise ValueError(f"Unknown category: {category}")
        cat_id = row[0]
        cur.execute("""
            INSERT INTO known_domains (sld, category_id, source)
            VALUES (%s, %s, %s)
            ON CONFLICT (sld, category_id) DO UPDATE SET
                source = EXCLUDED.source,
                updated_at = NOW()
        """, (sld.lower(), cat_id, source))
        conn.commit()
        cur.close()
        conn.close()
        # Update cache
        self._known_domains[sld.lower()] = category
        return {"status": "added", "sld": sld, "category": category}

    def add_keyword(self, keyword: str, category: str,
                    weight: float = 3.0, is_negative: bool = False,
                    source: str = "api"):
        """Add a keyword rule at runtime (persisted to DB)."""
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id FROM categories WHERE name = %s", (category,))
        row = cur.fetchone()
        if not row:
            raise ValueError(f"Unknown category: {category}")
        cat_id = row[0]
        cur.execute("""
            INSERT INTO keyword_rules (keyword, category_id, weight, is_negative, source)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (keyword, category_id, is_negative) DO UPDATE SET
                weight = EXCLUDED.weight
        """, (keyword.lower(), cat_id, weight, is_negative, source))
        conn.commit()
        cur.close()
        conn.close()
        # Force cache reload
        self._last_reload = 0
        return {"status": "added", "keyword": keyword, "category": category}

    def submit_feedback(self, url: str, correct_category: str,
                        predicted: str = None, source: str = "user"):
        """Submit a correction."""
        features = parse_url(url)
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO feedback (url, sld, predicted_category, correct_category, source)
            VALUES (%s, %s, %s, %s, %s)
        """, (url, features.sld, predicted, correct_category, source))
        conn.commit()
        cur.close()
        conn.close()

    def apply_feedback(self, min_votes: int = 2) -> int:
        """Apply pending feedback corrections."""
        conn = self._get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT sld, correct_category, COUNT(*) as votes
            FROM feedback
            WHERE applied = FALSE
            GROUP BY sld, correct_category
            HAVING COUNT(*) >= %s
            ORDER BY votes DESC
        """, (min_votes,))
        corrections = cur.fetchall()

        applied = 0
        for row in corrections:
            try:
                self.add_domain(row['sld'], row['correct_category'], source="feedback")
                cur.execute(
                    "UPDATE feedback SET applied = TRUE WHERE sld = %s",
                    (row['sld'],)
                )
                conn.commit()
                applied += 1
            except Exception:
                conn.rollback()

        cur.close()
        conn.close()
        self._last_reload = 0  # Force reload
        return applied

    def debug_url(self, url: str) -> Dict:
        """Show full scoring breakdown."""
        features = parse_url(url)
        tokens = set(
            t.lower() for t in features.split_tokens + features.all_tokens
        )
        debug = {
            "url": url,
            "sld": features.sld,
            "tld": features.tld,
            "subdomain": features.subdomain,
            "path_tokens": features.path_tokens,
            "split_tokens": features.split_tokens,
            "known_domain": self._known_domains.get(features.sld),
            "tld_hint": self._tld_hints.get(features.tld),
            "keyword_matches": {},
            "negative_matches": {},
        }
        for cat, kw_list in self._keywords.items():
            matched = [(kw, w) for kw, w in kw_list if kw in tokens]
            if matched:
                debug["keyword_matches"][cat] = matched
        for cat, neg_list in self._negatives.items():
            matched = [(kw, w) for kw, w in neg_list if kw in tokens]
            if matched:
                debug["negative_matches"][cat] = matched

        debug["result"] = self.categorize(url, log=False)
        return debug

    def stats(self) -> Dict:
        """Get database statistics."""
        conn = self._get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        cur.execute("SELECT COUNT(*) as c FROM known_domains WHERE is_active=TRUE")
        domains = cur.fetchone()['c']

        cur.execute("SELECT COUNT(*) as c FROM keyword_rules WHERE is_active=TRUE")
        keywords = cur.fetchone()['c']

        cur.execute("SELECT COUNT(*) as c FROM tld_hints WHERE is_active=TRUE")
        tlds = cur.fetchone()['c']

        cur.execute("SELECT COUNT(*) as c FROM categorization_log")
        logs = cur.fetchone()['c']

        cur.execute("SELECT COUNT(*) as c FROM feedback WHERE applied=FALSE")
        pending = cur.fetchone()['c']

        cur.execute("""
            SELECT category_name, COUNT(*) as cnt, AVG(confidence) as avg_conf
            FROM categorization_log
            WHERE created_at > NOW() - INTERVAL '24 hours'
            GROUP BY category_name ORDER BY cnt DESC LIMIT 10
        """)
        recent = [dict(r) for r in cur.fetchall()]

        cur.close()
        conn.close()

        return {
            "known_domains": domains,
            "keyword_rules": keywords,
            "tld_hints": tlds,
            "total_logs": logs,
            "pending_feedback": pending,
            "recent_24h": recent,
            "cache_age_seconds": int(time.time() - self._last_reload),
        }