"""
----------------------------------------------------------------
|            RULE IMPROVEMENT TOOLKIT                          |
|                                                              |
|  This file provides SQL queries and Python tools to          |
|  continuously improve your categorization accuracy.          |
----------------------------------------------------------------

Run:    
    python improve.py --step 1
    python improve.py --step 2
    ...
    python improve.py --all
"""

import argparse
import psycopg2
from psycopg2.extras import RealDictCursor
from config import DB_CONFIG


def get_conn():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)


# -----------------------------------------------------------
#  STEP 1: Find Low Confidence Categorizations
#  These are URLs the system is UNSURE about.
#  Review them manually and add corrections.
# -----------------------------------------------------------

def step1_low_confidence():
    """Find URLs categorized with low confidence."""
    print("\n" + "="*65)
    print("  STEP 1: LOW CONFIDENCE CATEGORIZATIONS (needs review)")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT url, sld, category_name, confidence, method,
        matched_tokens, created_at
        FROM categorization_log
        WHERE confidence < 0.5
        AND category_name != 'uncategorized'
        ORDER BY created_at DESC
        LIMIT 50
    """)

    rows = cur.fetchall()
    if not rows:
        print("  No low-confidence results found.")
    else:
        print(f"  Found {len(rows)} low-confidence categorizations:\n")
        for r in rows:
            print(f"  URL:      {r['url'][:60]}")
            print(f"  Got:      {r['category_name']} ({r['confidence']:.2f})")
            print(f"  Tokens:   {r['matched_tokens']}")
            print(f"  FIX:      Review and run:")
            print(f"    curl -X POST localhost:5000/feedback \\")
            print(f"      -H 'Content-Type: application/json' \\")
            print(f"      -d '{{\"url\":\"{r['url']}\",\"correct\":\"CORRECT_CATEGORY\"}}'")
            print()

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 2: Find Uncategorized URLs
#  These matched NOTHING — need new rules.
# -----------------------------------------------------------

def step2_uncategorized():
    """Find URLs that got 'uncategorized'."""
    print("\n" + "="*65)
    print("  STEP 2: UNCATEGORIZED URLs (need new rules)")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT sld, COUNT(*) as cnt,
        ARRAY_AGG(DISTINCT url ORDER BY url) as sample_urls
        FROM categorization_log
        WHERE category_name = 'uncategorized'
        GROUP BY sld
        ORDER BY cnt DESC
        LIMIT 30
    """)

    rows = cur.fetchall()
    if not rows:
        print("  No uncategorized URLs found!")
    else:
        print(f"  {len(rows)} domains are consistently uncategorized:\n")
        for r in rows:
            urls = r['sample_urls'][:3]
            print(f"  Domain:  {r['sld']} ({r['cnt']} times)")
            for u in urls:
                print(f"    URL:   {u[:70]}")
            print(f"  FIX:     Add domain:")
            print(f"    curl -X POST localhost:5000/add-domain \\")
            print(f"      -H 'Content-Type: application/json' \\")
            print(f"      -d '{{\"domain\":\"{r['sld']}\",\"category\":\"CHOOSE_CATEGORY\"}}'")
            print()

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 3: Find Missing Keywords
#  Analyze uncategorized URLs to discover new keywords.
# -----------------------------------------------------------

