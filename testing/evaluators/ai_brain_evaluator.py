"""AI Brain evaluator: exact match, token F1, retrieval Top-K & MRR."""

from __future__ import annotations

import re


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9\u0C00-\u0C7F]+", s.lower()))


def exact_match(prediction: str, reference: str) -> bool:
    return _norm(prediction) == _norm(reference)


def token_f1(prediction: str, reference: str) -> float:
    p_toks = _norm(prediction).split()
    r_toks = _norm(reference).split()
    if not p_toks or not r_toks:
        return 0.0
    common = sum(min(p_toks.count(t), r_toks.count(t)) for t in set(p_toks))
    if common == 0:
        return 0.0
    prec = common / len(p_toks)
    rec = common / len(r_toks)
    return round(2 * prec * rec / (prec + rec), 4)


def retrieval_mrr(expected_ids: list[str], ranked_lists: list[list[str]]) -> float:
    if not expected_ids:
        return 0.0
    total = 0.0
    for exp, hits in zip(expected_ids, ranked_lists):
        if exp in hits:
            total += 1.0 / (hits.index(exp) + 1)
    return round(total / len(expected_ids), 4)
