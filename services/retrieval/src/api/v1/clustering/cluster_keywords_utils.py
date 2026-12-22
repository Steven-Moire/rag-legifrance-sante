"""Analyse textuelle des clusters : mots-clés c-TF-IDF et score de cohérence.

Fonctions pures (aucune dépendance ML, aucun accès disque), découpées de
cluster_utils.py le 2026-10-13 — qui reste leur seul importeur (R12).
"""

from __future__ import annotations

import math
import re

_STOPWORDS = {
    "les",
    "des",
    "une",
    "pour",
    "dans",
    "sur",
    "par",
    "avec",
    "est",
    "son",
    "ses",
    "aux",
    "qui",
    "que",
    "pas",
    "mais",
    "the",
    "and",
    "for",
    "with",
    "are",
    "this",
    "that",
}


def _tokenize(text: str) -> list[str]:
    """Tokenise un texte en tokens alpha ≥ 3 chars, en minuscules."""
    return [t.lower() for t in re.findall(r"[a-zA-ZÀ-ÿ]{3,}", text)]


def _cluster_tfidf(cluster_texts: list[str], all_cluster_texts: list[list[str]]) -> list[str]:
    """Retourne les top-5 mots discriminants (c-TF-IDF) pour un cluster.

    c-TF-IDF : TF calculé sur la concaténation du cluster,
    IDF = log(1 + N / df) où N = nb de clusters et df = nb de clusters contenant le mot.
    """
    n_clusters = len(all_cluster_texts)
    cluster_words = _tokenize(" ".join(cluster_texts))
    if not cluster_words:
        return []
    total = len(cluster_words)
    tf: dict[str, float] = {}
    for w in cluster_words:
        tf[w] = tf.get(w, 0) + 1 / total

    df: dict[str, int] = {}
    for cwords in all_cluster_texts:
        vocab = set(_tokenize(" ".join(cwords)))
        for w in vocab:
            df[w] = df.get(w, 0) + 1

    scores = {
        w: score * math.log(1 + n_clusters / (df.get(w, 1)))
        for w, score in tf.items()
        if w not in _STOPWORDS
    }
    top = sorted(scores, key=lambda w: -scores[w])[:5]
    return [w.upper() for w in top]


def _coherence_score(cluster_docs: list[str]) -> float:
    """Score de cohérence [0-1] basé sur la fréquence du mot le plus partagé entre doc_ids.

    Tokenise chaque doc_id (split sur non-alphanumérique) et retourne
    max_freq / n_docs — ex. 14/18 doc_ids contenant 'INVOICE' → 0.78.
    """
    if not cluster_docs:
        return 0.0
    word_counts: dict[str, int] = {}
    for doc_id in cluster_docs:
        for w in re.split(r"[^a-zA-ZÀ-ÿ]+", doc_id.upper()):
            if len(w) >= 3 and w.lower() not in _STOPWORDS:
                word_counts[w] = word_counts.get(w, 0) + 1
    if not word_counts:
        return 0.0
    return round(max(word_counts.values()) / len(cluster_docs), 3)
