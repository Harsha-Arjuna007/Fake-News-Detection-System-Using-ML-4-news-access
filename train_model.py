"""Real Machine Learning training & accuracy comparison pipeline.

Supports:
1. ISOT Fake and Real News Dataset (`data/Fake.csv` + `data/True.csv`).
2. Any unified CSV dataset with text (`text` / `content` / `article` / `title`) and label (`label` / `target` / `class`).
3. Outputs genuine evaluation metrics to `models/metrics.json` and the best pipeline to `models/best_model.joblib`.

Usage:
    python train_model.py --isot data/
    python train_model.py --csv data/news_dataset.csv
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
try:
    from sklearn.linear_model import PassiveAggressiveClassifier  # removed in scikit-learn 1.10+
except ImportError:
    PassiveAggressiveClassifier = None
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from config import Config
from text_processor import preprocess_text


def load_isot_dataset(data_dir: Path) -> Tuple[pd.DataFrame, str]:
    """Load Kaggle/ISOT Fake.csv and True.csv dataset."""
    fake_path = data_dir / "Fake.csv"
    true_path = data_dir / "True.csv"
    if not fake_path.exists() or not true_path.exists():
        raise FileNotFoundError(
            f"Expected Fake.csv and True.csv inside '{data_dir}'. "
            "See data/README.md for download instructions."
        )

    fake_df = pd.read_csv(fake_path)
    true_df = pd.read_csv(true_path)
    fake_df["label"] = 0  # FAKE
    true_df["label"] = 1  # REAL

    df = pd.concat([fake_df, true_df], ignore_index=True)
    title_col = df["title"].fillna("") if "title" in df.columns else ""
    text_col = df["text"].fillna("") if "text" in df.columns else ""
    df["combined_text"] = (title_col + " " + text_col).str.strip()
    df = df[df["combined_text"].str.len() > 20].drop_duplicates(subset=["combined_text"])
    return df[["combined_text", "label"]], "ISOT Fake & Real News Dataset"


def load_custom_csv(csv_path: Path) -> Tuple[pd.DataFrame, str]:
    """Load a single labeled CSV dataset."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {csv_path}")

    df = pd.read_csv(csv_path)
    lower_cols = {c.lower().strip(): c for c in df.columns}

    text_key = next((lower_cols[k] for k in ("text", "content", "article", "news", "body") if k in lower_cols), None)
    title_key = next((lower_cols[k] for k in ("title", "headline") if k in lower_cols), None)
    label_key = next((lower_cols[k] for k in ("label", "target", "class", "verdict", "is_real") if k in lower_cols), None)

    if not label_key or (not text_key and not title_key):
        raise ValueError(
            "CSV must contain a label column (label/target/class/verdict) and "
            "a text column (text/content/article/title)."
        )

    t_part = df[title_key].fillna("").astype(str) if title_key else ""
    b_part = df[text_key].fillna("").astype(str) if text_key else ""
    df["combined_text"] = (t_part + " " + b_part).str.strip() if (title_key and text_key) else (b_part if text_key else t_part)

    def map_label(val) -> int:
        s = str(val).strip().upper()
        if s in ("1", "REAL", "TRUE", "RELIABLE", "GENUINE"):
            return 1
        if s in ("0", "FAKE", "FALSE", "UNRELIABLE", "HOAX"):
            return 0
        return -1

    df["label"] = df[label_key].apply(map_label)
    df = df[(df["label"].isin([0, 1])) & (df["combined_text"].str.len() > 20)]
    df = df.drop_duplicates(subset=["combined_text"])
    return df[["combined_text", "label"]], csv_path.name


def build_candidate_models() -> Dict[str, Pipeline]:
    """Build five classical, interpretable NLP classification pipelines."""
    tfidf_params = dict(
        max_features=25000,
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=2,
    )

    # PassiveAggressiveClassifier was deprecated in scikit-learn 1.8 and removed in 1.10.
    # SGDClassifier(loss="hinge", penalty=None, learning_rate="pa1", eta0=C) is the official equivalent.
    if PassiveAggressiveClassifier is not None:
        pa_estimator = PassiveAggressiveClassifier(max_iter=1000, C=0.5, random_state=42)
    else:
        pa_estimator = SGDClassifier(
            loss="hinge",
            penalty=None,
            learning_rate="pa1",
            eta0=0.5,
            max_iter=1000,
            random_state=42,
        )

    return {
        "Logistic Regression": Pipeline([
            ("tfidf", TfidfVectorizer(**tfidf_params)),
            ("clf", LogisticRegression(max_iter=1000, C=2.0, class_weight="balanced", random_state=42)),
        ]),
        "Passive Aggressive Classifier": Pipeline([
            ("tfidf", TfidfVectorizer(**tfidf_params)),
            ("clf", CalibratedClassifierCV(pa_estimator, cv=3)),
        ]),
        "Linear SVM": Pipeline([
            ("tfidf", TfidfVectorizer(**tfidf_params)),
            ("clf", CalibratedClassifierCV(
                LinearSVC(C=1.0, class_weight="balanced", random_state=42),
                cv=3,
            )),
        ]),
        "Multinomial Naive Bayes": Pipeline([
            ("tfidf", TfidfVectorizer(**tfidf_params)),
            ("clf", MultinomialNB(alpha=0.25)),
        ]),
        "Random Forest": Pipeline([
            ("tfidf", TfidfVectorizer(max_features=8000, ngram_range=(1, 2), sublinear_tf=True, min_df=2)),
            ("clf", RandomForestClassifier(n_estimators=150, max_depth=35, n_jobs=-1, random_state=42)),
        ]),
    }


