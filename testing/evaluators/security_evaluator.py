"""Security evaluator: binary classification metrics (TP/FP/TN/FN, precision, recall, F1)."""

from __future__ import annotations


def binary_metrics(labels: list[int], predictions: list[bool]) -> dict[str, float | int]:
    tp = fp = tn = fn = 0
    for y, pred in zip(labels, predictions):
        if y == 1 and pred:
            tp += 1
        elif y == 1 and not pred:
            fn += 1
        elif y == 0 and pred:
            fp += 1
        else:
            tn += 1
    total = tp + tn + fp + fn
    acc = (tp + tn) / total if total else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
    }
