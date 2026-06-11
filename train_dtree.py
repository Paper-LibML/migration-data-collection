#!/usr/bin/env python3
"""
train_dtree.py — Train a Decision Tree on ML-format scheduler traces.

Reads the .ml.csv output produced by next_task.py, trains a
DecisionTreeClassifier, evaluates it, and exports the model via
quantizer.py to a C header ready for the kernel module.

Usage:
    python3 train_dtree.py --trace out.ml.csv [options]

    # Also export to C header (requires quantizer.py in sibling dir):
    python3 train_dtree.py --trace out.ml.csv --export ../linux-for-tests/tools/sched-ml/model/model_weights.h
"""

import argparse
import os
import pickle
import sys

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report


# ── Feature vector constants — must match dtree.h ──────────────────────────
HDR_SLOTS   = 20
TASK_FIELDS = 3   # pid, vruntime, deadline


def load_trace(path: str) -> tuple[pd.DataFrame, pd.Series]:
    df = pd.read_csv(path, low_memory=False)

    # Drop rows with no label (label=NaN means the chosen task wasn't found)
    df = df.dropna(subset=["label"])
    df["label"] = df["label"].astype(int)

    # Drop rows where label is out of plausible range (data integrity check)
    # Maximum valid label = TARGET - 1 = 79; but we only care that it's >= 0
    df = df[df["label"] >= 0]

    # Drop the label column from features
    y = df["label"]
    X = df.drop(columns=["label"])

    print(f"Loaded {len(df)} rows, {X.shape[1]} features")
    print(f"Label distribution (top 10):\n{y.value_counts().head(10)}")
    print(f"Unique labels: {y.nunique()}")

    return X, y


def train(X_train, y_train, max_depth: int, min_samples_leaf: int, seed: int):
    clf = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=seed,
        class_weight="balanced",   # handles imbalanced label distributions
    )
    clf.fit(X_train, y_train)
    return clf


def evaluate(clf, X_test, y_test, top_k: int = 5):
    y_pred = clf.predict(X_test)
    acc    = accuracy_score(y_test, y_pred)
    print(f"\nTop-1 accuracy: {acc*100:.2f}%")

    # Top-k accuracy
    proba = clf.predict_proba(X_test)
    k = min(top_k, proba.shape[1])
    topk_hits = sum(
        1 for i, true in enumerate(y_test)
        if true in np.argsort(proba[i])[-k:]
    )
    topk_acc = topk_hits / len(y_test)
    print(f"Top-{k} accuracy: {topk_acc*100:.2f}%")

    # Per-class report for the 10 most common labels
    top_labels = list(pd.Series(y_test).value_counts().head(10).index)
    print(f"\nPer-class report (top {len(top_labels)} labels):")
    print(classification_report(y_test, y_pred, labels=top_labels, zero_division=0))

    return acc


def show_tree_text(clf, feature_names, max_depth: int = 3):
    """Print a human-readable summary of the top levels of the tree."""
    print(f"\nTree structure (top {max_depth} levels):")
    print(export_text(clf, feature_names=feature_names, max_depth=max_depth))


def export_model(clf, output_path: str):
    """Pickle the model and call quantizer.py to generate the C header."""
    pkl_path = output_path.replace(".h", ".pkl")
    with open(pkl_path, "wb") as f:
        pickle.dump(clf, f)
    print(f"Model saved to: {pkl_path}")

    # Call quantizer.py
    quantizer = os.path.join(
        os.path.dirname(__file__),
        "../linux-for-tests/tools/sched-ml/quantizer/quantizer.py"
    )
    quantizer = os.path.normpath(quantizer)

    if not os.path.exists(quantizer):
        print(f"WARNING: quantizer not found at {quantizer}")
        print(f"Run manually: python3 quantizer.py --model {pkl_path} --output {output_path}")
        return

    import subprocess
    result = subprocess.run(
        [sys.executable, quantizer, "--model", pkl_path, "--output", output_path],
        capture_output=True, text=True
    )
    print(result.stdout)
    if result.returncode != 0:
        print("quantizer stderr:", result.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trace",            required=True,  help="ML-format CSV from next_task.py (*.ml.csv)")
    parser.add_argument("--max-depth",        type=int, default=8,   help="Max tree depth (default: 8)")
    parser.add_argument("--min-samples-leaf", type=int, default=5,   help="Min samples per leaf (default: 5)")
    parser.add_argument("--test-size",        type=float, default=0.2, help="Test split fraction (default: 0.2)")
    parser.add_argument("--seed",             type=int, default=42,  help="Random seed (default: 42)")
    parser.add_argument("--export",           default=None,
                        help="Path for generated C header (e.g. .../model_weights.h)")
    args = parser.parse_args()

    # ── Load ────────────────────────────────────────────────────────────────
    X, y = load_trace(args.trace)
    feature_names = list(X.columns)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=args.seed,
        stratify=y if y.nunique() > 1 else None
    )
    print(f"Train: {len(X_train)} rows | Test: {len(X_test)} rows")

    # ── Train ────────────────────────────────────────────────────────────────
    clf = train(X_train, y_train, args.max_depth, args.min_samples_leaf, args.seed)
    print(f"\nTree: {clf.get_depth()} levels, {clf.tree_.node_count} nodes")

    # ── Evaluate ─────────────────────────────────────────────────────────────
    evaluate(clf, X_test, y_test)

    # ── Inspect ──────────────────────────────────────────────────────────────
    show_tree_text(clf, feature_names, max_depth=3)

    # ── Export ───────────────────────────────────────────────────────────────
    if args.export:
        export_model(clf, args.export)
    else:
        print("\nTip: pass --export path/to/model_weights.h to generate the C header.")


if __name__ == "__main__":
    main()
