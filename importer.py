"""
Import external datasets into PostgreSQL.
Usage:
    python importer.py --source shalla
    python importer.py --source ut1
    python importer.py --source stevenblack
    python importer.py --stats
"""

import os
import argparse
import tarfile
import urllib.request
import psycopg2
from psycopg2.extras import execute_values
from config import DB_CONFIG

DOWNLOAD_DIR = "data/downloads"

SHALLA_MAP = {
    'adv': 'advertising', 'automobile': 'automotive',
    'chat': 'social_media', 'dating': 'social_media',
    'downloads': 'technology', 'education': 'education',
    'finance': 'finance', 'forum': 'social_media',
    'gamble': 'gambling', 'gaming': 'entertainment',
    'government': 'government', 'hacking': 'technology',
    'hobby': 'entertainment', 'hospital': 'health',
    'imagehosting': 'technology', 'isp': 'technology',
    'jobsearch': 'career', 'library': 'education',
    'military': 'government', 'movies': 'entertainment',
    'music': 'entertainment', 'news': 'news',
    'podcasts': 'entertainment', 'politics': 'news',
    'porn': 'adult', 'recreation': 'entertainment',
    'religion': 'religion', 'science': 'education',
    'searchengines': 'search_engine', 'sex': 'adult',
    'shopping': 'shopping', 'socialnet': 'social_media',
    'spyware': 'malware', 'tracker': 'advertising',
    'updatesites': 'technology', 'urlshortener': 'technology',
    'violence': 'adult', 'warez': 'adult',
    'weapons': 'shopping', 'webmail': 'communication',
    'webphone': 'communication', 'webradio': 'entertainment',
    'webtv': 'entertainment',
}

UT1_MAP = {
    'adult': 'adult', 'audio-video': 'entertainment',
    'bank': 'finance', 'blog': 'social_media',
    'chat': 'social_media', 'cooking': 'food',
    'dating': 'social_media', 'download': 'technology',
    'drugs': 'health', 'educational_games': 'education',
    'filehosting': 'technology', 'financial': 'finance',
    'forums': 'social_media', 'gambling': 'gambling',
    'games': 'entertainment', 'hacking': 'technology',
    'jobsearch': 'career', 'malware': 'malware',
    'manga': 'entertainment', 'phishing': 'phishing',
    'press': 'news', 'proxy': 'technology',
    'publicite': 'advertising', 'radio': 'entertainment',
    'redirector': 'technology', 'shopping': 'shopping',
    'shortener': 'technology', 'social_networks': 'social_media',
    'sports': 'sports', 'stalkerware': 'malware',
    'update': 'technology', 'vpn': 'technology',
    'warez': 'adult', 'webmail': 'communication',
}


def download(url, filename):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    path = os.path.join(DOWNLOAD_DIR, filename)
    if os.path.exists(path):
        print(f"  [CACHED] {filename}")
        return path
    print(f"  [DOWNLOADING] {filename}...")
    urllib.request.urlretrieve(url, path)
    return path


def extract_sld(domain):
    domain = domain.lower().strip()
    if domain.startswith('www.'):
        domain = domain[4:]
    parts = domain.split('.')
    return parts[-2] if len(parts) >= 2 else parts[0]


def bulk_insert_domains(entries, source_name):
    """Insert domains into PostgreSQL."""
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    # Get category map
    cur.execute("SELECT id, name FROM categories")
    cat_map = {name: cid for cid, name in cur.fetchall()}

    # Filter to known categories and build values
    values = []
    skipped = 0
    for sld, category in entries:
        cat_id = cat_map.get(category)
        if cat_id and sld and len(sld) > 1:
            values.append((sld, cat_id, source_name))
        else:
            skipped += 1

    if values:
        # Batch insert with conflict handling
        batch_size = 10000
        inserted = 0
        for i in range(0, len(values), batch_size):
            batch = values[i:i + batch_size]
            execute_values(cur, """
                INSERT INTO known_domains (sld, category_id, source)
                VALUES %s
                ON CONFLICT (sld, category_id) DO NOTHING
            """, batch)
            inserted += len(batch)
            if inserted % 50000 == 0:
                print(f"    Progress: {inserted:,}/{len(values):,}")

        conn.commit()

    # Log import
    cur.execute("""
        INSERT INTO import_log (source, domains_added, notes)
        VALUES (%s, %s, %s)
    """, (source_name, len(values), f"Skipped {skipped} unknown categories"))
    conn.commit()

    cur.close()
    conn.close()
    print(f"  ✅ Inserted {len(values):,} domains (skipped {skipped})")


