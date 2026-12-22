"""NLP preprocessing, extractive summarization, key-point extraction, and suspicious-claim analysis.

Supports English, Hindi (Devanagari), and Telugu scripts without requiring external downloads.
"""

from __future__ import annotations

import html
import math
import re
from collections import Counter
from typing import Dict, List, Tuple

# Compact built-in stopwords so the system works offline without nltk_data downloads.
ENGLISH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by", "can", "could",
    "did", "do", "does", "doing", "down", "during", "each", "few", "for", "from", "further",
    "had", "has", "have", "having", "he", "her", "here", "hers", "herself", "him", "himself",
    "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself", "just", "me", "more",
    "most", "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or",
    "other", "our", "ours", "ourselves", "out", "over", "own", "same", "she", "should", "so",
    "some", "such", "than", "that", "the", "their", "theirs", "them", "themselves", "then",
    "there", "these", "they", "this", "those", "through", "to", "too", "under", "until", "up",
    "very", "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom",
    "why", "will", "with", "would", "you", "your", "yours", "yourself", "yourselves", "also",
    "said", "says", "say", "told", "new", "one", "two", "three", "may", "might", "much", "many",
    "even", "still", "back", "well", "first", "last", "after", "before", "about", "against",
    "between", "because", "both", "any", "all",
}

HINDI_STOPWORDS = {
    "और", "का", "के", "की", "को", "में", "से", "है", "हैं", "था", "थी", "थे", "पर", "ने",
    "यह", "वह", "ये", "वे", "इस", "उस", "जो", "तो", "ही", "भी", "या", "कि", "कर", "किया",
    "करने", "रहा", "रही", "रहे", "गया", "गई", "गये", "हो", "होता", "होती", "होते", "हुआ",
    "हुई", "हुए", "नहीं", "एक", "लिए", "साथ", "बाद", "पहले", "अब", "जब", "तब", "कहा",
    "कहना", "अपने", "अपनी", "अपना", "कुछ", "सभी", "कई", "तथा", "एवं", "द्वारा", "लिए",
}

TELUGU_STOPWORDS = {
    "మరియు", "ఈ", "ఆ", "ఒక", "ఉంది", "ఉన్నాయి", "ఉన్న", "కూడా", "నుండి", "కోసం", "తో",
    "లో", "పై", "కి", "కు", "గా", "అని", "ఆయన", "ఆమె", "వారు", "అతను", "ఇది", "అది",
    "కాని", "కానీ", "అయితే", "తర్వాత", "ముందు", "చేశారు", "చెప్పారు", "చేస్తున్న", "చేసిన",
    "ఉంటే", "కాదు", "లేదు", "ఎలా", "ఎందుకు", "ఎక్కడ", "ఎప్పుడు", "వల్ల", "ద్వారా", "ప్రకారం",
    "అన్ని", "కొన్ని", "చాలా", "మాత్రమే", "గురించి", "మీద", "కింద", "అని",
}

ALL_STOPWORDS = ENGLISH_STOPWORDS | HINDI_STOPWORDS | TELUGU_STOPWORDS

# Regex patterns for script detection and cleaning
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
EMAIL_RE = re.compile(r"\b[\w\.-]+@[\w\.-]+\.\w+\b")
MULTI_SPACE_RE = re.compile(r"\s+")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
# Keep ASCII letters, digits, Devanagari, Telugu, and spaces
CLEAN_TOKEN_RE = re.compile(r"[^\w\u0900-\u097F\u0C00-\u0C7F\s]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।॥])\s+|\n+")


def strip_html(text: str) -> str:
    """Safely remove HTML tags and decode entities."""
    if not text:
        return ""
    cleaned = HTML_TAG_RE.sub(" ", str(text))
    cleaned = html.unescape(cleaned)
    return MULTI_SPACE_RE.sub(" ", cleaned).strip()


def detect_language(text: str) -> str:
    """Detect whether text is primarily English ('en'), Hindi ('hi'), or Telugu ('te')."""
    if not text:
        return "en"
    dev_count = len(DEVANAGARI_RE.findall(text))
    tel_count = len(TELUGU_RE.findall(text))
    if tel_count > 5 and tel_count >= dev_count:
        return "te"
    if dev_count > 5 and dev_count > tel_count:
        return "hi"
    return "en"