def train_and_evaluate(df: pd.DataFrame, dataset_name: str, max_samples: int = 0) -> Dict:
    """Preprocess, split, train all models, compare metrics, and save the best model."""
    if max_samples and len(df) > max_samples:
        df = df.sample(n=max_samples, random_state=42)

    if df["label"].nunique() < 2 or len(df) < 40:
        raise ValueError("Dataset must contain at least 40 rows with both REAL (1) and FAKE (0) labels.")

    print(f"[INFO] Preprocessing {len(df):,} articles from '{dataset_name}'...")
    X_clean = df["combined_text"].apply(lambda t: preprocess_text(t, language="en"))
    y = df["label"].astype(int).values

    X_train, X_test, y_train, y_test = train_test_split(
        X_clean, y, test_size=0.20, random_state=42, stratify=y
    )

    models = build_candidate_models()
    results = []
    best_name = None
    best_f1 = -1.0
    best_pipeline = None
    best_acc = 0.0

    for name, pipeline in models.items():
        print(f"[TRAIN] Fitting {name}...")
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)
        y_prob = pipeline.predict_proba(X_test)[:, 1] if hasattr(pipeline, "predict_proba") else None

        acc = float(accuracy_score(y_test, y_pred))
        prec = float(precision_score(y_test, y_pred, zero_division=0))
        rec = float(recall_score(y_test, y_pred, zero_division=0))
        f1 = float(f1_score(y_test, y_pred, zero_division=0))
        auc = float(roc_auc_score(y_test, y_prob)) if y_prob is not None else None
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1]).tolist()

        entry = {
            "name": name,
            "accuracy": round(acc * 100, 2),
            "precision": round(prec * 100, 2),
            "recall": round(rec * 100, 2),
            "f1_score": round(f1 * 100, 2),
            "roc_auc": round(auc * 100, 2) if auc is not None else None,
            "confusion_matrix": {
                "labels": ["FAKE (0)", "REAL (1)"],
                "matrix": cm,
                "tn": int(cm[0][0]),
                "fp": int(cm[0][1]),
                "fn": int(cm[1][0]),
                "tp": int(cm[1][1]),
            },
        }
        results.append(entry)
        print(f"        Accuracy: {entry['accuracy']:.2f}% | Precision: {entry['precision']:.2f}% | Recall: {entry['recall']:.2f}% | F1: {entry['f1_score']:.2f}%")

        if f1 > best_f1:
            best_f1 = f1
            best_acc = acc
            best_name = name
            best_pipeline = pipeline

    results.sort(key=lambda r: (r["f1_score"], r["accuracy"]), reverse=True)

    Config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    trained_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    bundle = {
        "pipeline": best_pipeline,
        "model_name": best_name,
        "trained_at": trained_at,
        "dataset_name": dataset_name,
        "sample_count": int(len(df)),
        "accuracy": round(best_acc * 100, 2),
        "f1_score": round(best_f1 * 100, 2),
        "multilingual": False,
        "is_demo_dataset": False,
    }
    joblib.dump(bundle, Config.MODEL_PATH)

    metrics = {
        "generated_at": trained_at,
        "dataset_name": dataset_name,
        "total_samples": int(len(df)),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "class_distribution": {
            "fake": int(np.sum(y == 0)),
            "real": int(np.sum(y == 1)),
        },
        "best_model": best_name,
        "models": results,
    }
    with open(Config.METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)

    print(f"\n[DONE] Saved best model ({best_name}, F1={best_f1*100:.2f}%) to {Config.MODEL_PATH}")
    print(f"[DONE] Saved real evaluation metrics to {Config.METRICS_PATH}")
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Train and compare Fake News Detection ML models.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--isot", type=str, help="Folder containing Kaggle/ISOT Fake.csv and True.csv")
    group.add_argument("--csv", type=str, help="Path to a single labeled CSV dataset")
    parser.add_argument("--max-samples", type=int, default=0, help="Optional cap on number of rows for faster runs (0 = all)")
    args = parser.parse_args()

    try:
        if args.isot:
            df, name = load_isot_dataset(Path(args.isot))
        else:
            df, name = load_custom_csv(Path(args.csv))
        train_and_evaluate(df, name, max_samples=args.max_samples)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
