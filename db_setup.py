"""
PostgreSQL schema creation and seed (insert initial) data
Run once: python3 db_setup.py
"""

import psycopg2
from psycopg2.extras import execute_values
from config import DB_CONFIG

# -------------------------------------------------------
#  SCHEMA
# -------------------------------------------------------

SCHEMA_SQL = """
-- ------------------------------------------------------
-- 1. CATEGORIES: Master list of all categories
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(50) UNIQUE NOT NULL,
    display     VARCHAR(100),
    description TEXT,
    parent_id   INTEGER REFERENCES categories(id),
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_categories_name ON categories(name);

-- ------------------------------------------------------
-- 2. KNOWN_DOMAINS: Domain -> Category mapping
--    This is the PRIMARY lookup table.
--    SLD (second-level domain) is the key.
--    e.g., "github" -> "technology"
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS known_domains (
    id          SERIAL PRIMARY KEY,
    sld         VARCHAR(255) NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    confidence  REAL DEFAULT 1.0,
    source      VARCHAR(100) DEFAULT 'manual',
    full_domain VARCHAR(500),
    notes       TEXT,
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW(),
    UNIQUE(sld, category_id)
);

CREATE INDEX IF NOT EXISTS idx_known_domains_sld ON known_domains(sld);
CREATE INDEX IF NOT EXISTS idx_known_domains_category ON known_domains(category_id);
CREATE INDEX IF NOT EXISTS idx_known_domains_source ON known_domains(source);

-- ------------------------------------------------------
-- 3. KEYWORD_RULES: Keywords that signal a category
--    Each keyword has a weight (importance score).
--    Higher weight = stronger signal.
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS keyword_rules (
    id          SERIAL PRIMARY KEY,
    keyword     VARCHAR(100) NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    weight      REAL DEFAULT 3.0,
    is_negative BOOLEAN DEFAULT FALSE,
    source      VARCHAR(100) DEFAULT 'manual',
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT NOW(),
    UNIQUE(keyword, category_id, is_negative)
);

CREATE INDEX IF NOT EXISTS idx_keyword_rules_keyword ON keyword_rules(keyword);
CREATE INDEX IF NOT EXISTS idx_keyword_rules_category ON keyword_rules(category_id);

-- ------------------------------------------------------
-- 4. TLD_HINTS: TLD -> Category hints
--    e.g., ".edu" -> "education" (weight 8.0)
--    e.g., ".io" -> "technology" (weight 1.5)
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS tld_hints (
    id          SERIAL PRIMARY KEY,
    tld         VARCHAR(20) UNIQUE NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    weight      REAL DEFAULT 3.0,
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tld_hints_tld ON tld_hints(tld);

-- ------------------------------------------------------
-- 5. CATEGORIZATION_LOG: Track every categorization
--    For analytics, accuracy measurement, improvement.
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS categorization_log (
    id              SERIAL PRIMARY KEY,
    url             TEXT NOT NULL,
    sld             VARCHAR(255),
    category_name   VARCHAR(50),
    confidence      REAL,
    method          VARCHAR(50),
    matched_tokens  TEXT[],
    raw_scores      JSONB,
    latency_ms      REAL,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_log_sld ON categorization_log(sld);
CREATE INDEX IF NOT EXISTS idx_log_category ON categorization_log(category_name);
CREATE INDEX IF NOT EXISTS idx_log_created ON categorization_log(created_at);
CREATE INDEX IF NOT EXISTS idx_log_confidence ON categorization_log(confidence);

-- ------------------------------------------------------
-- 6. FEEDBACK: User corrections for continuous improvement
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS feedback (
    id                  SERIAL PRIMARY KEY,
    url                 TEXT NOT NULL,
    sld                 VARCHAR(255),
    predicted_category  VARCHAR(50),
    correct_category    VARCHAR(50) NOT NULL,
    source              VARCHAR(100) DEFAULT 'user',
    applied             BOOLEAN DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_feedback_sld ON feedback(sld);
CREATE INDEX IF NOT EXISTS idx_feedback_applied ON feedback(applied);

-- ------------------------------------------------------
-- 7. DICTIONARY_WORDS: For compound word splitting
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS dictionary_words (
    id          SERIAL PRIMARY KEY,
    word        VARCHAR(50) UNIQUE NOT NULL,
    word_type   VARCHAR(30) DEFAULT 'general',
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dictionary_word ON dictionary_words(word);

-- ------------------------------------------------------
-- 8. IMPORT_LOG: Track data imports
-- ------------------------------------------------------
CREATE TABLE IF NOT EXISTS import_log (
    id          SERIAL PRIMARY KEY,
    source      VARCHAR(100) NOT NULL,
    domains_added INTEGER DEFAULT 0,
    keywords_added INTEGER DEFAULT 0,
    status      VARCHAR(20) DEFAULT 'completed',
    notes       TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

-- ------------------------------------------------------
-- VIEWS: Useful prebuilt queries
-- ------------------------------------------------------

CREATE OR REPLACE VIEW v_domain_lookup AS
SELECT
    kd.sld,
    c.name AS category,
    kd.confidence,
    kd.source
FROM known_domains kd
JOIN categories c ON c.id = kd.category_id
WHERE kd.is_active = TRUE AND c.is_active = TRUE;

CREATE OR REPLACE VIEW v_keyword_lookup AS
SELECT
    kr.keyword,
    c.name AS category,
    kr.weight,
    kr.is_negative
FROM keyword_rules kr
JOIN categories c ON c.id = kr.category_id
WHERE kr.is_active = TRUE AND c.is_active = TRUE;

CREATE OR REPLACE VIEW v_tld_lookup AS
SELECT
    th.tld,
    c.name AS category,
    th.weight
FROM tld_hints th
JOIN categories c ON c.id = th.category_id
WHERE th.is_active = TRUE AND c.is_active = TRUE;

CREATE OR REPLACE VIEW v_accuracy_stats AS
SELECT
    category_name,
    COUNT(*) as total,
    AVG(confidence) as avg_confidence,
    COUNT(*) FILTER (WHERE confidence >= 0.8) as high_conf,
    COUNT(*) FILTER (WHERE confidence < 0.3) as low_conf
FROM categorization_log
WHERE created_at > NOW() - INTERVAL '7 days'
GROUP BY category_name
ORDER BY total DESC;

CREATE OR REPLACE VIEW v_feedback_pending AS
SELECT
    sld,
    correct_category,
    COUNT(*) as votes,
    MIN(created_at) as first_reported
FROM feedback
WHERE applied = FALSE
GROUP BY sld, correct_category
HAVING COUNT(*) >= 2
ORDER BY votes DESC;
"""

