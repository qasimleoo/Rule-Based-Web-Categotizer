"""
Database configuration.
Override with environment variables.
"""

import os

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", 5432)),
    "dbname": os.environ.get("DB_NAME", "url_categorizer"),
    "user": os.environ.get("DB_USER", "categorizer"),
    "password": os.environ.get("DB_PASSWORD", "postgres"),
}

# Connection string format
# DB_URL = (
#     f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
#     f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}"
# )