### Project Structure

```bash
url-categorizer/
|- config.py              # Database config
|- db_setup.py            # PostgreSQL schema + seed data
|- word_splitter.py       # Compound word splitter
|- url_parser.py          # URL feature extractor
|- rule_engine.py         # Core categorizer
|- importer.py            # Import external datasets
|- api_server.py          # Flask REST API
|- cli.py                 # Command-line tool
|- improve.py             # Rule improvement tools
|- requirements.txt
|- sql/
    |- 01_schema.sql
    |- 02_seed_domains.sql
    |- 03_seed_keywords.sql
    |- 04_seed_tld_hints.sql
```

### Database Setup

#### 1. Install dependencies
```bash
cat > requirements.txt << 'EOF'
psycopg2-binary>=2.9.9
flask>=3.0.0
requests>=2.31.0
EOF
```

```bash
pip install -r requirements.txt
```

#### 2. Create PostgreSQL database
```bash
sudo -u postgres psql -h localhost -p 5432
\l
CREATE DATABASE url_categorizer;
CREATE USER categorizer WITH PASSWORD 'postgres';
GRANT ALL ON DATABASE url_categorizer TO categorizer;
GRANT CREATE ON SCHEMA public TO categorizer;
```

### Start Project

#### 1. Installation
```bash
pip install psycopg2-binary flask requests
```

#### 2. Create database
`CREATE DATABASE `

#### 3. Setup schema and seed data
```bash
python3 db_setup.py
```

# 4. Import external datasets (optional but recommended)
```bash
python importer.py --source shalla     # 1.7M domains
python importer.py --source ut1        # 2M domains
python importer.py --stats             # Check
```

#### 5. Test with CLI
```bash
python cli.py -u "whoisfreaks.com"
python cli.py -u "whoisfreaks.com" --debug
python cli.py --interactive
```

#### 6. Start API
```bash
python3 api_server.py
```

#### 7. Test API
```bash
curl "localhost:5000/categorize?url=whoisfreaks.com"
curl "localhost:5000/debug?url=ipgeolocation.io"
curl "localhost:5000/stats"
```

#### 8. Improve rules
```bash
python improve.py --all
```

###### Improvement Cycle Summary

```
---------------------------------------------------------------
│              CONTINUOUS IMPROVEMENT CYCLE                   │
│                                                             │
│  ------------     ------------     ------------             │
│  │  STEP 1  │---->│  STEP 2  │---->│  STEP 3  │             │
│  │ Find low │     │ Find un- │     │ Discover │             │
│  │ confid.  │     │ categ.   │     │ new keys │             │
│  ------------     ------------     ------------             │
│       │                                  │                  │
│       |                                  |                  │
│  ------------     ------------     ------------             │
│  │  STEP 6  │<----│  STEP 5  │<----│  STEP 4  │             │
│  │ Check    │     │ Accuracy │     │ Fix      │             │
│  │ coverage │     │ report   │     │ conflicts│             │
│  ------------     ------------     ------------             │
│       │                                                     │
│       |                                                     │
│  ------------                                               │
│  │  STEP 7  │  Import more external data                    │
│  │  Import  │  (Shalla, UT1, Kaggle, etc.)                  │
│  ------------                                               │
│       │                                                     │
│       |                                                     │
│  REPEAT every week                                          │
---------------------------------------------------------------
```

PRIORITY ORDER:
  1. Import Shalla + UT1 (instant 3M+ domains)      <- DO FIRST
  2. Run `improve.py --all` (find gaps)
  3. Add missing domains via `/add-domain` API
  4. Add missing keywords via `/add-keyword` API  
  5. Collect user feedback via `/feedback` API
  6. Apply feedback: `curl -X POST /apply-feedback`
  7. Repeat weekly