# -------------------------------------------------------
#  SEED DATA
# -------------------------------------------------------

CATEGORIES = [
    ("technology", "Technology", "Software, hardware, IT, DNS tools, hosting"),
    ("news", "News", "News outlets, journalism, press"),
    ("shopping", "Shopping", "E-commerce, retail, online stores"),
    ("education", "Education", "Schools, courses, learning platforms"),
    ("sports", "Sports", "Sports news, scores, leagues"),
    ("entertainment", "Entertainment", "Movies, music, gaming, streaming"),
    ("finance", "Finance", "Banking, stocks, cryptocurrency"),
    ("health", "Health", "Medical, wellness, fitness"),
    ("social_media", "Social Media", "Social networks, forums, messaging"),
    ("travel", "Travel", "Hotels, flights, tourism"),
    ("food", "Food & Cooking", "Recipes, restaurants, cooking"),
    ("government", "Government", "Government agencies, civic services"),
    ("adult", "Adult", "NSFW content"),
    ("search_engine", "Search Engine", "Search engines"),
    ("communication", "Communication", "Email, messaging, video calls"),
    ("advertising", "Advertising", "Ads, trackers, marketing"),
    ("malware", "Malware", "Malicious software, threats"),
    ("phishing", "Phishing", "Phishing, scam sites"),
    ("gambling", "Gambling", "Betting, casinos, gambling"),
    ("automotive", "Automotive", "Cars, vehicles, automotive"),
    ("real_estate", "Real Estate", "Property, housing, rentals"),
    ("career", "Career", "Job search, recruitment"),
    ("religion", "Religion", "Religious organizations, faith"),
    ("uncategorized", "Uncategorized", "No category matched"),
]