def preprocess_text(text: str, language: str = "auto") -> str:
    """Clean and normalize text for TF-IDF / ML classification.

    Steps:
    1. Strip HTML tags and decode HTML entities
    2. Remove URLs and email addresses
    3. Lowercase ASCII characters (preserving Indic script characters)
    4. Remove punctuation and standalone digits
    5. Tokenize and drop stopwords and 1-character tokens
    """
    if not text:
        return ""

    raw = strip_html(text)
    raw = URL_RE.sub(" ", raw)
    raw = EMAIL_RE.sub(" ", raw)
    raw = raw.lower()
    raw = CLEAN_TOKEN_RE.sub(" ", raw)
    tokens = [tok for tok in raw.split() if len(tok) > 1 and not tok.isdigit()]

    if language == "auto":
        language = detect_language(text)

    if language == "hi":
        stopwords = HINDI_STOPWORDS | ENGLISH_STOPWORDS
    elif language == "te":
        stopwords = TELUGU_STOPWORDS | ENGLISH_STOPWORDS
    else:
        stopwords = ENGLISH_STOPWORDS

    filtered = [tok for tok in tokens if tok not in stopwords]
    return " ".join(filtered)


def inspect_preprocessing_pipeline(text: str, language: str = "auto") -> Dict:
    """Return step-by-step preprocessing details for the Admin Dashboard & /project demo."""
    original = str(text or "").strip()
    detected_lang = detect_language(original) if language == "auto" else language

    no_html = strip_html(original)
    no_urls = URL_RE.sub(" ", EMAIL_RE.sub(" ", no_html))
    lowercased = no_urls.lower()
    no_punct = MULTI_SPACE_RE.sub(" ", CLEAN_TOKEN_RE.sub(" ", lowercased)).strip()
    raw_tokens = [tok for tok in no_punct.split() if tok]

    stopwords = (
        HINDI_STOPWORDS | ENGLISH_STOPWORDS
        if detected_lang == "hi"
        else TELUGU_STOPWORDS | ENGLISH_STOPWORDS
        if detected_lang == "te"
        else ENGLISH_STOPWORDS
    )
    removed_stopwords = [tok for tok in raw_tokens if tok in stopwords]
    final_tokens = [tok for tok in raw_tokens if tok not in stopwords and len(tok) > 1 and not tok.isdigit()]

    return {
        "detected_language": detected_lang,
        "original_length": len(original),
        "word_count_original": len(original.split()),
        "word_count_final": len(final_tokens),
        "steps": [
            {"stage": "1. Raw Input", "output": original[:400]},
            {"stage": "2. HTML & Entity Stripping", "output": no_html[:400]},
            {"stage": "3. URL & Email Removal", "output": MULTI_SPACE_RE.sub(" ", no_urls).strip()[:400]},
            {"stage": "4. Lowercasing & Punctuation Cleaning", "output": no_punct[:400]},
            {
                "stage": "5. Tokenization & Stopword Filtering",
                "output": " ".join(final_tokens[:80]),
                "removed_count": len(removed_stopwords),
                "sample_removed": sorted(set(removed_stopwords))[:15],
            },
        ],
        "final_tokens": final_tokens[:60],
        "top_terms": [{"term": term, "count": cnt} for term, cnt in Counter(final_tokens).most_common(12)],
    }


def split_sentences(text: str) -> List[str]:
    """Split text into clean sentences across Latin, Devanagari, and Telugu punctuation."""
    cleaned = strip_html(text)
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(cleaned) if p and len(p.strip()) >= 18]
    return parts


