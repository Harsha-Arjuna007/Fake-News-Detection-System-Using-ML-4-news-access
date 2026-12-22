# The Bharat — Fake News Detection System Using Machine Learning

A professional Indian digital news portal integrated with an automated Machine Learning & NLP news verification engine (**MCA Final Project**).

## Official Project Details
- **Project Title:** Fake News Detection System Using Machine Learning
- **Domain:** Data Science, AI
- **Objective:** Detect fake news articles automatically
- **Technologies:** Python, NLP, ML
- **Core Features:**
  1. Text preprocessing (HTML/URL cleaning, lowercasing, script-aware tokenization & stopword removal for English, Hindi, and Telugu)
  2. News classification (trained TF-IDF + scikit-learn classifier combined with transparent linguistic, attribution, and domain credibility analysis)
  3. Accuracy comparison of models (Logistic Regression, Passive Aggressive Classifier, Linear SVM, Multinomial Naive Bayes, Random Forest)
  4. Admin dashboard (verification audit logs, CSV export, live RSS feed health monitor, model comparison charts, NLP inspector, password management)

## Editorial & Integrity Principles
- **No fabricated news headlines:** All headlines, summaries, and photographs are fetched live from public Indian & international RSS feeds (The Hindu, The Indian Express, BBC, Livemint, Google News Hindi/Telugu). When a feed is offline or unreachable, the UI clearly states it and never invents stories.
- **No fake AI news photography:** Articles display authentic publisher-supplied RSS photos (`media:content`, `media:thumbnail`, `enclosure`, or embedded images). When a publisher omits a photo, a clean editorial monogram card is shown.
- **No fake accuracy statistics:** Evaluation charts on `/project` and `/admin` read strictly from `models/metrics.json` produced by `train_model.py` on a real dataset. Until trained, **AI News Verification** remains fully functional using transparent heuristic & linguistic pre-screening and clearly labels its operating mode.

## Project Structure
```
├── app.py                # Flask web server, routes, JSON APIs & security headers
├── config.py             # Settings, project metadata, multilingual RSS directory, domain trust list
├── database.py           # SQLite storage (verification logs, admin auth, feed status, article cache)
├── rss_service.py        # Thread-safe live RSS aggregator with image extraction & offline handling
├── text_processor.py     # EN/HI/TE NLP preprocessing, extractive summary, key points & claim flagging
├── detector.py           # ML + linguistic verification engine, SSRF-safe URL extractor, translation
├── train_model.py        # Real scikit-learn training & 5-model benchmark script
├── templates/            # Editorial Jinja2 templates (homepage, categories, reader, verify, project, admin)
├── static/               # CSS design system, multilingual i18n JS, verifier client, admin charts, SVG assets
├── data/                 # Place ISOT Fake.csv/True.csv or custom labeled CSV here
└── models/               # Generated best_model.joblib & metrics.json
```

## System Compatibility
- **Windows:** Windows 10 & Windows 11 (64-bit / ARM64). *Windows XP is **not** supported because modern Python 3.10+ and machine-learning libraries (`numpy`, `pandas`, `scikit-learn`) dropped Windows XP support.*
- **macOS:** macOS 12+ (Intel & Apple Silicon).
- **Linux:** Modern Ubuntu/Debian, Fedora, Arch, and similar distributions.
- **Python Version:** **`INSTALL.bat`** checks **`https://www.python.org/downloads/windows/` live every time you run it** (via `get_latest_python.ps1`), installs **today's newest official stable Python** (e.g., **Python 3.15.3** today, newer releases automatically in the future) into `C:\Python<major><minor>`, and **automatically removes older Python versions** after the new version is verified (keeping `Python Launcher`) so disk space is never wasted.

## One-Click Installation & Launch (Windows 10 / 11)
No manual Python download or `pip` commands required!