KNOWN_DOMAINS = {
    "technology": [
        "github", "gitlab", "stackoverflow", "stackexchange",
        "techcrunch", "wired", "arstechnica", "theverge",
        "npmjs", "pypi", "docker", "kubernetes",
        "digitalocean", "heroku", "netlify", "vercel",
        "cloudflare", "fastly", "linode", "vultr",
        "whoisfreaks", "domaintools", "dnschecker", "mxtoolbox",
        "ipgeolocation", "ipinfo", "whatismyip", "shodan",
        "censys", "virustotal", "sslshopper", "ssllabs",
        "namecheap", "godaddy", "siteground", "hostgator",
        "bluehost", "hover", "porkbun", "dynadot",
        "hackerrank", "leetcode", "codepen", "jsfiddle",
        "replit", "glitch", "codesandbox", "codewars",
        "mozilla", "apache", "nginx", "wordpress",
        "drupal", "joomla", "magento", "shopify",
    ],
    "news": [
        "cnn", "bbc", "reuters", "nytimes", "foxnews",
        "aljazeera", "theguardian", "washingtonpost",
        "huffpost", "apnews", "nbcnews", "abcnews",
        "cbsnews", "usatoday", "latimes", "politico",
        "thehill", "axios", "vox", "buzzfeed",
        "vice", "slate", "salon", "theatlantic",
        "newyorker", "economist", "newsweek", "time",
        "usnews", "npr", "pbs", "bbc",
    ],
    "social_media": [
        "facebook", "twitter", "instagram", "linkedin",
        "reddit", "tiktok", "pinterest", "snapchat",
        "tumblr", "mastodon", "discord", "quora",
        "whatsapp", "telegram", "signal", "wechat",
        "vk", "weibo", "threads", "bluesky",
    ],
    "shopping": [
        "amazon", "ebay", "walmart", "etsy",
        "aliexpress", "alibaba", "bestbuy", "target",
        "costco", "wayfair", "zappos", "overstock",
        "nordstrom", "macys", "nike", "adidas",
        "zara", "hm", "uniqlo", "asos",
        "shopify", "bigcommerce", "woocommerce",
    ],
    "entertainment": [
        "youtube", "netflix", "twitch", "spotify",
        "hulu", "disneyplus", "hbomax", "peacock",
        "primevideo", "appletv", "crunchyroll", "funimation",
        "imdb", "rottentomatoes", "metacritic", "letterboxd",
        "soundcloud", "bandcamp", "deezer", "tidal",
        "vimeo", "dailymotion", "ign", "gamespot",
        "steam", "epicgames", "gog", "itch",
    ],
    "education": [
        "coursera", "udemy", "edx", "khanacademy",
        "wikipedia", "britannica", "duolingo", "codecademy",
        "skillshare", "udacity", "pluralsight", "treehouse",
        "brilliant", "masterclass", "linkedin", "futurelearn",
        "mit", "stanford", "harvard", "oxford",
        "cambridge", "yale", "princeton", "caltech",
    ],
    "finance": [
        "paypal", "coinbase", "robinhood", "bloomberg",
        "marketwatch", "binance", "stripe", "wise",
        "square", "venmo", "cashapp", "zelle",
        "schwab", "fidelity", "vanguard", "etrade",
        "ameritrade", "interactivebrokers", "kraken", "gemini",
        "bankofamerica", "chase", "wellsfargo", "citibank",
        "capitalone", "discover", "usbank", "ally",
    ],
    "sports": [
        "espn", "nba", "nfl", "fifa",
        "mlb", "nhl", "mls", "ufc",
        "bleacherreport", "cbssports", "foxsports", "nbcsports",
        "skysports", "bein", "dazn", "theathletic",
        "sportsillustrated", "sportingnews", "yahoo",
        "cricbuzz", "espncricinfo", "flashscore",
    ],
    "health": [
        "webmd", "mayoclinic", "healthline", "medscape",
        "nih", "cdc", "who", "clevelandclinic",
        "hopkinsmedicine", "mountsinai", "nhs",
        "psychologytoday", "drugs", "medlineplus",
        "myfitnesspal", "fitbit", "peloton",
        "headspace", "calm", "betterhelp",
    ],
    "travel": [
        "booking", "airbnb", "tripadvisor", "expedia",
        "kayak", "skyscanner", "hotels", "vrbo",
        "lonelyplanet", "agoda", "hostelworld",
        "southwest", "delta", "united", "american",
        "marriott", "hilton", "hyatt", "ihg",
        "viator", "getyourguide", "rome2rio",
    ],
    "search_engine": [
        "google", "bing", "duckduckgo", "yahoo",
        "baidu", "yandex", "brave", "ecosia",
        "startpage", "searx", "qwant", "mojeek",
    ],
    "government": [
        "whitehouse", "nasa", "irs", "cdc",
        "fbi", "cia", "nsa", "dhs",
        "state", "defense", "justice", "treasury",
        "fda", "epa", "sec", "fcc",
        "usps", "ssa", "va", "hud",
    ],
    "communication": [
        "gmail", "outlook", "protonmail", "fastmail",
        "zoom", "slack", "teams", "webex",
        "skype", "meet", "hangouts",
    ],
    "food": [
        "allrecipes", "foodnetwork", "epicurious",
        "bonappetit", "seriouseats", "simplyrecipes",
        "tasty", "delish", "cookinglight",
        "doordash", "ubereats", "grubhub", "postmates",
        "yelp", "opentable", "resy",
    ],
    "automotive": [
        "autotrader", "carvana", "carfax", "cargurus",
        "edmunds", "kbb", "truecar", "carmax",
        "tesla", "ford", "gm", "toyota",
        "honda", "bmw", "mercedes", "audi",
    ],
    "real_estate": [
        "zillow", "redfin", "realtor", "trulia",
        "apartments", "rent", "hotpads",
        "compass", "century21", "coldwellbanker",
    ],
    "gambling": [
        "draftkings", "fanduel", "betmgm", "caesars",
        "pokerstars", "partypoker", "bet365",
    ],
}

