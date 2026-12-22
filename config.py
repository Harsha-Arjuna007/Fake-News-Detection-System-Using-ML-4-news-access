"""Application configuration, project metadata, and multilingual RSS directory."""

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Centralized configuration for The Bharat portal."""

    BASE_DIR = BASE_DIR
    DATA_DIR = BASE_DIR / "data"
    MODELS_DIR = BASE_DIR / "models"
    DB_PATH = BASE_DIR / "data" / "portal.db"
    MODEL_PATH = BASE_DIR / "models" / "best_model.joblib"
    METRICS_PATH = BASE_DIR / "models" / "metrics.json"

    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = int(os.environ.get("PORT", "5000"))
    DEBUG = os.environ.get("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    IS_PRODUCTION = os.environ.get("FLASK_ENV", "").lower() == "production" or bool(os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("FLY_APP_NAME"))
    SITE_URL = os.environ.get("SITE_URL", "").strip().rstrip("/")
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "True" if IS_PRODUCTION else "False").lower() in ("true", "1", "yes")

    # Initial bootstrap admin credentials (used only if admin table is empty)
    DEFAULT_ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "BharatAdmin@2026")

    # RSS Feed settings
    RSS_CACHE_TTL = int(os.environ.get("RSS_CACHE_TTL", "600"))
    RSS_REQUEST_TIMEOUT = int(os.environ.get("RSS_REQUEST_TIMEOUT", "10"))
    RSS_MAX_ITEMS_PER_FEED = int(os.environ.get("RSS_MAX_ITEMS_PER_FEED", "60"))
    ENABLE_OG_IMAGE_FETCH = os.environ.get("ENABLE_OG_IMAGE_FETCH", "False").lower() in ("true", "1", "yes")

    # Security limits
    MAX_ARTICLE_CHARS = 30000
    MAX_URL_FETCH_BYTES = 2 * 1024 * 1024  # 2 MB
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "True" if IS_PRODUCTION else "False").lower() in ("true", "1", "yes")

    # Optional LibreTranslate API
    LIBRETRANSLATE_URL = os.environ.get("LIBRETRANSLATE_URL", "").strip()
    LIBRETRANSLATE_API_KEY = os.environ.get("LIBRETRANSLATE_API_KEY", "").strip()


# Official MCA Project Metadata (displayed consistently on homepage, /project, and footer)
PROJECT_INFO = {
    "brand_name": "The Bharat",
    "brand_tagline": "Fake News Detection System Using Machine Learning",
    "title": "Fake News Detection System Using Machine Learning",
    "domain": "Data Science, AI",
    "objective": "Detect fake news articles automatically",
    "technologies": ["Python", "NLP", "ML"],
    "stack_details": [
        "Python 3.10+ & Flask Web Framework",
        "scikit-learn (TF-IDF, Passive Aggressive, Logistic Regression, Linear SVM, Multinomial NB, Random Forest)",
        "Natural Language Processing (tokenization, stopword removal, n-grams, extractive summarization)",
        "Live Multilingual RSS Aggregation (English, Hindi, Telugu)",
        "SQLite Persistent Storage & Editorial Admin Console",
    ],
    "features": [
        {
            "number": "01",
            "title": "Text Preprocessing",
            "description": (
                "Cleans HTML, URLs, social forward artifacts, emojis, and punctuation; performs "
                "script-aware tokenization and stopword filtering across English, Hindi, and Telugu."
            ),
        },
        {
            "number": "02",
            "title": "News Classification",
            "description": (
                "Combines a trained TF-IDF + scikit-learn classifier with transparent linguistic "
                "verification signals, source credibility checks, and suspicious-claim extraction."
            ),
        },
        {
            "number": "03",
            "title": "Accuracy Comparison of Models",
            "description": (
                "Benchmarks Logistic Regression, Passive Aggressive, Multinomial Naive Bayes, "
                "Linear SVM, and Random Forest with real precision, recall, F1, and confusion matrix outputs."
            ),
        },
        {
            "number": "04",
            "title": "Admin Dashboard",
            "description": (
                "Monitors live RSS feed health, reviews logged verification checks, inspects model "
                "evaluation metrics, exports CSV audit logs, and tests NLP preprocessing stages."
            ),
        },
    ],
}

# Supported Portal Languages
LANGUAGES = {
    "en": {"code": "en", "name": "English", "native": "English", "dir": "ltr"},
    "hi": {"code": "hi", "name": "Hindi", "native": "हिन्दी", "dir": "ltr"},
    "te": {"code": "te", "name": "Telugu", "native": "తెలుగు", "dir": "ltr"},
}

# Canonical Portal Categories
CATEGORIES = [
    {"slug": "india", "label": "India", "label_hi": "भारत", "label_te": "భారతదేశం", "color": "#1a56db"},
    {"slug": "world", "label": "World", "label_hi": "विश्व", "label_te": "ప్రపంచం", "color": "#0f4c81"},
    {"slug": "business", "label": "Business", "label_hi": "व्यापार", "label_te": "వ్యాపారం", "color": "#0e7490"},
    {"slug": "technology", "label": "Technology", "label_hi": "प्रौद्योगिकी", "label_te": "సాంకేతికత", "color": "#4f46e5"},
    {"slug": "sports", "label": "Sports", "label_hi": "खेल", "label_te": "క్రీడలు", "color": "#15803d"},
    {"slug": "entertainment", "label": "Entertainment", "label_hi": "मनोरंजन", "label_te": "వినోదం", "color": "#7c3aed"},
    {"slug": "education", "label": "Education", "label_hi": "शिक्षा", "label_te": "విద్య", "color": "#b45309"},
]

CATEGORY_MAP = {c["slug"]: c for c in CATEGORIES}

# The ONLY 4 Authorized News Sources displayed & verified by this portal.
AUTHORIZED_SOURCES = [
    {"id": "sakshi", "name": "Sakshi", "lang": "TE", "lang_name": "Telugu", "domain": "sakshi.com", "url": "https://www.sakshi.com/"},
    {"id": "tv9telugu", "name": "TV9 Telugu", "lang": "TE", "lang_name": "Telugu", "domain": "tv9telugu.com", "url": "https://tv9telugu.com/"},
    {"id": "bbc", "name": "BBC News", "lang": "EN", "lang_name": "English", "domain": "bbc.com", "url": "https://www.bbc.com/news"},
    {"id": "indiatv", "name": "India TV Hindi", "lang": "HI", "lang_name": "Hindi", "domain": "indiatv.in", "url": "https://www.indiatv.in/"},
]

# STRICTLY ONLY the 4 authorized live RSS news sources:
# 1) Sakshi (Telugu)   2) TV9 Telugu (Telugu)   3) BBC News (English)   4) India TV Hindi (Hindi)
RSS_FEEDS = [
    # --- 1. SAKSHI (TELUGU) ---
    {
        "id": "te-sakshi-rss",
        "name": "Sakshi Telugu",
        "language": "te",
        "category": "india",
        "url": "https://www.sakshi.com/rss.xml",
        "homepage": "https://www.sakshi.com/",
    },
    {
        "id": "te-sakshi-latest",
        "name": "Sakshi Telugu - Latest",
        "language": "te",
        "category": "world",
        "url": "https://news.google.com/rss/search?q=site:sakshi.com&hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://www.sakshi.com/",
    },
    # --- 2. TV9 TELUGU (TELUGU) ---
    {
        "id": "te-tv9-feed",
        "name": "TV9 Telugu",
        "language": "te",
        "category": "india",
        "url": "https://tv9telugu.com/feed",
        "homepage": "https://tv9telugu.com/",
    },
    # --- 3. BBC NEWS (ENGLISH) ---
    {
        "id": "en-bbc-top",
        "name": "BBC News - Top Stories",
        "language": "en",
        "category": "india",
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
        "homepage": "https://www.bbc.com/news",
    },
    {
        "id": "en-bbc-world",
        "name": "BBC News - World",
        "language": "en",
        "category": "world",
        "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "homepage": "https://www.bbc.com/news/world",
    },
    {
        "id": "en-bbc-tech",
        "name": "BBC News - Technology",
        "language": "en",
        "category": "technology",
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "homepage": "https://www.bbc.com/news/technology",
    },
    # --- 4. INDIA TV HINDI (HINDI) ---
    {
        "id": "hi-indiatv-top",
        "name": "India TV Hindi - Top Stories",
        "language": "hi",
        "category": "india",
        "url": "https://www.indiatv.in/rssnews/topstory.xml",
        "homepage": "https://www.indiatv.in/",
    },
    {
        "id": "hi-indiatv-india",
        "name": "India TV Hindi - India",
        "language": "hi",
        "category": "india",
        "url": "https://www.indiatv.in/rssnews/topstory-india.xml",
        "homepage": "https://www.indiatv.in/india",
    },
    {
        "id": "hi-indiatv-world",
        "name": "India TV Hindi - World",
        "language": "hi",
        "category": "world",
        "url": "https://www.indiatv.in/rssnews/topstory-world.xml",
        "homepage": "https://www.indiatv.in/world",
    },
]

# STRICTLY ONLY the 4 authorized news source domains allowed as REAL NEWS.
# Any URL outside these 4 sources is flagged as FAKE NEWS (unverified / unauthorized source).
REPUTABLE_DOMAINS = {
    "sakshi.com": "Sakshi (Telugu)",
    "tv9telugu.com": "TV9 Telugu",
    "bbc.com": "BBC News (English)",
    "bbc.co.uk": "BBC News (English)",
    "indiatv.in": "India TV Hindi",
    "indiatvnews.com": "India TV Hindi",
}

# Known satire / parody / unverified blog patterns (informational flag, never defamatory)
SATIRE_OR_LOW_TRUST_PATTERNS = [
    "theonion.com",
    "babylonbee.com",
    "fakingnews.com",
    "theunrealtimes.com",
    "clickhole.com",
    "blogspot.",
    "wordpress.com",
    "medium.com",
]