def step3_missing_keywords():
    """Find common tokens in uncategorized URLs that could be keywords."""
    print("\n" + "="*65)
    print("  STEP 3: POTENTIAL NEW KEYWORDS")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT unnest(matched_tokens) as token, COUNT(*) as cnt
        FROM categorization_log
        WHERE category_name = 'uncategorized'
        AND matched_tokens IS NOT NULL
        GROUP BY token
        HAVING COUNT(*) >= 3
        ORDER BY cnt DESC
        LIMIT 30
    """)

    rows = cur.fetchall()
    if not rows:
        print("  No repeated tokens found in uncategorized URLs.")
    else:
        # Check which tokens are NOT already keywords
        existing = set()
        cur.execute("SELECT keyword FROM keyword_rules")
        for r in cur.fetchall():
            existing.add(r['keyword'])

        print(f"  Tokens appearing in uncategorized URLs (not yet keywords):\n")
        for r in rows:
            token = r['token']
            if token not in existing and len(token) > 2:
                print(f"    '{token}' — appeared {r['cnt']} times")
                print(f"    FIX: curl -X POST localhost:5000/add-keyword \\")
                print(f"      -d '{{\"keyword\":\"{token}\",\"category\":\"CHOOSE\",\"weight\":3}}'")
                print()

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 4: Find Conflicting Rules
#  Keywords that appear in multiple categories.
# -----------------------------------------------------------

def step4_conflicts():
    """Find keywords that match multiple categories."""
    print("\n" + "="*65)
    print("  STEP 4: CONFLICTING KEYWORDS")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT kr.keyword, 
        ARRAY_AGG(c.name || '(' || kr.weight || ')') as categories,
        COUNT(DISTINCT c.name) as num_cats
        FROM keyword_rules kr
        JOIN categories c ON c.id = kr.category_id
        WHERE kr.is_negative = FALSE AND kr.is_active = TRUE
        GROUP BY kr.keyword
        HAVING COUNT(DISTINCT c.name) > 1
        ORDER BY COUNT(DISTINCT c.name) DESC, kr.keyword
    """)

    rows = cur.fetchall()
    if not rows:
        print("  No conflicting keywords found!")
    else:
        print(f"  {len(rows)} keywords match multiple categories:\n")
        for r in rows:
            print(f"    '{r['keyword']}' → {r['categories']}")
        print(f"\n  FIX: Increase weight for the CORRECT category,")
        print(f"       decrease weight for the WRONG category,")
        print(f"       or add as negative keyword.")

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 5: Accuracy Report
#  Compare predictions vs feedback corrections.
# -----------------------------------------------------------

def step5_accuracy():
    """Generate accuracy report from feedback data."""
    print("\n" + "="*65)
    print("  STEP 5: ACCURACY REPORT")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT 
            COUNT(*) as total_feedback,
            COUNT(*) FILTER (WHERE predicted_category = correct_category) as correct,
            COUNT(*) FILTER (WHERE predicted_category != correct_category) as incorrect
        FROM feedback
        WHERE predicted_category IS NOT NULL
    """)
    r = cur.fetchone()
    if r['total_feedback'] == 0:
        print("  No feedback data yet. Submit feedback to track accuracy.")
    else:
        total = r['total_feedback']
        correct = r['correct']
        incorrect = r['incorrect']
        acc = correct / total * 100
        print(f"\n  Total feedback:  {total}")
        print(f"  Correct:         {correct} ({acc:.1f}%)")
        print(f"  Incorrect:       {incorrect} ({100-acc:.1f}%)")

    # Most common mistakes
    cur.execute("""
        SELECT predicted_category, correct_category, COUNT(*) as cnt
        FROM feedback
        WHERE predicted_category IS NOT NULL
        AND predicted_category != correct_category
        GROUP BY predicted_category, correct_category
        ORDER BY cnt DESC
        LIMIT 10
    """)
    mistakes = cur.fetchall()
    if mistakes:
        print(f"\n  Most common mistakes:")
        for m in mistakes:
            print(f"    {m['predicted_category']:20s} → should be → {m['correct_category']:20s} ({m['cnt']}x)")

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 6: Category Coverage Analysis
#  Which categories have too few domains/keywords?
# -----------------------------------------------------------

def step6_coverage():
    """Analyze which categories need more rules."""
    print("\n" + "="*65)
    print("  STEP 6: CATEGORY COVERAGE ANALYSIS")
    print("="*65)

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT 
            c.name,
            COUNT(DISTINCT kd.id) as domains,
            COUNT(DISTINCT kr.id) FILTER (WHERE kr.is_negative = FALSE) as pos_keywords,
            COUNT(DISTINCT kr.id) FILTER (WHERE kr.is_negative = TRUE) as neg_keywords
        FROM categories c
        LEFT JOIN known_domains kd ON kd.category_id = c.id AND kd.is_active = TRUE
        LEFT JOIN keyword_rules kr ON kr.category_id = c.id AND kr.is_active = TRUE
        WHERE c.is_active = TRUE AND c.name != 'uncategorized'
        GROUP BY c.name
        ORDER BY domains + pos_keywords ASC
    """)

    rows = cur.fetchall()
    print(f"\n  {'Category':<20s} {'Domains':>8s} {'Keywords':>9s} {'Negatives':>10s} {'Status'}")
    print(f"  {'─'*20} {'─'*8} {'─'*9} {'─'*10} {'─'*15}")
    for r in rows:
        d, k, n = r['domains'], r['pos_keywords'], r['neg_keywords']
        if d < 5 and k < 5:
            status = "VERY WEAK"
        elif d < 20 or k < 10:
            status = "⚡ NEEDS MORE"
        else:
            status = "OK"
        print(f"  {r['name']:<20s} {d:>8,} {k:>9} {n:>10} {status}")

    cur.close()
    conn.close()


