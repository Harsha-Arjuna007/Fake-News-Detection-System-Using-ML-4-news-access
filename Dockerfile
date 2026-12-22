FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLASK_ENV=production \
    TRUST_PROXY=True \
    SESSION_COOKIE_SECURE=True \
    PORT=5000

WORKDIR /app

# Install minimal runtime packages for lxml & psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install --prefer-binary -r requirements.txt

COPY . .

# Pre-download NLTK stopwords/punkt (built-in EN/HI/TE fallback stays active if blocked)
RUN python setup_check.py --install-nlp || true

# Create non-root runtime user and ensure writable data/models directories
RUN useradd -m -u 1000 appuser && mkdir -p /app/data /app/models && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

CMD ["sh", "-c", "python setup_check.py --init-db && gunicorn app:app --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 4 --timeout 120 --access-logfile - --error-logfile -"]