def _score_sentences(sentences: List[str], language: str) -> List[Tuple[int, str, float]]:
    """Score sentences by TF-normalized content-word density and position."""
    if not sentences:
        return []

    doc_tokens = preprocess_text(" ".join(sentences), language=language).split()
    if not doc_tokens:
        return [(i, s, 1.0 if i == 0 else 0.5) for i, s in enumerate(sentences)]

    freqs = Counter(doc_tokens)
    max_freq = max(freqs.values()) or 1
    normalized = {k: v / max_freq for k, v in freqs.items()}

    scored = []
    for idx, sent in enumerate(sentences):
        toks = preprocess_text(sent, language=language).split()
        if not toks:
            continue
        tf_score = sum(normalized.get(t, 0.0) for t in toks) / math.sqrt(len(toks) + 1)
        # Mild lead-bias typical of inverted-pyramid journalism
        lead_bonus = 0.25 if idx == 0 else (0.12 if idx == 1 else 0.0)
        # Slight bonus for factual markers (numbers, dates, quotes, institutions)
        factual_bonus = 0.15 if re.search(r"\b\d{2,4}\b|%|crore|lakh|rs\.|₹|\$", sent, re.IGNORECASE) else 0.0
        # Penalize very long noisy fragments
        len_penalty = -0.15 if len(sent) > 360 else 0.0
        scored.append((idx, sent, tf_score + lead_bonus + factual_bonus + len_penalty))

    return scored


def summarize_article(text: str, language: str = "auto", max_sentences: int = 3) -> str:
    """Create a concise extractive summary using sentence scoring."""
    sentences = split_sentences(text)
    if not sentences:
        cleaned = strip_html(text)
        return cleaned[:320] + ("..." if len(cleaned) > 320 else "")
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    lang = detect_language(text) if language == "auto" else language
    scored = _score_sentences(sentences, lang)
    top = sorted(scored, key=lambda x: x[2], reverse=True)[:max_sentences]
    top_in_order = sorted(top, key=lambda x: x[0])
    return " ".join(item[1] for item in top_in_order)


def extract_key_points(text: str, language: str = "auto", max_points: int = 5) -> List[str]:
    """Extract the most informative standalone news points from the article."""
    sentences = split_sentences(text)
    if not sentences:
        cleaned = strip_html(text)
        return [cleaned[:220]] if cleaned else []

    lang = detect_language(text) if language == "auto" else language
    scored = _score_sentences(sentences, lang)
    ranked = sorted(scored, key=lambda x: x[2], reverse=True)

    points = []
    seen_prefixes = set()
    for _, sent, _ in ranked:
        sig = sent[:45].lower()
        if sig in seen_prefixes:
            continue
        seen_prefixes.add(sig)
        trimmed = sent.strip()
        if len(trimmed) > 220:
            trimmed = trimmed[:217].rsplit(" ", 1)[0] + "..."
        points.append(trimmed)
        if len(points) >= max_points:
            break
    return points


def extract_search_keywords(text: str, language: str = "auto", max_words: int = 6) -> str:
    """Extract top keywords to construct accurate fact-checking search links."""
    cleaned = preprocess_text(text, language=language)
    tokens = [t for t in cleaned.split() if len(t) > 2]
    if not tokens:
        return strip_html(text)[:60]
    counts = Counter(tokens)
    return " ".join(term for term, _ in counts.most_common(max_words))


# Linguistic red-flag rules for transparent suspicious-claim detection (EN / HI / TE)
SENSATIONAL_PHRASES = [
    (re.compile(r"\b(shocking|unbelievable|mind[- ]?blowing|miracle cure|secret they don't want|mainstream media won't|exposed!|100% proven|guaranteed cure|overnight miracle)\b", re.I),
     "Sensational / clickbait wording commonly used in misinformation"),
    (re.compile(r"\b(share before it(?:'s| is) deleted|forward to everyone|forward to \d+|whatsapp forward|must share|send to \d+ groups|viral message)\b", re.I),
     "Viral forwarding / urgency pressure cue typical of unverified social-media hoaxes"),
    (re.compile(r"\b(breaking!!+|urgent!!+|alert!!+|red alert|warning to all citizens|government secretly)\b", re.I),
     "Urgency / alarmist framing without standard editorial attribution"),
    (re.compile(r"\b(free \w+ for all|giving away rs\.?\s*\d+|rs\.?\s*\d+\s*(?:lakh|crore)\s*free|claim your free|click the link below|register now to get)\b", re.I),
     "Potential scam / fraudulent freebie or phishing claim"),
    (re.compile(r"\b(doctors hate|big pharma|illuminati|deep state|secret chip|5g causes|microchip in vaccine|flat earth)\b", re.I),
     "Common conspiracy-theory phrasing requiring independent verification"),
    (re.compile(r"(आश्चर्यजनक|चमत्कारी इलाज|तुरंत शेयर|वायरल मैसेज|डिलीट होने से पहले|सरकार ने चुपचाप|मुफ्त में मिलेगा|सभी को भेजें|खतरा है तुरंत)", re.I),
     "Sensational or viral-forward phrasing detected in Hindi text"),
    (re.compile(r"(అద్భుతమైన నివారణ|తక్షణమే షేర్|వైరల్ మెసేజ్|డిలీట్ కాకముందే|ఉచితంగా ఇస్తోంది|అందరికీ పంపండి|రహస్య కుట్ర|నమ్మలేని నిజం)", re.I),
     "Sensational or viral-forward phrasing detected in Telugu text"),
]