KEYWORD_RULES = {
    "technology": [
        # (keyword, weight)
        ("whois", 5), ("dns", 5), ("ssl", 5), ("api", 5),
        ("geolocation", 5), ("lookup", 4), ("hosting", 5),
        ("server", 4), ("cloud", 4), ("programming", 5),
        ("developer", 5), ("coding", 5), ("software", 5),
        ("opensource", 5), ("devops", 5), ("database", 5),
        ("linux", 5), ("docker", 5), ("kubernetes", 5),
        ("cyber", 5), ("firewall", 5), ("encryption", 5),
        ("traceroute", 5), ("nameserver", 5), ("registrar", 5),
        ("validator", 4), ("checker", 3), ("scanner", 4),
        ("tech", 3), ("code", 3), ("dev", 3), ("hack", 3),
        ("script", 3), ("debug", 3), ("deploy", 3),
        ("git", 3), ("repo", 3), ("framework", 3),
        ("python", 3), ("java", 3), ("javascript", 3),
        ("algorithm", 3), ("blockchain", 3), ("domain", 3),
        ("web", 2), ("proxy", 3), ("vpn", 3), ("cdn", 3),
        ("tool", 2), ("tools", 2), ("data", 1), ("network", 2),
        ("monitor", 2), ("protocol", 3), ("ip", 4),
    ],
    "news": [
        ("news", 5), ("breaking", 5), ("headline", 5),
        ("headlines", 5), ("article", 3), ("editorial", 4),
        ("press", 3), ("journalism", 5), ("reporter", 4),
        ("politics", 3), ("election", 3), ("gazette", 4),
        ("tribune", 4), ("herald", 4), ("chronicle", 4),
        ("times", 2), ("post", 1), ("daily", 2), ("media", 2),
        ("coverage", 3), ("investigation", 3), ("opinion", 2),
    ],
    "sports": [
        ("sports", 5), ("sport", 5), ("score", 5), ("scores", 5),
        ("standings", 5), ("playoff", 5), ("championship", 5),
        ("tournament", 5), ("league", 4), ("nba", 5), ("nfl", 5),
        ("mlb", 5), ("nhl", 5), ("fifa", 5), ("football", 4),
        ("soccer", 5), ("basketball", 5), ("baseball", 5),
        ("hockey", 5), ("tennis", 5), ("cricket", 5),
        ("athlete", 4), ("player", 3), ("team", 2), ("match", 3),
        ("coach", 4), ("stadium", 4), ("roster", 4), ("draft", 4),
    ],
    "shopping": [
        ("shop", 5), ("shopping", 5), ("buy", 4), ("store", 4),
        ("product", 4), ("products", 4), ("cart", 5),
        ("checkout", 5), ("purchase", 5), ("deal", 4), ("deals", 4),
        ("sale", 4), ("discount", 4), ("coupon", 5), ("price", 3),
        ("shipping", 4), ("delivery", 3), ("retail", 4),
        ("marketplace", 5), ("ecommerce", 5), ("fashion", 3),
    ],
    "education": [
        ("learn", 4), ("learning", 4), ("course", 5), ("courses", 5),
        ("tutorial", 5), ("lesson", 4), ("education", 5),
        ("university", 5), ("college", 5), ("school", 4),
        ("academy", 4), ("student", 4), ("study", 3), ("degree", 4),
        ("lecture", 4), ("professor", 4), ("teacher", 4),
        ("syllabus", 5), ("curriculum", 5), ("research", 3),
        ("training", 3), ("encyclopedia", 5),
    ],
    "entertainment": [
        ("movie", 5), ("movies", 5), ("film", 4), ("cinema", 5),
        ("music", 4), ("song", 4), ("album", 4), ("video", 3),
        ("streaming", 5), ("stream", 3), ("watch", 3),
        ("episode", 5), ("series", 3), ("anime", 5), ("manga", 5),
        ("gaming", 5), ("gamer", 5), ("esports", 5), ("podcast", 4),
        ("entertainment", 5), ("comedy", 4),
    ],
    "finance": [
        ("bank", 5), ("banking", 5), ("finance", 5), ("financial", 5),
        ("stock", 5), ("stocks", 5), ("trading", 5), ("invest", 5),
        ("investment", 5), ("portfolio", 5), ("crypto", 4),
        ("bitcoin", 5), ("forex", 5), ("currency", 4),
        ("loan", 4), ("mortgage", 5), ("insurance", 5),
        ("credit", 3), ("wealth", 4), ("fintech", 5), ("payment", 3),
    ],
    "health": [
        ("health", 4), ("medical", 5), ("medicine", 5),
        ("doctor", 5), ("hospital", 5), ("clinic", 5),
        ("symptom", 5), ("symptoms", 5), ("disease", 5),
        ("diagnosis", 5), ("treatment", 5), ("therapy", 4),
        ("surgery", 5), ("prescription", 5), ("pharmacy", 5),
        ("vaccine", 5), ("mental", 3), ("wellness", 3),
        ("nutrition", 3), ("diet", 3),
    ],
    "adult": [
        ("porn", 10), ("xxx", 10), ("nsfw", 10), ("adult", 5),
        ("sex", 5), ("nude", 8), ("naked", 8), ("erotic", 8),
        ("hentai", 8), ("explicit", 5), ("onlyfans", 8),
    ],
    "social_media": [
        ("social", 4), ("community", 3), ("forum", 5),
        ("discussion", 3), ("profile", 3), ("feed", 3),
        ("follow", 3), ("followers", 4), ("chat", 3),
        ("messaging", 4), ("subreddit", 5), ("hashtag", 4),
    ],
    "travel": [
        ("travel", 5), ("hotel", 5), ("flight", 5), ("flights", 5),
        ("airline", 5), ("airport", 5), ("booking", 4),
        ("reservation", 5), ("resort", 5), ("vacation", 5),
        ("cruise", 5), ("hostel", 5), ("itinerary", 5),
        ("destination", 4), ("tourism", 5),
    ],
    "food": [
        ("food", 5), ("recipe", 5), ("recipes", 5), ("cooking", 5),
        ("chef", 5), ("restaurant", 5), ("cuisine", 5),
        ("ingredient", 4), ("baking", 4), ("menu", 3),
        ("meal", 4), ("dinner", 4), ("kitchen", 4),
    ],
    "government": [
        ("government", 5), ("federal", 5), ("senate", 5),
        ("congress", 5), ("parliament", 5), ("legislation", 5),
        ("judicial", 5), ("constitution", 5), ("municipal", 4),
        ("election", 3), ("vote", 3), ("voter", 4), ("law", 3),
    ],
}