# -----------------------------------------------------------
#  STEP 7: Import More Data
# -----------------------------------------------------------

def step7_import_data():
    """Show how to import more data."""
    print("\n" + "="*65)
    print("  STEP 7: IMPORT MORE DATA")
    print("="*65)
    print("""
    The fastest way to improve accuracy is to add more known domains.
    Run these commands to import public datasets:

    python importer.py --source shalla       # +1.7M domains
    python importer.py --source ut1          # +2M domains
    python importer.py --source stevenblack  # +80K ad domains
    python importer.py --source all          # All of the above

    After importing:
        python importer.py --stats               # Check database

    For ML training data, download from:
    - Kaggle:  kaggle.com/datasets (search "url classification")
    - Curlie:  curlie.org/docs/en/rdf.html
    """)


# -----------------------------------------------------------
#  STEP 8: SQL Queries for Manual Analysis
# -----------------------------------------------------------

def step8_useful_queries():
    """Print useful SQL queries for manual analysis."""
    print("\n" + "="*65)
    print("  STEP 8: USEFUL SQL QUERIES (run in psql)")
    print("="*65)
    print("""
    -- Top uncategorized domains
    SELECT sld, COUNT(*) FROM categorization_log
    WHERE category_name = 'uncategorized'
    GROUP BY sld ORDER BY COUNT(*) DESC LIMIT 20;

    -- Low confidence by category
    SELECT category_name, COUNT(*),
            ROUND(AVG(confidence)::numeric, 3) as avg_conf
    FROM categorization_log
    GROUP BY category_name ORDER BY avg_conf ASC;

    -- Recent feedback pending review
    SELECT * FROM v_feedback_pending;

    -- Weekly accuracy trend
    SELECT DATE_TRUNC('week', created_at) as week,
            COUNT(*) as total,
            ROUND(AVG(confidence)::numeric, 3) as avg_conf,
            COUNT(*) FILTER (WHERE confidence >= 0.8) as high_conf
    FROM categorization_log
    GROUP BY week ORDER BY week DESC LIMIT 10;

    -- Find domains matching a keyword but wrong category
    SELECT cl.url, cl.category_name, cl.confidence
    FROM categorization_log cl
    WHERE cl.sld LIKE '%news%'
        AND cl.category_name != 'news'
    ORDER BY cl.created_at DESC LIMIT 20;

    -- Categories with no negative keywords (add some!)
    SELECT c.name FROM categories c
    WHERE c.id NOT IN (
        SELECT DISTINCT category_id FROM keyword_rules WHERE is_negative = TRUE
    ) AND c.name != 'uncategorized';

    -- Duplicate domains in different categories
    SELECT sld, ARRAY_AGG(DISTINCT c.name) as categories
    FROM known_domains kd
    JOIN categories c ON c.id = kd.category_id
    GROUP BY sld HAVING COUNT(DISTINCT c.name) > 1
    LIMIT 20;
    """)


def run_all():
    step1_low_confidence()
    step2_uncategorized()
    step3_missing_keywords()
    step4_conflicts()
    step5_accuracy()
    step6_coverage()
    step7_import_data()
    step8_useful_queries()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Rule Improvement Toolkit")
    p.add_argument('--step', '-s', type=int, choices=range(1, 9))
    p.add_argument('--all', '-a', action='store_true')
    args = p.parse_args()

    steps = {
        1: step1_low_confidence,
        2: step2_uncategorized,
        3: step3_missing_keywords,
        4: step4_conflicts,
        5: step5_accuracy,
        6: step6_coverage,
        7: step7_import_data,
        8: step8_useful_queries,
    }

    if args.all:
        run_all()
    elif args.step:
        steps[args.step]()
    else:
        print("Rule Improvement Steps:")
        print("  1. Low confidence categorizations (needs review)")
        print("  2. Uncategorized URLs (need new rules)")
        print("  3. Potential new keywords (from uncategorized tokens)")
        print("  4. Conflicting keywords (appear in multiple categories)")
        print("  5. Accuracy report (from feedback)")
        print("  6. Category coverage analysis (weak categories)")
        print("  7. Import more data (external datasets)")
        print("  8. Useful SQL queries (manual analysis)")
        print("\nRun: python improve.py --step 1")
        print("     python improve.py --all")