# English patterns use \b word boundaries; Indic (Devanagari/Telugu) patterns omit \b
# because Python regex treats Indic combining vowel signs/matras as non-\w characters.
ATTRIBUTION_RE = re.compile(
    r"\b(?:according to|said in a statement|spokesperson|ministry of|officials said|press release|"
    r"pti|ani|reuters|afp|supreme court|reserve bank|rbi|isro|who|police said|reported by|"
    r"confirmed by|government data|parliament|lok sabha|rajya sabha)\b"
    r"|(?:के अनुसार|ने बताया|मंत्रालय|अधिकारियों ने कहा|अधिकारी|प्रवक्ता|सरकार ने|रिपोर्ट के मुताबिक|जारी बयान)"
    r"|(?:ప్రకారం|తెలిపారు|మంత్రిత్వ శాఖ|అధికారులు చెప్పారు|అధికారుల|ప్రతినిధి|ప్రభుత్వ|వెల్లడించారు|నివేదిక)",
    re.I,
)


def extract_suspicious_claims(text: str) -> List[Dict]:
    """Identify specific sentences/phrases that warrant careful fact-checking."""
    claims: List[Dict] = []
    sentences = split_sentences(text)
    if not sentences and text.strip():
        sentences = [text.strip()]

    for sent in sentences:
        reasons = []
        severity = "low"

        for pattern, explanation in SENSATIONAL_PHRASES:
            if pattern.search(sent):
                reasons.append(explanation)
                severity = "high"

        # Excessive uppercase words (English only)
        words = [w for w in sent.split() if len(w) >= 4 and w.isascii() and w.isalpha()]
        if len(words) >= 5:
            caps_ratio = sum(1 for w in words if w.isupper()) / len(words)
            if caps_ratio >= 0.45:
                reasons.append("Heavy ALL-CAPS emphasis rarely used in standard newsroom style")
                severity = "medium" if severity == "low" else severity

        # Excessive exclamation marks
        if sent.count("!") >= 2 or "??" in sent or "!!" in sent:
            reasons.append("Repeated exclamation/question punctuation indicates emotional framing")
            severity = "medium" if severity == "low" else severity

        # Strong quantitative/medical/policy claim without attribution
        has_big_claim = bool(re.search(
            r"\b(100%|always|never|banned|cancelled|declared dead|cured|poisonous|toxic|₹\s*\d+|rs\.?\s*\d+|\d+\s*(?:crore|lakh|million|billion)|free\s+\w+)\b",
            sent, re.I
        ))
        if has_big_claim and not ATTRIBUTION_RE.search(sent):
            reasons.append("Contains a bold quantitative, policy, or health claim with no named source in this sentence")
            if severity == "low":
                severity = "medium"

        if reasons:
            claims.append({
                "sentence": sent[:260] + ("..." if len(sent) > 260 else ""),
                "severity": severity,
                "reason": "; ".join(dict.fromkeys(reasons)),
            })

    # Prioritize highest severity first and keep output readable
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    claims.sort(key=lambda c: severity_rank.get(c["severity"], 2))
    return claims[:6]
