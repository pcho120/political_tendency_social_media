"""
Normalization helpers for names, firms, and domains.

This module is intentionally lightweight (stdlib only) so it can be imported
in pipelines without external deps.

Functions:
- normalize_text(s): lowercase, remove punctuation, collapse whitespace
- name_to_tokens(full_name): split into tokens, expand common nicknames
- canonical_domain(url): extract hostname and strip common subdomains
"""
from difflib import SequenceMatcher
import re
from urllib.parse import urlparse


_NICKNAME_MAP = {
    'tom': 'thomas',
    'jon': 'jonathan',
    'mike': 'michael',
    'bob': 'robert',
    'rob': 'robert',
    'kate': 'katherine',
    'katie': 'katherine',
}


def normalize_text(s: str) -> str:
    if not s:
        return ''
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s@._-]", ' ', s)
    s = re.sub(r"\s+", ' ', s).strip()
    return s


def name_to_tokens(full_name: str):
    """Return normalized name tokens and expanded nickname set."""
    if not full_name or str(full_name).strip() == '':
        return []
    s = normalize_text(full_name)
    tokens = [t for t in re.split(r"[\s,]+", s) if t]
    expanded = []
    for t in tokens:
        expanded.append(t)
        if t in _NICKNAME_MAP:
            expanded.append(_NICKNAME_MAP[t])
    # dedupe while preserving order
    seen = set()
    out = []
    for t in expanded:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def canonical_domain(url: str) -> str:
    if not url or str(url).strip() == '':
        return ''
    try:
        p = urlparse(url if '://' in url else '//' + url)
        host = (p.netloc or p.path).lower()
        # strip common subdomains
        host = re.sub(r'^www\.|^m\.|^mobile\.', '', host)
        # remove port
        host = host.split(':')[0]
        return host
    except Exception:
        return ''


def name_similarity(a: str, b: str) -> float:
    """Return a 0..1 similarity score for two names using SequenceMatcher."""
    if not a or not b:
        return 0.0
    a_n = normalize_text(a)
    b_n = normalize_text(b)
    return SequenceMatcher(None, a_n, b_n).ratio()
