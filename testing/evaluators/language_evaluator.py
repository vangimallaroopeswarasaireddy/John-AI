"""Telugu-English language evaluator: char n-gram chrF-like score and script accuracy."""

from __future__ import annotations


def _char_ngrams(text: str, n: int) -> dict[str, int]:
    t = text.replace(" ", "")
    out: dict[str, int] = {}
    for i in range(max(0, len(t) - n + 1)):
        g = t[i : i + n]
        out[g] = out.get(g, 0) + 1
    return out


def chrf_score(prediction: str, reference: str, max_n: int = 4) -> float:
    """Lightweight pure-Python chrF (F1 average across character 1..4-grams)."""
    if not prediction.strip() or not reference.strip():
        return 0.0
    f1_scores: list[float] = []
    for n in range(1, max_n + 1):
        pg = _char_ngrams(prediction, n)
        rg = _char_ngrams(reference, n)
        if not pg or not rg:
            continue
        overlap = sum(min(pg.get(k, 0), rg[k]) for k in rg)
        prec = overlap / sum(pg.values())
        rec = overlap / sum(rg.values())
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1_scores.append(f1)
    return round(sum(f1_scores) / len(f1_scores), 4) if f1_scores else 0.0