# Negative keywords: tokens that REDUCE a category's score
NEGATIVE_KEYWORDS = {
    "health": [
        ("whois", 5), ("dns", 5), ("ssl", 5), ("api", 5),
        ("code", 3), ("programming", 5), ("developer", 5),
        ("hosting", 5), ("server", 5), ("domain", 4),
        ("ip", 3), ("lookup", 3), ("github", 5), ("docker", 5),
        ("linux", 5), ("software", 5), ("geolocation", 5),
        ("checker", 3), ("shop", 3), ("buy", 3),
        ("score", 3), ("nba", 5), ("nfl", 5),
    ],
    "food": [
        ("whois", 5), ("dns", 5), ("code", 3),
        ("programming", 5), ("software", 5), ("stock", 3),
    ],
    "shopping": [
        ("whois", 5), ("dns", 5), ("programming", 5),
        ("article", 2), ("news", 2),
    ],
}

TLD_HINTS = {
    # --- STRONG GOVERNMENT / EDUCATION ---
    "edu": ("education", 8.0),
    "edu.au": ("education", 8.0),
    "ac.uk": ("education", 8.0),
    "ac.in": ("education", 8.0),
    "edu.pk": ("education", 8.0),

    "gov": ("government", 8.0),
    "gov.uk": ("government", 8.0),
    "gov.in": ("government", 8.0),
    "gob": ("government", 7.5),
    "mil": ("government", 8.0),

    # --- TECHNOLOGY ---
    "io": ("technology", 1.5),
    "dev": ("technology", 3.0),
    "tech": ("technology", 3.0),
    "app": ("technology", 2.0),
    "ai": ("technology", 2.5),
    "codes": ("technology", 3.0),
    "cloud": ("technology", 3.0),
    "systems": ("technology", 2.0),
    "software": ("technology", 3.0),
    "digital": ("technology", 2.5),
    "network": ("technology", 2.5),
    "data": ("technology", 2.5),
    "cyber": ("technology", 3.5),
    "security": ("technology", 3.0),
    "host": ("technology", 2.5),
    "server": ("technology", 2.5),
    "website": ("technology", 2.0),
    "online": ("technology", 1.5),
    "site": ("technology", 1.5),

    # --- SHOPPING / ECOMMERCE ---
    "shop": ("shopping", 3.0),
    "store": ("shopping", 3.0),
    "buy": ("shopping", 3.0),
    "sale": ("shopping", 3.0),
    "deals": ("shopping", 3.0),
    "discount": ("shopping", 3.0),
    "market": ("shopping", 2.5),
    "mall": ("shopping", 2.5),
    "boutique": ("shopping", 2.5),
    "cart": ("shopping", 2.5),
    "shopping": ("shopping", 3.0),

    # --- FINANCE ---
    "finance": ("finance", 3.0),
    "bank": ("finance", 3.0),
    "money": ("finance", 2.0),
    "loan": ("finance", 3.0),
    "loans": ("finance", 3.0),
    "credit": ("finance", 3.0),
    "invest": ("finance", 3.0),
    "trading": ("finance", 3.0),
    "forex": ("finance", 3.5),
    "fund": ("finance", 2.5),
    "capital": ("finance", 2.5),
    "insurance": ("finance", 3.0),
    "tax": ("finance", 3.0),
    "accountant": ("finance", 3.0),

    # --- HEALTH ---
    "health": ("health", 3.0),
    "care": ("health", 2.5),
    "clinic": ("health", 3.0),
    "doctor": ("health", 3.0),
    "hospital": ("health", 3.0),
    "med": ("health", 2.5),
    "medical": ("health", 3.0),
    "pharmacy": ("health", 3.0),
    "dentist": ("health", 3.0),
    "therapy": ("health", 2.5),
    "fitness": ("health", 2.0),
    "wellness": ("health", 2.5),

    # --- NEWS / MEDIA ---
    "news": ("news", 3.0),
    "press": ("news", 3.0),
    "media": ("news", 2.5),
    "blog": ("news", 2.0),
    "journal": ("news", 3.0),
    "magazine": ("news", 3.0),
    "radio": ("news", 2.5),
    "tv": ("news", 2.5),

    # --- ENTERTAINMENT ---
    "game": ("entertainment", 2.0),
    "games": ("entertainment", 2.0),
    "film": ("entertainment", 2.0),
    "movie": ("entertainment", 2.5),
    "music": ("entertainment", 2.0),
    "video": ("entertainment", 2.0),
    "stream": ("entertainment", 2.5),
    "live": ("entertainment", 1.5),
    "show": ("entertainment", 2.0),
    "fan": ("entertainment", 2.0),

    # --- EDUCATION (SOFT SIGNALS) ---
    "school": ("education", 3.0),
    "academy": ("education", 3.0),
    "college": ("education", 3.0),
    "university": ("education", 3.5),
    "training": ("education", 2.5),
    "course": ("education", 2.5),
    "learn": ("education", 2.5),
    "study": ("education", 2.5),

    # --- TRAVEL ---
    "travel": ("travel", 3.0),
    "tour": ("travel", 3.0),
    "tours": ("travel", 3.0),
    "trip": ("travel", 2.5),
    "flights": ("travel", 3.0),
    "hotel": ("travel", 3.0),
    "hotels": ("travel", 3.0),
    "vacation": ("travel", 3.0),
    "holiday": ("travel", 3.0),
    "resort": ("travel", 3.0),

    # --- REAL ESTATE ---
    "realty": ("real_estate", 3.0),
    "realestate": ("real_estate", 3.0),
    "homes": ("real_estate", 3.0),
    "house": ("real_estate", 2.5),
    "property": ("real_estate", 3.0),
    "rent": ("real_estate", 2.5),

    # --- BUSINESS / CORPORATE ---
    "inc": ("business", 2.0),
    "ltd": ("business", 2.0),
    "llc": ("business", 2.0),
    "corp": ("business", 2.0),
    "company": ("business", 2.0),
    "business": ("business", 2.5),
    "enterprise": ("business", 2.5),
    "group": ("business", 2.0),
    "solutions": ("business", 2.0),
    "services": ("business", 2.0),

    # --- SOCIAL ---
    "social": ("social", 2.5),
    "chat": ("social", 2.5),
    "community": ("social", 2.5),
    "forum": ("social", 2.5),
    "network": ("social", 2.0),

    # --- ADULT (VERY STRONG SIGNAL) ---
    "xxx": ("adult", 10.0),
    "adult": ("adult", 10.0),
    "porn": ("adult", 10.0),
    "sex": ("adult", 10.0),
    "cam": ("adult", 8.0),
    "cams": ("adult", 8.0),
    "escort": ("adult", 9.0),
    "dating": ("adult", 5.0),

    # --- CRYPTO ---
    "crypto": ("crypto", 3.0),
    "coin": ("crypto", 3.0),
    "blockchain": ("crypto", 3.0),
    "btc": ("crypto", 3.5),
    "eth": ("crypto", 3.5),

    # --- SPORTS ---
    "sports": ("sports", 3.0),
    "sport": ("sports", 3.0),
    "fitness": ("sports", 2.0),
    "club": ("sports", 2.0),
    "team": ("sports", 2.0),

    # --- FOOD ---
    "food": ("food", 3.0),
    "restaurant": ("food", 3.0),
    "cafe": ("food", 3.0),
    "pizza": ("food", 3.0),
    "kitchen": ("food", 2.5),
    "recipes": ("food", 2.5),
}