1. **Install (first time only):** Double-click **`INSTALL.bat`**
   - Verifies Windows 10/11 and active internet connection.
   - Queries `python.org` **live** via `get_latest_python.ps1` to discover today's newest stable Python release (no hardcoded stale version!).
   - Compares against your highest installed Python (`find_python.ps1`). If already up to date, skips downloading. If missing or older, downloads the official **Authenticode-signed** installer and installs it **automatically** into **`C:\Python<major><minor>`** (e.g., **`C:\Python315`**) with **`InstallAllUsers=1`**, **`InstallLauncherAllUsers=1`** (*Use admin privileges when installing `py.exe`*), and **`PrependPath=1`** (*Add `python.exe` to PATH*) enabled — just approve the single Windows UAC prompt!
   - Creates `.venv`, installs every package from `requirements.txt` (`--prefer-binary`), generates a secure `.env`, installs optional NLTK NLP data, initializes `data/portal.db`, and runs full post-install verification via `setup_check.py`.
   - Writes a detailed log to `install_log.txt` and creates `.installed_ok` **only** if verification passes.
2. **Run (every time after):** Double-click **`RUN.bat`**
   - Checks that installation completed cleanly, activates `.venv`, starts the Flask server, automatically opens **`http://127.0.0.1:5000`** in your default browser once listening, and keeps running until you close the window or press `Ctrl+C`.
3. **Admin Dashboard:** `http://127.0.0.1:5000/admin`
   - Default bootstrap username: `admin`
   - Default bootstrap password: `BharatAdmin@2026` (change it immediately inside **Dashboard → NLP Inspector & Settings** or set `ADMIN_PASSWORD` in `.env`).

## One-Click Installation & Launch (macOS / Linux)
```bash
chmod +x install.sh run.sh
./install.sh     # First time only: checks internet, Python 3.10-3.13, .venv, libs, NLP, DB & verifies
./run.sh         # Starts portal and opens http://127.0.0.1:5000 in your default browser
```

## Training the Real ML Model (Optional but Recommended)
1. Place `Fake.csv` and `True.csv` (Kaggle/ISOT Fake & Real News Dataset) into `data/` — see `data/README.md`.
2. Run:
   ```bash
   python train_model.py --isot data/
   ```
3. Open `/project` or `/admin` and click **Reload Model from Disk** to view the real accuracy comparison chart, precision/recall/F1 table, and confusion matrix, and activate ML classification in **AI News Verification**.

## Public Website Deployment (HTTPS)
Complete cloud hosting configurations (`render.yaml`, `Dockerfile`, `Procfile`, `runtime.txt`, `build.sh`, `.gitignore`, `backup_db.py`) and PostgreSQL support are included. See **[DEPLOYMENT.md](DEPLOYMENT.md)** for the full free-vs-paid hosting comparison, GitHub safety checklist, Render/Docker deployment steps, database backups, and Google Search Console setup.

> **Important:** The website is prepared for cloud hosting, not yet deployed live. Follow `DEPLOYMENT.md` to publish it under a real public HTTPS URL.

## Key Routes
- `/` — Homepage (Breaking ticker, Featured story, Trending rail, **AI News Detection**, Latest + India, World, Business, Technology, Sports, Entertainment, Education, Official MCA Project Details)
- `/sources` — **News Sources** directory (live RSS feed status by English/Hindi/Telugu edition, independent fact-checking organizations, and recognized editorial domain whitelist)
- `/verify` — **AI Detection** Studio (Paste text or URL, EN/HI/TE, `REAL NEWS` / `FAKE NEWS` verdict, confidence, complete short summary, key points, suspicious claims, fact-checking evidence & sources, and EN/HI/TE translations)
- `/statistics` — **Statistics** dashboard (real SQLite verification charts, language breakdown, live category coverage, and real ML model accuracy comparison)
- `/project` — **About Project** (official MCA metadata, architecture, live NLP preprocessing inspector, and model comparison chart)
- `/admin/login` & `/admin` — **Dashboard** (admin authentication, audit logs, CSV export, RSS feed controls, model reload, password change)
- `/category/<slug>` — Full section pages (`latest`, `trending`, `india`, `world`, `business`, `technology`, `sports`, `entertainment`, `education`)
- `/article/<id>` — Editorial article reader with one-click **Verify This Article**
- `/search?q=...` — Live news search across cached feeds

## Security Notes
- URL extraction enforces `http`/`https` only and blocks private, loopback, link-local, and reserved IPs to protect against SSRF.
- Admin passwords are stored using Werkzeug salted hashes (`scrypt`/`pbkdf2:sha256`).
- RSS titles and excerpts are HTML-stripped before caching and Jinja2 auto-escaping remains enabled.
- Set a strong random `SECRET_KEY` and `ADMIN_PASSWORD` in `.env` before deploying publicly.
