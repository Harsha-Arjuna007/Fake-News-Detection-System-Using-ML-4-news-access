"""The Bharat — Indian Digital News Portal & ML Fake News Detection System.

Main Flask application entry point serving editorial news pages, live multilingual RSS
feeds (English, Hindi, Telugu), AI News Verification API, official MCA project page,
and Admin Dashboard.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix

from config import (
    AUTHORIZED_SOURCES,
    CATEGORIES,
    CATEGORY_MAP,
    Config,
    LANGUAGES,
    PROJECT_INFO,
    REPUTABLE_DOMAINS,
    RSS_FEEDS,
)
from database import Database
from detector import FakeNewsDetector, _split_into_translation_chunks, extract_article_from_url, translate_text
from rss_service import RSSService
from text_processor import detect_language, inspect_preprocessing_pipeline
import requests as http_requests

IST = timezone(timedelta(hours=5, minutes=30))


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    app = Flask(__name__)
    app.config.from_object(Config)

    if Config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    db = Database(Config.DB_PATH, database_url=Config.DATABASE_URL)
    rss = RSSService(db)
    detector = FakeNewsDetector(Config.MODEL_PATH, Config.METRICS_PATH, db=db)

    # Store references for tests/extensions
    app.extensions["db"] = db
    app.extensions["rss"] = rss
    app.extensions["detector"] = detector

    def get_public_base_url() -> str:
        if Config.SITE_URL:
            return Config.SITE_URL.rstrip("/")
        return request.url_root.rstrip("/")

    # ---------------- Helpers & Context ----------------

    def current_lang() -> str:
        q_lang = request.args.get("lang", "").strip().lower()
        if q_lang in LANGUAGES:
            session["lang"] = q_lang
            return q_lang
        sess_lang = session.get("lang", "en")
        return sess_lang if sess_lang in LANGUAGES else "en"

    def admin_required(view_fn):
        @wraps(view_fn)
        def wrapped(*args, **kwargs):
            if not session.get("admin_user"):
                if request.path.startswith("/api/"):
                    return jsonify({"ok": False, "error": "Admin authentication required."}), 401
                return redirect(url_for("admin_login", next=request.path))
            return view_fn(*args, **kwargs)
        return wrapped

    @app.after_request
    def apply_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.context_processor
    def inject_globals():
        lang = current_lang()
        now_ist = datetime.now(IST)
        # Interleave live headlines from ALL 4 authorized sources (English, Hindi, Telugu)
        # so the Breaking News ticker always scrolls EN + HI + TE together (never just one language!)
        def _clean_ticker_items(items):
            return [a for a in items if a.get("title") and len(a["title"].strip(" .-|")) >= 8]

        en_items = _clean_ticker_items(db.get_articles(language="en", limit=8))
        hi_items = _clean_ticker_items(db.get_articles(language="hi", limit=8))
        te_all = _clean_ticker_items(db.get_articles(language="te", limit=24))
        sakshi_items = [a for a in te_all if "sakshi" in (a.get("feed_id") or "")]
        tv9_items = [a for a in te_all if "tv9" in (a.get("feed_id") or "")]

        ticker_items = []
        for i in range(4):
            for bucket in (en_items, hi_items, sakshi_items, tv9_items):
                if i < len(bucket):
                    ticker_items.append(bucket[i])

        all_statuses = db.get_all_feed_statuses()
        health = {
            "total": len(all_statuses),
            "online": sum(1 for s in all_statuses if s["status"] == "online" and s["enabled"]),
            "offline": sum(1 for s in all_statuses if s["status"] == "offline" and s["enabled"]),
            "pending": sum(1 for s in all_statuses if s["status"] == "pending" and s["enabled"]),
            "any_online": any(s["status"] == "online" and s["enabled"] for s in all_statuses),
            "feeds": all_statuses,
        }
        return {
            "project": PROJECT_INFO,
            "authorized_sources": AUTHORIZED_SOURCES,
            "categories": CATEGORIES,
            "category_map": CATEGORY_MAP,
            "languages": LANGUAGES,
            "current_lang": lang,
            "current_date_ist": now_ist.strftime("%A, %d %B %Y"),
            "current_time_ist": now_ist.strftime("%I:%M %p IST"),
            "ticker_items": ticker_items,
            "feed_health": health,
            "model_loaded": detector.is_model_loaded,
            "model_meta": detector.model_meta,
            "is_admin": bool(session.get("admin_user")),
            "admin_user": session.get("admin_user", ""),
            "db_backend": db.backend_name,
            "site_url": get_public_base_url(),
            "canonical_url": f"{get_public_base_url()}{request.path}",
        }

    # ---------------- Public News Pages ----------------

    @app.route("/")
    def index():
        lang = current_lang()
        data = rss.get_homepage_data(language=lang, auto_refresh=True)
        metrics = detector.load_metrics()
        return render_template("index.html", data=data, metrics=metrics)

    @app.route("/set-language/<lang_code>")
    def set_language(lang_code: str):
        if lang_code in LANGUAGES:
            session["lang"] = lang_code
        next_url = request.args.get("next") or request.referrer or url_for("index")
        # Prevent open redirects
        if not next_url.startswith("/") or next_url.startswith("//"):
            next_url = url_for("index")
        return redirect(next_url)

    @app.route("/category/<slug>")
    def category_page(slug: str):
        lang = current_lang()
        if slug not in CATEGORY_MAP and slug not in ("latest", "trending"):
            return render_template("category.html", slug=slug, cat_meta=None, articles=[], error="Category not found."), 404

        rss.refresh_language(language=lang, force=False)
        if slug in ("latest", "trending"):
            articles = db.get_articles(language=lang, limit=36)
            cat_meta = {
                "slug": slug,
                "label": "Latest News" if slug == "latest" else "Trending News",
                "label_hi": "ताज़ा समाचार" if slug == "latest" else "ट्रेंडिंग समाचार",
                "label_te": "తాజా వార్తలు" if slug == "latest" else "ట్రెండింగ్ వార్తలు",
                "color": "#1a56db",
            }
        else:
            cat_meta = CATEGORY_MAP[slug]
            articles = db.get_articles(language=lang, category=slug, limit=36)

        health = rss.get_language_health_summary(lang)
        cat_feeds = [f for f in health["feeds"] if slug in ("latest", "trending") or f["category"] == slug]
        return render_template(
            "category.html",
            slug=slug,
            cat_meta=cat_meta,
            articles=articles,
            cat_feeds=cat_feeds,
            error=None,
        )

    @app.route("/article/<article_id>")
    def article_detail(article_id: str):
        article = db.get_article_by_id(article_id)
        if not article:
            return render_template("article.html", article=None, related=[]), 404
        related = [
            a for a in db.get_articles(language=article["language"], category=article["category"], limit=7)
            if a["id"] != article["id"]
        ][:6]
        return render_template("article.html", article=article, related=related)

    @app.route("/search")
    def search_page():
        lang = current_lang()
        query = request.args.get("q", "").strip()
        filter_cat = request.args.get("category", "").strip().lower()
        results = []
        if query:
            rss.refresh_language(language=lang, force=False)
            results = db.get_articles(
                language=lang,
                category=filter_cat if filter_cat in CATEGORY_MAP else "",
                limit=40,
                query=query,
            )
        return render_template("search.html", query=query, filter_cat=filter_cat, results=results)

    @app.route("/verify")
    def verify_page():
        prefill_url = request.args.get("url", "").strip()
        prefill_title = request.args.get("title", "").strip()
        prefill_text = request.args.get("text", "").strip()
        recent_checks = db.get_verification_logs(limit=8)
        return render_template(
            "verify.html",
            prefill_url=prefill_url,
            prefill_title=prefill_title,
            prefill_text=prefill_text,
            recent_checks=recent_checks,
        )

    @app.route("/sources")
    def sources_page():
        lang = current_lang()
        filter_lang = request.args.get("edition", "all").strip().lower()
        statuses = db.get_all_feed_statuses()
        homepage_map = {f["id"]: f.get("homepage", "") for f in RSS_FEEDS}
        enriched_feeds = []
        for row in statuses:
            item = dict(row)
            item["homepage"] = homepage_map.get(row["feed_id"], "")
            if filter_lang in LANGUAGES and item["language"] != filter_lang:
                continue
            enriched_feeds.append(item)

        summary = {
            "total": len(statuses),
            "online": sum(1 for f in statuses if f["status"] == "online"),
            "offline": sum(1 for f in statuses if f["status"] == "offline"),
            "pending": sum(1 for f in statuses if f["status"] == "pending"),
            "cached_articles": db.get_cached_article_count(),
        }
        fact_checkers = [
            {"name": "PIB Fact Check", "region": "Government of India", "url": "https://factcheck.pib.gov.in/", "desc": "Official Press Information Bureau unit verifying Union Government announcements and schemes."},
            {"name": "Alt News", "region": "India (IFCN Signatory)", "url": "https://www.altnews.in/", "desc": "Independent Indian fact-checking newsroom analyzing viral posts, videos, and claims."},
            {"name": "BOOM Live", "region": "India (EN / HI / BN)", "url": "https://www.boomlive.in/", "desc": "IFCN-certified verification organization debunking social media misinformation."},
            {"name": "Vishvas News", "region": "India (Multilingual)", "url": "https://www.vishvasnews.com/", "desc": "Fact-checking desk covering Hindi, Telugu, English, and regional Indian languages."},
            {"name": "FactChecker.in", "region": "India", "url": "https://www.factchecker.in/", "desc": "Data-driven verification of public statements, policy claims, and statistics."},
            {"name": "Google Fact Check Explorer", "region": "Global & India", "url": "https://toolbox.google.com/factcheck/explorer", "desc": "Unified search across published independent IFCN-verified fact checks."},
            {"name": "Reuters Fact Check", "region": "International", "url": "https://www.reuters.com/fact-check/", "desc": "Global wire-service verification desk for international news and viral media."},
            {"name": "Snopes", "region": "International", "url": "https://www.snopes.com/", "desc": "Independent reference newsroom investigating online claims and urban legends."},
        ]
        trusted_domains = sorted(REPUTABLE_DOMAINS.items(), key=lambda x: x[1])
        return render_template(
            "sources.html",
            feeds=enriched_feeds,
            summary=summary,
            filter_lang=filter_lang,
            fact_checkers=fact_checkers,
            trusted_domains=trusted_domains,
            portal_lang=lang,
        )

    @app.route("/statistics")
    def statistics_page():
        stats = db.get_verification_stats()
        metrics = detector.load_metrics()
        statuses = db.get_all_feed_statuses()
        cached_count = db.get_cached_article_count()
        recent_checks = db.get_verification_logs(limit=10)

        lang_counts = {
            "en": stats["by_language"].get("en", 0),
            "hi": stats["by_language"].get("hi", 0),
            "te": stats["by_language"].get("te", 0),
        }
        category_counts = []
        active_lang = current_lang()
        for cat in CATEGORIES:
            items = db.get_articles(language=active_lang, category=cat["slug"], limit=200)
            category_counts.append({"label": cat["label"], "slug": cat["slug"], "count": len(items), "color": cat["color"]})

        feed_summary = {
            "total": len(statuses),
            "online": sum(1 for f in statuses if f["status"] == "online"),
            "offline": sum(1 for f in statuses if f["status"] == "offline"),
            "pending": sum(1 for f in statuses if f["status"] == "pending"),
        }
        return render_template(
            "statistics.html",
            stats=stats,
            lang_counts=lang_counts,
            category_counts=category_counts,
            feed_summary=feed_summary,
            cached_count=cached_count,
            metrics=metrics,
            recent_checks=recent_checks,
        )

    @app.route("/project")
    def project_page():
        metrics = detector.load_metrics()
        sample_nlp = inspect_preprocessing_pipeline(
            "According to the Reserve Bank of India (RBI), digital payment volumes recorded steady growth "
            "across urban and semi-urban centres during the fiscal year. More details: https://rbi.org.in",
            language="en",
        )
        return render_template("project.html", metrics=metrics, sample_nlp=sample_nlp)

    # ---------------- Admin Auth & Dashboard ----------------

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if session.get("admin_user"):
            return redirect(url_for("admin_dashboard"))
        error = None
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = db.authenticate_admin(username, password)
            if user:
                session["admin_user"] = user["username"]
                next_url = request.args.get("next") or url_for("admin_dashboard")
                if not next_url.startswith("/") or next_url.startswith("//"):
                    next_url = url_for("admin_dashboard")
                return redirect(next_url)
            error = "Invalid username or password."
        return render_template("admin_login.html", error=error)

    @app.route("/admin/logout", methods=["POST", "GET"])
    def admin_logout():
        session.pop("admin_user", None)
        return redirect(url_for("index"))

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        stats = db.get_verification_stats()
        logs = db.get_verification_logs(limit=60)
        feeds = db.get_all_feed_statuses()
        metrics = detector.load_metrics()
        cached_count = db.get_cached_article_count()
        using_default_pw = db.is_using_default_password(session["admin_user"])
        feed_summary = {
            "total": len(feeds),
            "online": sum(1 for f in feeds if f["status"] == "online"),
            "offline": sum(1 for f in feeds if f["status"] == "offline"),
            "pending": sum(1 for f in feeds if f["status"] == "pending"),
            "enabled": sum(1 for f in feeds if f["enabled"]),
        }
        return render_template(
            "admin_dashboard.html",
            stats=stats,
            logs=logs,
            feeds=feeds,
            feed_summary=feed_summary,
            metrics=metrics,
            cached_count=cached_count,
            using_default_pw=using_default_pw,
        )

    @app.route("/admin/export-logs")
    @admin_required
    def admin_export_logs():
        logs = db.get_verification_logs(limit=5000)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "ID", "Timestamp (UTC)", "Input Type", "Language", "Verdict",
            "Confidence (%)", "Real Probability (%)", "Title", "Source URL",
            "Suspicious Claims", "Word Count", "Analysis Mode",
        ])
        for row in logs:
            writer.writerow([
                row["id"], row["created_at"], row["input_type"], row["language"],
                row["verdict"], row["confidence"], row["real_probability"],
                row["title"], row["source_url"], row["suspicious_count"],
                row["word_count"], row["analysis_mode"],
            ])
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=verification_logs.csv"},
        )

    @app.route("/admin/backup-json")
    @admin_required
    def admin_backup_json():
        snapshot = db.export_backup_data()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        return Response(
            json.dumps(snapshot, indent=2, ensure_ascii=False),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment; filename=the_bharat_backup_{stamp}.json"},
        )

    # ---------------- Hosting Health & SEO Routes ----------------

    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="img/logo-mark.svg"), code=302)

    @app.route("/healthz")
    def healthz():
        db_ok = db.ping()
        payload = {
            "status": "ok" if db_ok else "degraded",
            "database": db.backend_name,
            "database_ok": db_ok,
            "ml_model_loaded": detector.is_model_loaded,
            "cached_articles": db.get_cached_article_count() if db_ok else 0,
        }
        return jsonify(payload), (200 if db_ok else 503)

    @app.route("/robots.txt")
    def robots_txt():
        base = get_public_base_url()
        body = (
            "User-agent: *\n"
            "Allow: /\n"
            "Disallow: /admin\n"
            "Disallow: /admin/\n"
            "Disallow: /api/\n"
            "Disallow: /healthz\n\n"
            f"Sitemap: {base}/sitemap.xml\n"
        )
        return Response(body, mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap_xml():
        base = get_public_base_url()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        urls = [
            ("/", "hourly", "1.0"),
            ("/verify", "daily", "0.9"),
            ("/sources", "daily", "0.8"),
            ("/statistics", "daily", "0.8"),
            ("/project", "monthly", "0.7"),
            ("/category/latest", "hourly", "0.8"),
            ("/category/trending", "hourly", "0.8"),
        ]
        for cat in CATEGORIES:
            urls.append((f"/category/{cat['slug']}", "hourly", "0.8"))

        xml_lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        ]
        for path, freq, prio in urls:
            xml_lines.append("  <url>")
            xml_lines.append(f"    <loc>{base}{path}</loc>")
            xml_lines.append(f"    <lastmod>{today}</lastmod>")
            xml_lines.append(f"    <changefreq>{freq}</changefreq>")
            xml_lines.append(f"    <priority>{prio}</priority>")
            xml_lines.append("  </url>")
        xml_lines.append("</urlset>")
        return Response("\n".join(xml_lines), mimetype="application/xml")

    # ---------------- JSON API Endpoints ----------------

    @app.route("/api/verify", methods=["POST"])
    def api_verify():
        payload = request.get_json(silent=True) or {}
        mode = (payload.get("mode") or "text").strip().lower()
        text = (payload.get("text") or "").strip()
        title = (payload.get("title") or "").strip()
        url = (payload.get("url") or "").strip()
        language = (payload.get("language") or current_lang()).strip().lower()

        if mode == "url" and not url:
            return jsonify({"ok": False, "error": "Please enter a news article URL."}), 400
        if mode != "url" and len(text) < 20 and len(title) < 20:
            return jsonify({"ok": False, "error": "Please paste at least 20 characters of news article text."}), 400

        result = detector.analyze(
            text="" if mode == "url" else text,
            title=title,
            url=url if mode == "url" else "",
            language=language,
        )
        if not result.get("ok"):
            return jsonify(result), 400

        try:
            log_id = db.log_verification("url" if mode == "url" else "text", result)
            result["log_id"] = log_id
        except Exception:
            pass

        return jsonify(result)

    @app.route("/api/translate", methods=["POST"])
    def api_translate():
        payload = request.get_json(silent=True) or {}
        text = (payload.get("text") or "").strip()
        target_lang = (payload.get("target_lang") or "en").strip().lower()
        source_lang = (payload.get("source_lang") or "auto").strip().lower()
        if not text:
            return jsonify({"ok": False, "error": "Nothing to translate."}), 400
        if target_lang not in ("en", "hi", "te"):
            return jsonify({"ok": False, "error": "Unsupported target language. Choose en, hi, or te."}), 400
        res = translate_text(text, target_lang=target_lang, source_lang=source_lang)
        return jsonify(res), (200 if res.get("ok") else 503)

    @app.route("/api/tts", methods=["POST"])
    def api_tts():
        """Generate real MP3 soft female voice audio for English, Hindi, and Telugu."""
        payload = request.get_json(silent=True) or {}
        text = (payload.get("text") or "").strip()
        req_lang = (payload.get("lang") or "auto").strip().lower()
        if not text:
            return jsonify({"ok": False, "error": "No text provided for audio."}), 400

        # Auto-detect true script so Hindi/Telugu/English voice always matches the text
        detected = detect_language(text)
        tts_lang = detected if detected in ("hi", "te") else (req_lang if req_lang in ("en", "hi", "te") else "en")

        chunks = _split_into_translation_chunks(text[:3500], max_chars=170)[:20]
        if not chunks:
            return jsonify({"ok": False, "error": "No readable text found."}), 400

        mp3_parts = []
        try:
            for chunk in chunks:
                resp = http_requests.get(
                    "https://translate.googleapis.com/translate_tts",
                    params={"ie": "UTF-8", "tl": tts_lang, "client": "tw-ob", "q": chunk},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=10,
                )
                if not resp.ok or not resp.content:
                    return jsonify({"ok": False, "error": "Audio synthesis failed."}), 503
                mp3_parts.append(resp.content)
        except Exception:
            return jsonify({"ok": False, "error": "Could not reach audio synthesis service right now."}), 503

        return Response(b"".join(mp3_parts), mimetype="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.route("/api/extract-url", methods=["POST"])
    def api_extract_url():
        payload = request.get_json(silent=True) or {}
        url = payload.get("url", "")
        res = extract_article_from_url(url)
        return jsonify(res), (200 if res.get("ok") else 400)

    @app.route("/api/preprocess", methods=["POST"])
    def api_preprocess():
        payload = request.get_json(silent=True) or {}
        text = (payload.get("text") or "").strip()
        language = (payload.get("language") or "auto").strip().lower()
        if not text:
            return jsonify({"ok": False, "error": "Please enter text to inspect."}), 400
        info = inspect_preprocessing_pipeline(text[:8000], language=language)
        return jsonify({"ok": True, **info})

    @app.route("/api/news/refresh", methods=["POST"])
    def api_refresh_news():
        summary = rss.refresh_all_languages(force=True)
        return jsonify({"ok": True, **summary})

    @app.route("/api/metrics")
    def api_metrics():
        metrics = detector.load_metrics()
        if not metrics:
            return jsonify({
                "ok": False,
                "trained": False,
                "message": "No trained model metrics found yet. Run `python train_model.py --isot data/` to generate real evaluation metrics.",
            })
        return jsonify({"ok": True, "trained": True, "metrics": metrics})

    @app.route("/api/admin/feed/refresh", methods=["POST"])
    @admin_required
    def api_admin_feed_refresh():
        payload = request.get_json(silent=True) or {}
        feed_id = (payload.get("feed_id") or "").strip()
        if feed_id == "ALL":
            lang = (payload.get("language") or "").strip().lower()
            langs = [lang] if lang in LANGUAGES else list(LANGUAGES.keys())
            summaries = [rss.refresh_language(l, force=True) for l in langs]
            return jsonify({"ok": True, "summaries": summaries})
        res = rss.refresh_single_by_id(feed_id)
        if not res:
            return jsonify({"ok": False, "error": "Feed ID not found."}), 404
        return jsonify({"ok": True, "feed": res})

    @app.route("/api/admin/feed/toggle", methods=["POST"])
    @admin_required
    def api_admin_feed_toggle():
        payload = request.get_json(silent=True) or {}
        feed_id = (payload.get("feed_id") or "").strip()
        enabled = bool(payload.get("enabled", True))
        ok = db.set_feed_enabled(feed_id, enabled)
        return jsonify({"ok": ok, "feed_id": feed_id, "enabled": enabled})

    @app.route("/api/admin/logs/<int:log_id>", methods=["DELETE"])
    @admin_required
    def api_admin_delete_log(log_id: int):
        ok = db.delete_verification_log(log_id)
        return jsonify({"ok": ok})

    @app.route("/api/verify/clear-history", methods=["POST"])
    def api_verify_clear_history():
        deleted = db.clear_verification_logs()
        return jsonify({"ok": True, "deleted": deleted})

    @app.route("/api/admin/reload-model", methods=["POST"])
    @admin_required
    def api_admin_reload_model():
        loaded = detector.reload()
        return jsonify({
            "ok": True,
            "model_loaded": loaded,
            "model_meta": detector.model_meta,
        })

    @app.route("/api/admin/change-password", methods=["POST"])
    @admin_required
    def api_admin_change_password():
        payload = request.get_json(silent=True) or {}
        ok, msg = db.update_admin_password(
            session["admin_user"],
            payload.get("current_password", ""),
            payload.get("new_password", ""),
        )
        return jsonify({"ok": ok, "message": msg}), (200 if ok else 400)

    # ---------------- Error Handlers ----------------

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "API endpoint not found."}), 404
        return render_template(
            "error.html",
            code=404,
            heading="Page Not Found",
            message="The requested article or page could not be found. It may have moved or rotated out of the live cache.",
        ), 404

    @app.errorhandler(500)
    def internal_error(exc):
        app.logger.exception("Unhandled server error: %s", exc)
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "An internal server error occurred. Please try again later."}), 500
        return render_template(
            "error.html",
            code=500,
            heading="Temporary Server Error",
            message="Something went wrong while processing your request. Please refresh the page or return to the homepage.",
        ), 500

    return app


app = create_app()

if __name__ == "__main__":
    print("=" * 68)
    print(f"  {PROJECT_INFO['brand_name']} — {PROJECT_INFO['title']}")
    print(f"  Server: http://{Config.HOST}:{Config.PORT}")
    print(f"  Admin:  http://{Config.HOST}:{Config.PORT}/admin")
    print("=" * 68)
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)