def import_folder_list(base_dir, cat_map, source_prefix):
    """Import from Shalla/UT1 folder structure."""
    total_entries = []
    for cat_dir in sorted(os.listdir(base_dir)):
        domains_file = os.path.join(base_dir, cat_dir, 'domains')
        if not os.path.isfile(domains_file):
            continue
        your_cat = cat_map.get(cat_dir, None)
        if not your_cat:
            continue
        count = 0
        with open(domains_file, errors='ignore') as f:
            for line in f:
                d = line.strip()
                if d and not d.startswith('#'):
                    sld = extract_sld(d)
                    if sld and len(sld) > 1:
                        total_entries.append((sld, your_cat))
                        count += 1
        if count > 0:
            print(f"    {cat_dir:25s} -> {your_cat:18s} ({count:>6,})")

    if total_entries:
        bulk_insert_domains(total_entries, source_prefix)


def import_shalla():
    print("\n-- SHALLA BLACKLIST --")
    path = download(
        "http://www.shallalist.de/Downloads/shallalist.tar.gz",
        "shallalist.tar.gz"
    )
    extract = os.path.join(DOWNLOAD_DIR, "shalla")
    if not os.path.exists(extract):
        with tarfile.open(path, 'r:gz') as tar:
            tar.extractall(extract)
    bl = os.path.join(extract, 'BL')
    if os.path.exists(bl):
        import_folder_list(bl, SHALLA_MAP, "shalla")


def import_ut1():
    print("\n-- UT1 BLACKLISTS --")
    path = download(
        "https://dsi.ut-capitole.fr/blacklists/download/blacklists.tar.gz",
        "ut1_blacklists.tar.gz"
    )
    extract = os.path.join(DOWNLOAD_DIR, "ut1")
    if not os.path.exists(extract):
        with tarfile.open(path, 'r:gz') as tar:
            tar.extractall(extract)
    bl = os.path.join(extract, 'blacklists')
    if os.path.exists(bl):
        import_folder_list(bl, UT1_MAP, "ut1")


def import_stevenblack():
    print("\n-- STEVEN BLACK HOSTS --")
    path = download(
        "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
        "stevenblack_base.txt"
    )
    entries = []
    with open(path, errors='ignore') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ('0.0.0.0', '127.0.0.1'):
                domain = parts[1]
                if domain in ('0.0.0.0', 'localhost', 'local', 'broadcasthost'):
                    continue
                sld = extract_sld(domain)
                if sld and len(sld) > 1:
                    entries.append((sld, "advertising"))
    bulk_insert_domains(entries, "stevenblack")


def show_stats():
    print("\n-- DATABASE STATISTICS --")
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM known_domains")
    print(f"  Total domains:  {cur.fetchone()[0]:,}")

    cur.execute("SELECT COUNT(*) FROM keyword_rules")
    print(f"  Keywords:       {cur.fetchone()[0]:,}")

    cur.execute("""
        SELECT c.name, COUNT(*) as cnt 
        FROM known_domains kd 
        JOIN categories c ON c.id = kd.category_id
        GROUP BY c.name ORDER BY cnt DESC
    """)
    print(f"\n  By category:")
    for name, cnt in cur.fetchall():
        bar = '█' * min(cnt // 1000, 40)
        print(f"    {name:<20s} {cnt:>8,}  {bar}")

    cur.execute("""
        SELECT source, COUNT(*) as cnt 
        FROM known_domains 
        GROUP BY source ORDER BY cnt DESC
    """)
    print(f"\n  By source:")
    for source, cnt in cur.fetchall():
        print(f"    {source:<25s} {cnt:>8,}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument('--source', '-s', choices=['shalla', 'ut1', 'stevenblack', 'all', 'stats'], default='stats')
    args = p.parse_args()

    if args.source == 'stats':
        show_stats()
    elif args.source == 'all':
        import_shalla()
        import_ut1()
        import_stevenblack()
        show_stats()
    elif args.source == 'shalla':
        import_shalla()
        show_stats()
    elif args.source == 'ut1':
        import_ut1()
        show_stats()
    elif args.source == 'stevenblack':
        import_stevenblack()
        show_stats()