def run():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    cur = conn.cursor()

    # -- Create schema ------------------------------
    print("[1/5] Creating schema(s)...")
    cur.execute(SCHEMA_SQL)

    # -- Insert categories --------------------------
    print("[2/5] Inserting categories...")
    for name, display, desc in CATEGORIES:
        cur.execute("""
            INSERT INTO categories (name, display, description)
            VALUES (%s, %s, %s)
            ON CONFLICT (name) DO NOTHING
        """, (name, display, desc))

    # Build category name -> id map
    cur.execute("SELECT id, name FROM categories")
    cat_map = {name: cid for cid, name in cur.fetchall()}

    # -- Insert known domains -----------------------
    print("[3/5] Inserting known domains...")
    domain_count = 0
    for category, domains in KNOWN_DOMAINS.items():
        cat_id = cat_map.get(category)
        if not cat_id:
            continue
        values = [(sld, cat_id, 'seed') for sld in domains]
        execute_values(cur, """
            INSERT INTO known_domains (sld, category_id, source)
            VALUES %s
            ON CONFLICT (sld, category_id) DO NOTHING
        """, values)
        domain_count += len(domains)
    print(f"    -> {domain_count} domains")

    # -- Insert keyword rules ----------------------
    print("[4/5] Inserting keyword rules...")
    kw_count = 0
    for category, keywords in KEYWORD_RULES.items():
        cat_id = cat_map.get(category)
        if not cat_id:
            continue
        values = [(kw, cat_id, w, False, 'seed') for kw, w in keywords]
        execute_values(cur, """
            INSERT INTO keyword_rules (keyword, category_id, weight, is_negative, source)
            VALUES %s
            ON CONFLICT (keyword, category_id, is_negative) DO NOTHING
        """, values)
        kw_count += len(keywords)

    # Negative keywords
    for category, keywords in NEGATIVE_KEYWORDS.items():
        cat_id = cat_map.get(category)
        if not cat_id:
            continue
        values = [(kw, cat_id, w, True, 'seed') for kw, w in keywords]
        execute_values(cur, """
            INSERT INTO keyword_rules (keyword, category_id, weight, is_negative, source)
            VALUES %s
            ON CONFLICT (keyword, category_id, is_negative) DO NOTHING
        """, values)
        kw_count += len(keywords)
    print(f"    -> {kw_count} keywords")

    # -- Insert TLD hints --------------------------
    print("[5/5] Inserting TLD hints...")
    for tld, (category, weight) in TLD_HINTS.items():
        cat_id = cat_map.get(category)
        if cat_id:
            cur.execute("""
                INSERT INTO tld_hints (tld, category_id, weight)
                VALUES (%s, %s, %s)
                ON CONFLICT (tld) DO NOTHING
            """, (tld, cat_id, weight))
    print(f"    -> {len(TLD_HINTS)} TLD hints")

    cur.close()
    conn.close()

    # Stats
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM known_domains")
    d = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM keyword_rules")
    k = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM tld_hints")
    t = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM categories")
    c = cur.fetchone()[0]
    cur.close()
    conn.close()

    print(f"\n Database ready!")
    print(f"   Categories:    {c}")
    print(f"   Known domains: {d}")
    print(f"   Keywords:      {k}")
    print(f"   TLD hints:     {t}")


if __name__ == "__main__":
    run()