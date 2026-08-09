"""X profile matching pipeline for attorneys.

Pipeline:
    Serper search → extract 3-5 candidates → Stage 1 scoring (snippet only)
    → if Top1 score >= 95 AND gap >= 10: accept directly (no X API)
    → elif gap >= 10: X API lookup Top1 only
    → else: X API lookup Top2-3
    → Stage 2 scoring (full bio) → Accept / Review / No Match

Usage:
    python match_profiles.py                  # all lawyers
    python match_profiles.py --sample 20      # first 20 lawyers (test)
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import unquote
from urllib.parse import urlparse
import os

import pandas as pd
import requests
import logging

try:
    from api_keys import SERPER_API_KEY, TWITTER_BEARER_TOKEN
except ImportError:
    print("ERROR: api_keys.py not found or missing SERPER_API_KEY / TWITTER_BEARER_TOKEN.",
          file=sys.stderr)
    sys.exit(1)

# ─── Paths ────────────────────────────────────────────────────────────────────
INPUT_PATH  = Path("attorney_list_split.xlsx")
OUTPUT_PATH = Path("attorney_profiles_matched.xlsx")

# ─── Constants ────────────────────────────────────────────────────────────────
SERPER_URL   = "https://google.serper.dev/search"
X_API_BASE   = "https://api.x.com/2"
SAVE_EVERY   = 50
X_BATCH_SIZE = 100
SERPER_CACHE_DIR = Path("serper_cache")
SERPER_CACHE = True
SERPER_REPLAY = False

# duplicate handle threshold
DUPLICATE_HANDLE_THRESHOLD = 3
HANDLE_COUNTS: dict = {}
DUPLICATE_HANDLES: set = set()
LAST_NAME_MISMATCH_PENALTY = 60
FIRST_NAME_MISMATCH_PENALTY = 20

# ─── Firm keyword mapping ─────────────────────────────────────────────────────
FIRM_KEYWORDS = {
    "Adams and Reese": "Adams Reese",
    "Akerman": "Akerman",
    "ArentFox Schiff": "ArentFox",
    "Arnold & Porter": "Arnold Porter",
    "Baker & Hostetler": "BakerHostetler",
    "Baker Botts": "Baker Botts",
    "Barnes & Thornburg": "Barnes Thornburg",
    "Blank Rome": "Blank Rome",
    "Boies Schiller": "Boies Schiller",
    "Bond Schoeneck": "Bond Schoeneck",
    "Bracewell": "Bracewell",
    "Buchalter": "Buchalter",
    "Buchanan Ingersoll": "Buchanan Ingersoll",
    "Burr & Forman": "Burr Forman",
    "Butler Snow": "Butler Snow",
    "Cahill": "Cahill",
    "Clark Hill": "Clark Hill",
    "Cole Schotz": "Cole Schotz",
    "Cooley": "Cooley",
    "Covington": "Covington",
    "Cozen O'Connor": "Cozen",
    "Crowell & Moring": "Crowell Moring",
    "Davis Polk": "Davis Polk",
    "Dechert": "Dechert",
    "Epstein Becker & Green": "Epstein Becker",
    "Fish": "Fish IP",
    "Fisher & Phillips": "Fisher Phillips",
    "Foley & Lardner": "Foley Lardner",
    "Foley Hoag": "Foley Hoag",
    "Fragomen": "Fragomen",
    "Freeman Mathis & Gary": "Freeman Mathis",
    "Frost Brown": "Frost Brown",
    "Gibson Dunn": "Gibson Dunn",
    "Goldberg Segalla": "Goldberg Segalla",
    "Goulston & Storrs": "Goulston",
    "Greenspoon Marder": "Greenspoon",
    "Gunderson Dettmer": "Gunderson",
    "Haynes and Boone": "Haynes Boone",
    "Hinshaw": "Hinshaw",
    "Hodgson Russ": "Hodgson Russ",
    "Hunton Andrews": "Hunton",
    "Husch Blackwell": "Husch Blackwell",
    "Jackson Lewis": "Jackson Lewis",
    "Jackson Walker": "Jackson Walker",
    "K&L Gates": "KL Gates",
    "King & Spalding": "King Spalding",
    "Knobbe Martens": "Knobbe",
    "Kobre & Kim": "Kobre Kim",
    "Kramer Levin": "Kramer Levin",
    "Latham": "Latham",
    "Lathrop GPM": "Lathrop",
    "Littler": "Littler",
    "Mayer Brown": "Mayer Brown",
    "McGuireWoods": "McGuireWoods",
    "Milbank": "Milbank",
    "Mintz Levin": "Mintz",
    "Munger Tolles": "Munger Tolles",
    "Nelson Mullins": "Nelson Mullins",
    "Nixon Peabody": "Nixon Peabody",
    "Norton Rose (verein)": "Norton Rose",
    "O'Melveny": "OMelveny",
    "Orrick": "Orrick",
    "Paul Hastings": "Paul Hastings",
    "Paul Weiss": "Paul Weiss",
    "Pillsbury": "Pillsbury",
    "Procopio Cory": "Procopio",
    "Proskauer": "Proskauer",
    "Quarles & Brady": "Quarles",
    "Quinn Emanuel": "Quinn Emanuel",
    "Reed Smith": "Reed Smith",
    "Rutan & Tucker": "Rutan Tucker",
    "Saul Ewing": "Saul Ewing",
    "Shumaker": "Shumaker",
    "Simpson Thacher": "Simpson Thacher",
    "Spencer Fane": "Spencer Fane",
    "Stoel Rives": "Stoel Rives",
    "Sullivan & Cromwell": "Sullivan Cromwell",
    "Susman Godfrey": "Susman",
    "Troutman Pepper": "Troutman",
    "Tucker Ellis": "Tucker Ellis",
    "Vinson & Elkins": "Vinson Elkins",
    "Williams & Connolly": "Williams Connolly",
    "Williams Mullen": "Williams Mullen",
    "Wilmer": "WilmerHale",
    "Winstead": "Winstead",
    "Winston & Strawn": "Winston Strawn",
}

# ─── Handle regex (same pattern as x_test.py) ─────────────────────────────────
_HANDLE_RE = re.compile(
    r"https?://(?:www\.|mobile\.)?(?:twitter|x)\.com/"
    r"(?!(?:search|intent|share|hashtag|i|home|explore|notifications|messages|"
    r"compose|settings|login|signup|about|tos|privacy|help)(?:[/?#]|$))"
    r"([A-Za-z0-9_]{1,15})(?:[/?#]|$)",
    re.IGNORECASE,
)


# ─── Custom exceptions ────────────────────────────────────────────────────────
class SerperQuotaError(Exception):
    pass


class SerperRateLimitError(Exception):
    pass


# ─── Firm keyword lookup ──────────────────────────────────────────────────────

def get_firm_keyword(firm: str) -> str:
    """Return normalized firm keyword for search queries.

    Tries exact match, then case-insensitive, then prefix match,
    then falls back to first significant token in the firm name.
    """
    # Exact match
    if firm in FIRM_KEYWORDS:
        return FIRM_KEYWORDS[firm]
    # Case-insensitive exact
    firm_lower = firm.lower()
    for key, kw in FIRM_KEYWORDS.items():
        if key.lower() == firm_lower:
            return kw
    # Firm starts with a known key (handles variants like "Latham & Watkins")
    for key, kw in FIRM_KEYWORDS.items():
        key_first = key.lower().split()[0]
        if len(key_first) >= 4 and firm_lower.startswith(key_first):
            return kw
    # Fallback: first significant alpha token from firm name
    stop = {"and", "the", "law", "llp", "pllc", "group", "legal", "assoc", "associates"}
    tokens = re.findall(r"[A-Za-z]+", firm)
    for t in tokens:
        if len(t) >= 4 and t.lower() not in stop:
            return t
    return firm.split()[0] if firm else firm


# ─── Official firm accounts (Single Source of Truth) ─────────────────────────
OFFICIAL_FIRM_ACCOUNTS: dict = {}
OFFICIAL_HANDLES_MAP: dict = {}
OFFICIAL_URLS_MAP: dict = {}


def _normalize_handle(h: str) -> str:
    if not h:
        return ""
    h = str(h).strip()
    if h.startswith("@"):
        h = h[1:]
    return h.lower()


def _normalize_url(u: str) -> str:
    if not u:
        return ""
    try:
        p = urlparse(str(u))
        netloc = p.netloc.lower()
        # remove leading www.
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = (p.path or "").strip("/")
        # Only keep the first path segment (username). Many candidate URLs include
        # extra segments like '/with_replies' or '/status/12345' which should be
        # ignored for exact-match with the official list.
        if path:
            first_segment = path.split('/')[0]
            return f"{netloc}/{first_segment}".lower()
        return netloc.lower()
    except Exception:
        return str(u).strip().lower()


def load_official_firm_accounts(path: str = "firm_account.xlsx") -> None:
    """Load official firm account spreadsheet into lookup maps.

    Expected columns: Firm, Official X Handle, Official X URL
    """
    global OFFICIAL_FIRM_ACCOUNTS, OFFICIAL_HANDLES_MAP, OFFICIAL_URLS_MAP
    OFFICIAL_FIRM_ACCOUNTS = {}
    OFFICIAL_HANDLES_MAP = {}
    OFFICIAL_URLS_MAP = {}
    p = Path(path)
    if not p.exists():
        logger.info("official firm account file not found: %s", path)
        return
    try:
        df = pd.read_excel(p)
    except Exception:
        # logger may not yet be configured at import time; use print as fallback
        try:
            logger.info("failed to read official firm account file: %s", path)
        except Exception:
            print(f"failed to read official firm account file: {path}")
        return
    for _, r in df.iterrows():
        firm = (r.get('Firm') or r.get('firm') or "").strip()
        # Accept multiple column name variants (the provided file uses 'X account' and 'X URL')
        handle = (
            r.get('Official X Handle') or r.get('Official Handle') or r.get('Official X') or r.get('official_handle')
            or r.get('X account') or r.get('X_account') or r.get('X Account') or r.get('official_x_handle') or r.get('XAccount') or ""
        )
        url = (
            r.get('Official X URL') or r.get('Official URL') or r.get('Official_X_URL') or r.get('official_url')
            or r.get('X URL') or r.get('X_URL') or r.get('X url') or r.get('x_url') or r.get('XURL') or ""
        )
        nh = _normalize_handle(handle)
        nu = _normalize_url(url)
        OFFICIAL_FIRM_ACCOUNTS[firm] = {'handle': handle, 'normalized_handle': nh, 'url': url, 'normalized_url': nu}
        if nh:
            OFFICIAL_HANDLES_MAP[nh] = firm
        if nu:
            OFFICIAL_URLS_MAP[nu] = firm
    try:
        logger.info("loaded %d official firm accounts", len(OFFICIAL_FIRM_ACCOUNTS))
    except Exception:
        print(f"loaded {len(OFFICIAL_FIRM_ACCOUNTS)} official firm accounts")


# load at import time
load_official_firm_accounts()

_RAW_CANDIDATES_LOG: list = []


# ─── Serper helpers ───────────────────────────────────────────────────────────

def _serper_post(query: str) -> dict:
    resp = requests.post(
        SERPER_URL,
        json={"q": query, "num": 5},
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        timeout=20,
    )
    if resp.status_code == 402:
        print("ERROR: Serper quota exhausted (402). Saving and exiting.", file=sys.stderr)
        raise SerperQuotaError("Quota exhausted")
    if resp.status_code == 429:
        raise SerperRateLimitError("Rate limited")
    if resp.status_code == 401:
        print("ERROR: Serper rejected API key (401). Check api_keys.py.", file=sys.stderr)
        sys.exit(2)
    resp.raise_for_status()
    return resp.json()


def serper_search(query: str) -> Optional[dict]:
    """Serper search with optional cache-first behaviour and one 30-second retry on 429.

    Behavior is controlled by module-level SERPER_CACHE and SERPER_REPLAY flags.
    If SERPER_REPLAY is True and cache miss occurs, return None (no live calls).
    """
    # ensure cache dir
    if SERPER_CACHE:
        try:
            SERPER_CACHE_DIR.mkdir(exist_ok=True)
        except Exception:
            pass
        import hashlib, json
        key = hashlib.sha1(query.encode("utf-8")).hexdigest()
        cache_file = SERPER_CACHE_DIR / f"{key}.json"
        if cache_file.exists():
            try:
                return json.loads(cache_file.read_text())
            except Exception:
                # fallthrough to live call
                pass
        if SERPER_REPLAY:
            # in replay mode, do not call live API on cache miss
            return None

    try:
        data = _serper_post(query)
    except SerperRateLimitError:
        print("  [429] Sleeping 30s, retrying...", file=sys.stderr)
        time.sleep(30)
        try:
            data = _serper_post(query)
        except SerperRateLimitError:
            print("  [429] Still rate-limited after retry. Skipping query.", file=sys.stderr)
            return None
    except Exception:
        raise

    # write to cache if enabled
    if SERPER_CACHE:
        try:
            import json
            cache_file.write_text(json.dumps(data))
        except Exception:
            pass
    return data


# ─── Candidate extraction ─────────────────────────────────────────────────────

def extract_candidates(data: dict) -> list[dict]:
    """Extract up to 5 unique {handle, display_name, snippet} dicts from Serper organic results."""
    candidates: list[dict] = []
    seen: set[str] = set()

    for item in data.get("organic", []):
        link = item.get("link", "")
        decoded_link = unquote(link)
        if re.search(r"/status/\d+", decoded_link, re.IGNORECASE):
            continue
        m = _HANDLE_RE.match(decoded_link)
        if not m:
            continue
        handle = m.group(1)
        if handle.lower() in seen:
            continue
        seen.add(handle.lower())
        raw_title = html.unescape(item.get("title", ""))
        cleaned_display = _clean_display_title(raw_title)
        candidates.append({
            "handle":       handle,
            "display_name": cleaned_display,
            "raw_title":     raw_title,
            "snippet":      html.unescape(item.get("snippet", "")),
            "candidate_url": link,
        })
        if len(candidates) >= 5:
            break

    return candidates


# ─── Corporate / firm candidate detector ─────────────────────────────────────
CORP_HANDLE_KEYWORDS = [
    "firm", "law", "legal", "newsroom", "magazine", "journal", "news", "media",
    "recruiting", "careers", "press", "office", "attorneys", "partners",
]

CORP_DISPLAY_KEYWORDS = [
    "llp", "llc", "law firm", "attorneys", "lawyers", "legal", "news", "journal", "magazine",
]

CORP_SNIPPET_KEYWORDS = [
    "official", "official account", "law firm", "news", "journal", "magazine", "press",
    "recruiting", "careers", "events", "conference", "association", "society",
]

# Personal account signals (indicate individual)
PERSONAL_DISPLAY_KEYWORDS = [
    "partner", "associate", "counsel", "attorney", "lawyer", "jd", "esq", "esquire",
]

PERSONAL_SNIPPET_KEYWORDS = [
    "opinions are my own", "views are my own", "my opinions", "tweets are my own",
]


CORP_KEYWORDS_FULL = set([
    "law firm", "llp", "llc", "official", "association", "organization", "company",
    "media", "news", "journal", "magazine", "conference", "department", "university",
    "school", "institute", "global law firm", "international law firm",
])

PERSONAL_KEYWORDS_FULL = set([
    "attorney", "lawyer", "partner", "associate", "counsel", "litigation", "tax",
    "employment", "corporate", "ip", "trial lawyer", "jd", "esq",
])


def evaluate_personality(handle: str, display_name: str, snippet: str, firm: str | None = None) -> tuple[int,int,list[str]]:
    """Return (personal_score, corporate_score, reasons_list) for candidate signals."""
    h = (handle or "").lower()
    d = (display_name or "").lower()
    s = (snippet or "").lower()
    corp_score = 0
    personal_score = 0
    reasons = []

    # handle/display/snippet corp keywords
    for kw in CORP_HANDLE_KEYWORDS:
        if kw in h:
            corp_score += 2
            reasons.append(f"handle_contains:{kw}")
    # If display_name is empty, do not use display or snippet signals (noisy)
    if d:
        for kw in CORP_DISPLAY_KEYWORDS:
            if kw in d:
                corp_score += 2
                reasons.append(f"display_contains:{kw}")
        # snippet used only for weak corp signals, not for personal signals
        for kw in CORP_SNIPPET_KEYWORDS:
            if kw in s:
                # lower weight for snippet matches
                corp_score += 1
                reasons.append(f"snippet_contains:{kw}")

    # explicit corp keywords set
    for kw in CORP_KEYWORDS_FULL:
        if kw in h or (d and kw in d) or (d and kw in s):
            corp_score += 1
            reasons.append(f"corp_kw:{kw}")

    # personal signals
    if d:
        for kw in PERSONAL_DISPLAY_KEYWORDS:
            if kw in d:
                personal_score += 2
                reasons.append(f"display_personal:{kw}")
    # do NOT award personal points from snippet (Google search descriptions are noisy)
    for kw in PERSONAL_KEYWORDS_FULL:
        if kw in h or (d and kw in d):
            personal_score += 1
            reasons.append(f"personal_kw:{kw}")

    # firm name normalized matching
    if firm:
        nf = _normalize_firm_name(firm)
        if nf:
            if nf in h:
                corp_score += 3
                reasons.append(f"handle_matches_firm:{nf}")
            if nf in d.replace(" ", ""):
                corp_score += 3
                reasons.append(f"display_matches_firm:{nf}")
            if nf in s.replace(" ", ""):
                corp_score += 1
                reasons.append(f"snippet_matches_firm:{nf}")

    # duplicate handle influence (scale with count, capped)
    if h and h in HANDLE_COUNTS:
        cnt = HANDLE_COUNTS.get(h, 0)
        if cnt >= 1:
            add = min(5, cnt)
            corp_score += add
            reasons.append(f"duplicate_handle(count={cnt})")

    return personal_score, corp_score, sorted(set(reasons))


def compute_stage1_points_from_name(name_points: int, name_source: str, display_name: str, snippet: str, firm_keyword: str, office: str = "") -> dict:
    """Compute final Stage1 points given an already-determined name_points and name_source.

    Returns dict {score:int, breakdown:str}
    """
    text = f"{display_name} {snippet}".lower()
    score = int(name_points)
    breakdown = [f"NameSource:{name_source}"]
    if name_points:
        if name_points == 60:
            breakdown.append(f"+{name_points} Exact Name")
        elif name_points == 50:
            breakdown.append(f"+{name_points} First+Last")
        elif name_points == 35:
            breakdown.append(f"+{name_points} Initial+Last/Nickname")

    # office signals (same as before)
    office = (office or "").strip()
    if office:
        try:
            parts = [p.strip().lower() for p in re.split(r",| - ", office) if p.strip()]
            city = parts[0] if parts else ""
            state = parts[1] if len(parts) > 1 else ""
            txt = snippet.lower()
            if city and state and city in txt and state in txt:
                score += 20
                breakdown.append('+20 Office Match')
            elif state and state in txt:
                score += 10
                breakdown.append('+10 Office State')
            elif city and city in txt:
                score += 10
                breakdown.append('+10 Office City')
        except Exception:
            pass

    # firm match
    for kw in firm_keyword.lower().split():
        if len(kw) > 3 and kw in text:
            score += 15
            breakdown.append('+15 Firm Match')
            break

    # legal keywords
    if "attorney" in text:
        score += 10
        breakdown.append('+10 Attorney Keyword')
    if "partner" in text:
        score += 5
        breakdown.append('+5 Partner')
    if any(w in text for w in ["lawyer", "law firm", "litigation", "esq", "counsel"]):
        score += 5
        breakdown.append('+5 Legal Keyword')

    # negative signals
    if any(w in text for w in ["professor", "phd", "md ", "doctor", "journalist", "reporter", "politician"]):
        score -= 100
        breakdown.append('-100 Negative signal')

    return {"score": int(score), "breakdown": "; ".join(breakdown)}


def _normalize_firm_name(firm: str) -> str:
    if not firm:
        return ""
    s = firm.lower()
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def is_corporate_candidate(handle: str, display_name: str, snippet: str, firm: str | None = None) -> tuple[bool, str]:
    # Reuse evaluate_personality to get signals
    personal_score, corp_score, reasons = evaluate_personality(handle, display_name, snippet, firm)

    # Corporate decision: require corp_score exceed personal_score and meet a minimum
    # Make corporate detection stricter to reduce false positives from mixed signals
    corp_flag = False
    # More aggressive corporate detection: require corp_score strictly exceed personal_score
    # and meet a slightly lower threshold to catch organizations with mixed signals.
    if corp_score >= 3 and corp_score > personal_score:
        corp_flag = True

    return corp_flag, ";".join(sorted(set(reasons)))


# ─── Name matching (Gate function) ───────────────────────────────────────────

def _normalize(s: str) -> str:
    """Lowercase, remove punctuation, collapse whitespace."""
    s = s.lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_display_title(title: str) -> str:
    """Extract a likely X display name from a Google result title.

    Example: 'Amy Feinberg (@SimplyFein) / Posts / X - Twitter' -> 'Amy Feinberg'
    """
    if not title:
        return ""
    t = title
    # strip trailing site markers like '- Twitter' or '- X'
    t = re.sub(r"\s*-\s*(Twitter|X)\s*$", "", t, flags=re.IGNORECASE)
    t = t.split(' / ')[0]
    t = re.sub(r"\([^\)]*\)", "", t)
    t = t.strip()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\b(Posts|Profile|Home|Posts and Replies)\b", "", t, flags=re.IGNORECASE).strip()

    # Heuristic: if cleaned title looks like an article/snippet (contains verbs or is long), reject
    if re.search(r"\b(is|was|will|says|said|announces|announced|represented|represent|leads|lead|led|discuss|discusses|speaks|blog|plaintiff|represented)\b", t, flags=re.IGNORECASE):
        return ""
    if len(t.split()) > 5:
        return ""

    return t


def name_match(lawyer_first: str, lawyer_last: str, display_name: str) -> int:
    """Return name match score 0-100.

    100 — exact full name match
     90 — first + last match (ignoring middle)
     75 — initial + last match  (e.g. "M. Smith")
     40 — last name only
      0 — no match

    Gate: caller must treat score < 70 as NO_MATCH.
    """
    
    first = _normalize(lawyer_first)
    last = _normalize(lawyer_last)
    disp = _normalize(display_name or "")

    disp_tokens = disp.split()
    if not disp_tokens:
        return 0

    disp_first = disp_tokens[0]
    disp_last = disp_tokens[-1]

    # Common nickname map (formal -> nicknames). Load from data/nicknames.csv when available
    def _load_nicknames() -> dict:
        path = Path("data/nicknames.csv")
        if path.exists():
            try:
                import csv
                out = {}
                with path.open() as fh:
                    reader = csv.DictReader(fh)
                    for r in reader:
                        formal = (r.get("formal") or "").strip().lower()
                        n = (r.get("nicknames") or "").strip()
                        if not formal:
                            continue
                        if n:
                            out[formal] = [x.strip() for x in n.split("|") if x.strip()]
                        else:
                            out[formal] = []
                return out
            except Exception:
                pass
        # fallback inline map
        return {
            "robert": ["bob", "bobby"],
            "william": ["bill", "will"],
            "thomas": ["tom"],
            "michael": ["mike"],
            "richard": ["rick", "rich"],
            "james": ["jim", "jimmy"],
        }

    NICKNAMES = _load_nicknames()

    # if display-first is a known nickname for lawyer_first, treat as First+Last match
    if lawyer_first and lawyer_first.lower() in NICKNAMES:
        if disp_first in NICKNAMES[lawyer_first.lower()]:
            if disp_last == last:
                return 90

    full = f"{first} {last}"

    if full in disp:
        return 100

    # Pass 2: first token matches first name AND last token matches last name
    if disp_first == first and disp_last == last:
        return 90

    # Pass 3: initial match — display first is single char matching first[0]
    # e.g. "M Smith" or "M. Smith" (punctuation removed by _normalize)
    if (len(disp_first) == 1 and first and disp_first == first[0]
            and disp_last == last):
        return 75

    # Pass 4: last name only (weak — gate will block this)
    if disp_last == last:
        return 40

    # No useful match
    return 0


# Configure module logger
logger = logging.getLogger("match_profiles")
if not logger.handlers:
    handler = logging.StreamHandler()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


# ─── Stage 1 scoring (snippet only, no X API) ────────────────────────────────

def stage1_score(handle: str, display_name: str, snippet: str,
                  first: str, last: str, firm_keyword: str, office: str = "") -> int:
    """Stage1 name-only scoring.

    This function only maps name match results to points. It does NOT use
    snippet, firm, or legal keywords. Stage1 is only for narrowing candidates.
    """
    nm_handle = name_match(first, last, handle)
    nm_display = name_match(first, last, display_name)
    name_source = 'NONE'
    nm = 0
    if nm_handle >= 75:
        nm = nm_handle
        name_source = 'HANDLE'
    elif nm_display >= 75:
        nm = nm_display
        name_source = 'DISPLAY_NAME'
    else:
        return {"score": 0, "breakdown": "REJECT_NAME_GATE", "name_match_source": 'NONE'}

    name_points = {100: 60, 90: 50, 75: 35}.get(nm, 0)
    bd = f"NameSource:{name_source}; +{name_points} NamePoints"
    logger.info("stage1_score: %s %s handle=%s name_points=%d source=%s", first, last, handle, name_points, name_source)
    return {"score": int(name_points), "breakdown": bd, "name_match_source": name_source}


# ─── Stage2 keyword tables ─────────────────────────────────────────────────────

_ATTORNEY_POSITIVE_KW = [
    "partner", "associate", "counsel", "attorney", "lawyer",
    "litigation", "corporate", "tax", "ip", "m&a",
    "employment law", "finance", "capital markets", "privacy",
    "patent", "solicitor", "barrister", "esq", "esquire",
    "legal", "law firm", "in-house", "general counsel",
    "managing partner", "senior associate", "of counsel",
]

_ATTORNEY_NEGATIVE_KW = [
    "teacher", "professor", "journalist", "reporter", "student",
    "engineer", "developer", "designer", "coach", "musician",
    "actor", "politician", "marketing", "sales",
    "influencer", "content creator", "founder",
    "scientist", "researcher", "doctor", "physician",
    "nurse", "accountant", "banker", "trader",
]

_PRACTICE_AREA_KW = [
    "patent", "tax", "corporate", "finance", "litigation",
    "antitrust", "energy", "healthcare", "real estate",
    "employment", "privacy", "ip", "m&a", "capital markets",
    "securities", "bankruptcy", "regulatory", "environmental",
    "immigration", "labor", "data protection",
]

_FIRM_ALIASES: dict[str, list[str]] = {
    "latham": ["latham", "latham & watkins", "latham watkins", "lw"],
    "kirkland": ["kirkland", "kirkland & ellis", "k&e"],
    "skadden": ["skadden", "skadden arps"],
    "sullivan": ["sullivan", "sullivan & cromwell", "s&c"],
    "paul weiss": ["paul weiss", "paul, weiss"],
    "weil": ["weil", "weil gotshal", "wgm"],
    "gibson dunn": ["gibson dunn", "gibson, dunn"],
    "jones day": ["jones day"],
    "sidley": ["sidley", "sidley austin"],
    "mayer brown": ["mayer brown"],
    "dechert": ["dechert"],
    "cooley": ["cooley"],
    "orrick": ["orrick"],
    "proskauer": ["proskauer"],
    "covington": ["covington"],
    "white & case": ["white & case", "white case"],
    "freshfields": ["freshfields"],
    "linklaters": ["linklaters"],
    "clifford chance": ["clifford chance", "cc"],
    "allen overy": ["allen & overy", "allen overy", "a&o"],
    "hogan lovells": ["hogan lovells"],
    "willkie": ["willkie", "willkie farr"],
    "cahill": ["cahill"],
    "debevoise": ["debevoise"],
    "cleary": ["cleary", "cleary gottlieb"],
    "cravath": ["cravath"],
    "milbank": ["milbank"],
    "simpson thacher": ["simpson thacher", "stb"],
    "davis polk": ["davis polk", "dpw"],
    "paul hastings": ["paul hastings"],
    "reed smith": ["reed smith"],
    "jackson lewis": ["jackson lewis"],
    "littler": ["littler"],
    "baker botts": ["baker botts"],
    "akerman": ["akerman"],
    "hinshaw": ["hinshaw"],
    "holland knight": ["holland & knight", "holland knight", "h&k"],
    "greenberg traurig": ["greenberg traurig", "gtlaw"],
    "morgan lewis": ["morgan lewis"],
    "perkins coie": ["perkins coie"],
    "fenwick": ["fenwick"],
    "wilson sonsini": ["wilson sonsini", "wsgr"],
    "foley": ["foley", "foley & lardner"],
    "quarles": ["quarles", "quarles & brady"],
    "husch blackwell": ["husch blackwell"],
    "mcguirewoods": ["mcguirewoods"],
    "nelson mullins": ["nelson mullins"],
    "troutman": ["troutman", "troutman pepper"],
    "dentons": ["dentons"],
    "norton rose": ["norton rose"],
    "dla piper": ["dla piper"],
    "baker mckenzie": ["baker mckenzie", "baker & mckenzie"],
    "k&l gates": ["k&l gates", "kl gates"],
    "squire patton": ["squire patton"],
    "winston": ["winston", "winston & strawn"],
    "vinson": ["vinson", "vinson & elkins", "v&e"],
    "pillsbury": ["pillsbury"],
    "hunton": ["hunton", "hunton andrews"],
    "crowell": ["crowell", "crowell & moring"],
    "arent fox": ["arent fox", "arentfox"],
    "steptoe": ["steptoe"],
    "venable": ["venable"],
    "wiley": ["wiley", "wiley rein"],
    "miller nash": ["miller nash"],
    "bowman": ["bowman"],
    "blank rome": ["blank rome"],
    "ballard spahr": ["ballard spahr"],
    "cozen": ["cozen", "cozen o'connor"],
    "saul ewing": ["saul ewing"],
    "burns white": ["burns white"],
    "buchanan": ["buchanan", "buchanan ingersoll"],
    "clark hill": ["clark hill"],
    "frost brown": ["frost brown"],
    "ice miller": ["ice miller"],
    "stoel rives": ["stoel rives"],
    "snell wilmer": ["snell & wilmer", "snell wilmer"],
    "dykema": ["dykema"],
    "varnum": ["varnum"],
    "honigman": ["honigman"],
    "plunkett cooney": ["plunkett cooney"],
    "bodman": ["bodman"],
    "miller canfield": ["miller canfield"],
    "jaffe": ["jaffe"],
    "barris": ["barris"],
    "kerr russell": ["kerr russell"],
    "dickinson wright": ["dickinson wright"],
}


def _firm_aliases_for(firm_keyword: str) -> list[str]:
    fk = firm_keyword.lower()
    for key, aliases in _FIRM_ALIASES.items():
        if key in fk or fk in key:
            return aliases
    tokens = [t for t in fk.split() if len(t) > 3]
    return tokens if tokens else [fk]


def _s2_employment_score(bio: str, location_str: str, website: str, firm_keyword: str) -> tuple[int, str]:
    text = (bio + " " + location_str + " " + website).lower()
    aliases = _firm_aliases_for(firm_keyword)
    matched_alias = ""
    score = 0
    for alias in aliases:
        if alias in text:
            score += 40
            matched_alias = alias
            break
    other_firm_hit = False
    if not matched_alias:
        for key, aliases_list in _FIRM_ALIASES.items():
            if key in firm_keyword.lower():
                continue
            for a in aliases_list:
                if len(a) > 4 and a in text:
                    other_firm_hit = True
                    break
            if other_firm_hit:
                break
        if other_firm_hit:
            score -= 20
    return score, matched_alias


def _s2_attorney_score(bio: str) -> tuple[int, list[str]]:
    b = bio.lower()
    pos_hits = [kw for kw in _ATTORNEY_POSITIVE_KW if kw in b]
    neg_hits = [kw for kw in _ATTORNEY_NEGATIVE_KW if kw in b]
    score = len(pos_hits) * 10 - len(neg_hits) * 15
    return score, pos_hits


def _s2_practice_score(bio: str) -> tuple[int, str]:
    b = bio.lower()
    hits = [kw for kw in _PRACTICE_AREA_KW if kw in b]
    score = min(len(hits) * 5, 20)
    return score, ", ".join(hits[:3])


def _s2_location_score(profile_location: str, attorney_office: str) -> int:
    if not profile_location or not attorney_office:
        return 0
    pl = profile_location.lower()
    ao = attorney_office.lower()
    ao_tokens = [t.strip() for t in ao.replace(",", " ").split() if len(t) > 2]
    if not ao_tokens:
        return 0
    city_token = ao_tokens[0] if ao_tokens else ""
    state_token = ao_tokens[-1] if len(ao_tokens) > 1 else ""
    if city_token and city_token in pl:
        return 15
    if state_token and state_token in pl:
        return 7
    foreign_signals = ["uk", "london", "paris", "berlin", "tokyo", "sydney", "toronto",
                       "hong kong", "singapore", "dubai", "india", "china", "australia"]
    if any(sig in pl for sig in foreign_signals):
        ao_has_foreign = any(sig in ao for sig in foreign_signals)
        if not ao_has_foreign:
            return -15
    return 0


def stage2_score_profile(
    profile: dict,
    first: str,
    last: str,
    firm_keyword: str,
    attorney_office: str = "",
) -> dict:
    bio = (profile.get("description") or "")
    x_name = (profile.get("name") or "")
    location_str = (profile.get("location") or "")
    entities = profile.get("entities") or {}
    url_entity = entities.get("url", {}).get("urls", [{}])[0] if entities.get("url", {}).get("urls") else {}
    website = (url_entity.get("expanded_url") or url_entity.get("url") or "")

    nm = name_match(first, last, x_name)
    if nm < 70:
        return {
            "name_contradiction": True,
            "employment_score": 0,
            "attorney_score": 0,
            "practice_score": 0,
            "location_score": 0,
            "total_add": -50,
            "matched_firm": "",
            "matched_practice": "",
            "decision_reason": "name_contradiction",
        }

    emp_score, matched_firm = _s2_employment_score(bio, location_str, website, firm_keyword)
    att_score, att_hits = _s2_attorney_score(bio)
    prac_score, matched_practice = _s2_practice_score(bio)
    loc_score = _s2_location_score(location_str, attorney_office)

    total_add = emp_score + att_score + prac_score + loc_score

    reason_parts = []
    if matched_firm:
        reason_parts.append(f"firm:{matched_firm}")
    if att_hits:
        reason_parts.append(f"attorney:{','.join(att_hits[:3])}")
    if matched_practice:
        reason_parts.append(f"practice:{matched_practice}")
    if loc_score > 0:
        reason_parts.append(f"location:+{loc_score}")
    elif loc_score < 0:
        reason_parts.append(f"location:{loc_score}")

    return {
        "name_contradiction": False,
        "employment_score": emp_score,
        "attorney_score": att_score,
        "practice_score": prac_score,
        "location_score": loc_score,
        "total_add": total_add,
        "matched_firm": matched_firm,
        "matched_practice": matched_practice,
        "decision_reason": "; ".join(reason_parts) if reason_parts else "no_signals",
    }


# ─── X API batch lookup ───────────────────────────────────────────────────────

def batch_x_lookup(handles: list[str]) -> dict[str, dict]:
    """Batch lookup X profiles for up to X_BATCH_SIZE handles per request.

    Returns {username_lower: profile_dict}.
    On 429: sleep 60s, retry once.
    """
    result: dict[str, dict] = {}
    clean = [h.lstrip("@") for h in handles]

    for start in range(0, len(clean), X_BATCH_SIZE):
        batch = clean[start: start + X_BATCH_SIZE]
        params = {
            "usernames": ",".join(batch),
            "user.fields": "description,created_at,public_metrics,location,verified,protected,profile_image_url,entities",
        }
        headers = {"Authorization": f"Bearer {TWITTER_BEARER_TOKEN}"}

        resp = requests.get(
            f"{X_API_BASE}/users/by",
            params=params,
            headers=headers,
            timeout=20,
        )

        if resp.status_code == 429:
            print("  [X API 429] Sleeping 60s, retrying once...", file=sys.stderr)
            time.sleep(60)
            resp = requests.get(
                f"{X_API_BASE}/users/by",
                params=params,
                headers=headers,
                timeout=20,
            )

        if resp.ok:
            for user in resp.json().get("data", []):
                result[user["username"].lower()] = user
        else:
            print(
                f"  [X API {resp.status_code}] Batch {start // X_BATCH_SIZE + 1} failed.",
                file=sys.stderr,
            )

        if start + X_BATCH_SIZE < len(clean):
            time.sleep(1.0)

    return result


# ─── Pipeline helpers ─────────────────────────────────────────────────────────

def _empty_result(firm: str, first: str, last: str,
                  firm_keyword: str, reason: str) -> dict:
    return {
        "firm":             firm,
        "first":            first,
        "last":             last,
        "firm_keyword":     firm_keyword,
        "candidate_handles": "",
        "to_validate":      [],
        "match_status":     "no_match",
        "top_handle":       "",
        "confidence_score": 0,
        "match_reason":     reason,
        "profile":          None,
    }


def run_stage1(row: pd.Series, credits: list[int]) -> dict:
    """Run Serper search and Stage 1 scoring for one attorney row.

    Returns a result dict.  If match_status is already set, Stage 2 is skipped.
    Otherwise, to_validate contains handles that need X API lookup.
    """
    firm  = str(row.get("Firm", "")).strip()
    first = str(row.get("First Name", "")).strip()
    last  = str(row.get("Last Name", "")).strip()
    full_attorney_name = str(row.get("Attorney Name", "")).strip() or f"{first} {last}".strip()
    firm_keyword = get_firm_keyword(firm)

    query = f'"{full_attorney_name}" {firm_keyword} site:x.com'
    try:
        data = serper_search(query)
        credits[0] += 1
        time.sleep(0.3)
    except SerperQuotaError:
        # Bubble up quota to caller
        raise
    except SerperRateLimitError:
        # Let caller decide on retry/backoff; represent as explicit no-match reason
        return _empty_result(firm, first, last, firm_keyword, "serper_rate_limited")
    except requests.HTTPError as e:
        code = None
        try:
            code = e.response.status_code
        except Exception:
            code = "unknown"
        return _empty_result(firm, first, last, firm_keyword, f"serper_http_error:{code}")
    except Exception:
        return _empty_result(firm, first, last, firm_keyword, "serper_other_error")

    candidates = extract_candidates(data) if data else []

    if not candidates:
        fallback = f'"{full_attorney_name}" site:x.com'
        try:
            fdata = serper_search(fallback)
            credits[0] += 1
            time.sleep(0.3)
            candidates = extract_candidates(fdata) if fdata else []
        except SerperQuotaError:
            raise
        except SerperRateLimitError:
            return _empty_result(firm, first, last, firm_keyword, "serper_rate_limited")
        except requests.HTTPError as e:
            code = None
            try:
                code = e.response.status_code
            except Exception:
                code = "unknown"
            return _empty_result(firm, first, last, firm_keyword, f"serper_http_error:{code}")
        except Exception:
            return _empty_result(firm, first, last, firm_keyword, "serper_other_error")

    if not candidates:
        return _empty_result(firm, first, last, firm_keyword, "no_candidates")

    attorney_name = f"{first} {last}".strip()
    filtered_candidates = []
    for c in candidates:
        raw_url = c.get('candidate_url') or ''
        raw_title = c.get('raw_title') or ''
        handle = c.get('handle') or ''
        display = c.get('display_name') or ''
        nh = _normalize_handle(handle)
        nu = _normalize_url(raw_url)
        nm_h = name_match(first, last, handle)
        nm_d = name_match(first, last, display)
        nm_score = max(nm_h, nm_d)

        off_handle_match = bool(nh and nh in OFFICIAL_HANDLES_MAP)
        off_url_match = bool(nu and nu in OFFICIAL_URLS_MAP)
        is_official = off_handle_match or off_url_match

        if is_official:
            dropped_reason = 'official_firm_account'
        else:
            dropped_reason = ''

        _RAW_CANDIDATES_LOG.append({
            'Attorney': attorney_name,
            'Raw Google Title': raw_title,
            'Raw Google URL': raw_url,
            'Extracted Display Name': display,
            'Extracted Handle': handle,
            'Official Handle Match': off_handle_match,
            'Official URL Match': off_url_match,
            'Dropped Reason': dropped_reason,
            'Name Match Score': nm_score,
            'Candidate Survived': not is_official,
        })

        if not is_official:
            filtered_candidates.append(c)

    candidates = filtered_candidates

    if not candidates:
        return _empty_result(firm, first, last, firm_keyword, "all_candidates_official_filtered")

    any_name_pass = False
    non_corp_candidates = []

    for c in candidates:
        h = c.get("handle") or ""
        d = c.get("display_name") or ""
        sni = c.get("snippet") or ""

        nm_handle = name_match(first, last, h)
        nm_display = name_match(first, last, d)
        # Determine name source and chosen nm score
        if nm_handle >= 75 and nm_display >= 75:
            name_source = 'HANDLE+DISPLAY_NAME'
            nm = max(nm_handle, nm_display)
            any_name_pass = True
        elif nm_handle >= 75:
            name_source = 'HANDLE'
            nm = nm_handle
            any_name_pass = True
        elif nm_display >= 75:
            name_source = 'DISPLAY_NAME'
            nm = nm_display
            any_name_pass = True
        else:
            name_source = 'NONE'
            nm = 0

        # Map to name points for base computation
        name_points = {100: 60, 90: 50, 75: 35}.get(nm, 0)

        # Informational before-name score (preserves historical audit column)
        before_name = compute_stage1_points_from_name(name_points, name_source, d, sni, firm_keyword, office="")
        before_name_score = int(before_name.get("score", 0))

        # Default candidate audit fields
        c['name_match_source'] = name_source
        c['name_match_score'] = nm
        c['before_name_score'] = before_name_score

        # If name gate failed, record and skip further Stage1 signals
        if nm < 75:
            c['personal_score'] = 0
            c['corp_score'] = 0
            c['person_valid'] = False
            c['person_reject_reason'] = ''
            c['corp_flag'] = False
            c['corp_reason'] = ''
            c['score'] = 0
            c['score_breakdown'] = 'REJECT_NAME_GATE'
            continue

        # Compute Stage1 (name-only) score
        s = stage1_score(h, d, sni, first, last, firm_keyword)
        if isinstance(s, dict):
            s_score = int(s.get("score", 0))
            s_bd = s.get("breakdown", "") or ""
        else:
            s_score = int(s)
            s_bd = ""
        corp_flag, corp_reason = is_corporate_candidate(h, d, sni, firm)
        matched_firm = ""
        matched_official_handle = ""

        # Do NOT perform person-based rejection in Stage1 (moved to Stage2)
        person_reject = False

        # Mismatch penalties: do NOT apply when name matched (nm >= 75)
        mismatch_bd = []
        final_score = s_score

        # If corporate flagged, zero final score (candidate filtered)
        if corp_flag:
            final_score = 0

        # If cleaned display name is empty, block person scoring and mark person_valid False
        if not d or not d.strip():
            c['personal_score'] = 0
            c['corp_score'] = 0
            c['person_valid'] = False
            c['person_reject_reason'] = 'empty_display_name'
        else:
            c['personal_score'] = 0
            c['corp_score'] = 0  # keep corporate reasons but do not expose numeric weighting at this stage
            c['person_valid'] = True
            c['person_reject_reason'] = ''
        c['corp_flag'] = bool(corp_flag)
        c['corp_reason'] = corp_reason or ''
        c['matched_official_firm'] = matched_firm
        c['matched_official_handle'] = matched_official_handle
        c['score'] = int(final_score)

        bd_parts = []
        if s_bd:
            bd_parts.append(s_bd)
        if person_reject:
            bd_parts.append('REJECT_PERSON_VALIDATION')
        if corp_flag:
            bd_parts.append('REJECT_CORP_ACCOUNT')
        c['score_breakdown'] = "; ".join(bd_parts)

        # Only include non-corporate candidates for Stage2 validation
        if not corp_flag:
            non_corp_candidates.append(c)

    if not non_corp_candidates:
        res = _empty_result(firm, first, last, firm_keyword, "all_candidates_corporate_filtered")
        # annotate for auditing (split official vs heuristic)
        def _is_official(c):
            nh = _normalize_handle(c.get('handle') or '')
            nu = _normalize_url(c.get('candidate_url') or '')
            return (nh and nh in OFFICIAL_HANDLES_MAP) or (nu and nu in OFFICIAL_URLS_MAP)

        official_filtered = sum(1 for c in candidates if name_match(first, last, c.get('display_name') or '') >= 75 and _is_official(c))
        heuristic_filtered = sum(1 for c in candidates if name_match(first, last, c.get('display_name') or '') >= 75 and not _is_official(c) and is_corporate_candidate(c.get('handle') or '', c.get('display_name') or '', c.get('snippet') or '', firm)[0])
        res.update({"name_gate_pass": any_name_pass, "corp_filtered_count": official_filtered + heuristic_filtered, "official_filtered": official_filtered, "heuristic_filtered": heuristic_filtered})
        return res

    scored = sorted(non_corp_candidates, key=lambda x: -x.get("score", 0))
    top1 = scored[0]
    top2 = scored[1] if len(scored) > 1 else None
    gap  = top1["score"] - (top2["score"] if top2 else 0)
    candidate_handles = ", ".join(c["handle"] for c in scored)

    # High-confidence direct accept — skip X API entirely
    # Requires name gate already passed (score > 0) + firm confirmed + clear gap
    if top1["score"] >= 120 and gap >= 15:
        return {
            "firm":             firm,
            "first":            first,
            "last":             last,
            "firm_keyword":     firm_keyword,
            "candidate_handles": candidate_handles,
            "to_validate":      [],
            "match_status":     "accepted",
            "top_handle":       top1["handle"],
            "confidence_score": top1["score"],
            "match_reason":     f"stage1_direct score={top1['score']} gap={gap}",
            "profile":          None,
        }

    # Determine which handles to validate
    if gap >= 10:
        to_validate = [top1["handle"]]
    elif len(scored) >= 2:
        to_validate = [c["handle"] for c in scored[:3]]
    else:
        to_validate = [top1["handle"]]

    return {
        "firm":             firm,
        "first":            first,
        "last":             last,
        "firm_keyword":     firm_keyword,
        "office":           str(row.get("Office", "") or row.get("Offices", "") or row.get("office_location", "") or ""),
        "candidate_handles": candidate_handles,
        "to_validate":      to_validate,
        "match_status":     None,   # pending Stage 2
        "top_handle":       "",
        "confidence_score": 0,
        "match_reason":     "",
        "profile":          None,
        "_scored":          scored,
        "_top1":            top1,
        "_gap":             gap,
        "name_gate_pass":   any_name_pass,
        "official_filtered": sum(1 for c in candidates if name_match(first, last, c.get('display_name') or '') >= 75 and ((c.get('handle') and _normalize_handle(c.get('handle')) in OFFICIAL_HANDLES_MAP) or (c.get('candidate_url') and _normalize_url(c.get('candidate_url')) in OFFICIAL_URLS_MAP))),
        "heuristic_filtered": sum(1 for c in candidates if name_match(first, last, c.get('display_name') or '') >= 75 and not ((c.get('handle') and _normalize_handle(c.get('handle')) in OFFICIAL_HANDLES_MAP) or (c.get('candidate_url') and _normalize_url(c.get('candidate_url')) in OFFICIAL_URLS_MAP)) and is_corporate_candidate(c.get('handle') or '', c.get('display_name') or '', c.get('snippet') or '', firm)[0])
    }


def apply_stage2(intermediate: dict, profile_map: dict) -> dict:
    """Apply Stage 2 scoring using fetched X profiles and finalise match_status.

    This function is resilient to intermediates produced by older code paths that
    may not include the 'match_status' key (tests construct smaller dicts).
    """
    if intermediate.get("match_status") is not None:
        logger.info("apply_stage2_skipped: predecided=%s", intermediate.get("match_status"))
        return intermediate

    first        = intermediate["first"]
    last         = intermediate["last"]
    firm         = intermediate.get("firm", "")
    firm_keyword = intermediate["firm_keyword"]
    to_validate  = intermediate["to_validate"]
    scored       = intermediate.get("_scored", [])
    attorney_office = intermediate.get("office", "")

    best_handle  = None
    best_total   = -999
    best_profile = None
    best_s2      = {}

    for c in scored:
        if c["handle"] not in to_validate:
            continue
        s1 = c["score"]
        profile = profile_map.get(c["handle"].lstrip("@").lower())
        if profile:
            s2 = stage2_score_profile(profile, first, last, firm_keyword, attorney_office)
            add = s2["total_add"]
            total = s1 + add
        else:
            s2 = {}
            add = 0
            total = s1

        logger.info(
            "candidate_eval: %s s1=%d stage2_add=%d total=%d has_profile=%s",
            c["handle"], s1, add, total, bool(profile),
        )

        if total > best_total:
            best_total   = total
            best_handle  = c["handle"]
            best_profile = profile
            best_s2      = s2

    profile_nm = 0
    firm_in_bio = False
    if best_profile:
        x_name = best_profile.get("name") or ""
        profile_nm = name_match(first, last, x_name)
        firm_in_bio = bool(best_s2.get("matched_firm"))

    logger.info(
        "best_candidate: handle=%s best_score=%d profile_nm=%d firm_in_bio=%s",
        best_handle, best_total, profile_nm, firm_in_bio,
    )

    emp_score  = best_s2.get("employment_score", 0)
    att_score  = best_s2.get("attorney_score", 0)
    prac_score = best_s2.get("practice_score", 0)
    loc_score  = best_s2.get("location_score", 0)
    final_score = best_total

    if profile_nm >= 90 and emp_score > 0 and final_score >= 80:
        decision = "PASS_FIRM"
        confidence = "Very High"
        decision_label = "firm verified"
    elif profile_nm >= 90 and emp_score == 0 and att_score >= 20 and final_score >= 80:
        decision = "PASS_ATTORNEY"
        confidence = "High"
        decision_label = "attorney verified"
    elif profile_nm >= 75 and (att_score > 0 or prac_score > 0) and final_score >= 60:
        decision = "REVIEW"
        confidence = "Medium"
        decision_label = "attorney signal weak"
    elif profile_nm >= 75 and final_score >= 60:
        decision = "REVIEW"
        confidence = "Medium"
        decision_label = "name match only"
    elif profile_nm >= 40 or att_score > 0:
        decision = "REVIEW"
        confidence = "Low"
        decision_label = "partial signal"
    else:
        decision = "FAIL"
        confidence = "Low"
        decision_label = best_s2.get("decision_reason", "no_signals")

    profile_location = (best_profile.get("location") or "") if best_profile else ""
    if profile_location and loc_score < 0:
        decision = "FAIL"
        confidence = "Low"
        decision_label = "location mismatch"

    # Policy: ALL candidates with a fetched profile are preserved regardless of decision.
    # PASS/REVIEW/FAIL are validation labels for human review, NOT removal criteria.
    # False Negatives (missing real attorneys) are worse than False Positives.
    if best_profile:
        status = "accepted"   # profile exists → always keep, label by decision
    else:
        status = "no_match"   # no X profile fetched at all → truly nothing to show

    mention_flag = "mentioned" if firm_in_bio or att_score > 0 else "not_mentioned"

    intermediate.update({
        "match_status":     status,
        "top_handle":       best_handle or "",
        "confidence_score": final_score,
        "match_reason":     best_s2.get("decision_reason", f"stage2 score={final_score}"),
        "mention_status":   mention_flag,
        "profile":          best_profile,
        "_s2_employment_score": emp_score,
        "_s2_attorney_score":   att_score,
        "_s2_practice_score":   prac_score,
        "_s2_location_score":   loc_score,
        "_s2_matched_firm":     best_s2.get("matched_firm", ""),
        "_s2_matched_practice": best_s2.get("matched_practice", ""),
        "_s2_decision":         decision,
        "_s2_confidence":       confidence,
        "_s2_decision_label":   decision_label,
    })
    return intermediate


def build_output_row(input_row: pd.Series, result: dict) -> dict:
    """Merge original input row with pipeline result into the final output dict."""
    profile = result.get("profile") or {}
    pm      = profile.get("public_metrics", {}) if profile else {}
    entities = profile.get("entities") or {}
    url_entity = (entities.get("url", {}).get("urls") or [{}])[0] if entities.get("url", {}).get("urls") else {}
    website = url_entity.get("expanded_url") or url_entity.get("url") or ""

    first = str(input_row.get("First Name") or "")
    last  = str(input_row.get("Last Name") or "")
    x_name = profile.get("name") or "" if profile else ""
    nm_score = name_match(first, last, x_name) if x_name else 0

    # ── Attorney Info ──────────────────────────────────────────────────────
    out = {}
    out["Firm"]           = input_row.get("Firm") or ""
    out["Attorney"]       = input_row.get("Attorney Name") or f"{first} {last}".strip()
    out["Office"]         = (input_row.get("Office") or input_row.get("Offices")
                             or input_row.get("office_location") or "")
    out["Practice Area"]  = input_row.get("Title") or ""

    # ── Stage1 Results ─────────────────────────────────────────────────────
    raw_handles  = result.get("candidate_handles", "")
    cands        = [c.strip() for c in (raw_handles.split(",") if raw_handles else []) if c.strip()]
    top1_handle  = result.get("top_handle", "")

    scored = result.get("_scored") or []
    if not top1_handle and scored:
        top1_handle = scored[0].get("handle", "")

    candidate_url = ""
    for c in scored:
        if c.get("handle") == top1_handle:
            candidate_url = c.get("candidate_url") or ""
            break
    display_name = ""
    for c in scored:
        if c.get("handle") == top1_handle:
            display_name = c.get("display_name") or ""
            break

    match_status = result.get("match_status", "no_match")
    validation_decision = result.get("_s2_decision", "")

    if match_status == "accepted" and validation_decision in ("PASS_FIRM", "PASS_ATTORNEY"):
        stage1_decision = "PASS"
    elif match_status == "accepted":
        stage1_decision = "REVIEW"
    elif top1_handle:
        stage1_decision = "FAIL"
    else:
        stage1_decision = "FAIL"

    out["Candidate Handle"]  = top1_handle
    out["Candidate URL"]     = candidate_url
    out["Stage1 Decision"]   = stage1_decision
    out["Display Name"]      = x_name or display_name
    out["Name Match Score"]  = nm_score
    out["All Candidates"]    = raw_handles

    # ── Stage2 Validation ──────────────────────────────────────────────────
    out["Employment Score"]      = result.get("_s2_employment_score", 0)
    out["Attorney Score"]        = result.get("_s2_attorney_score", 0)
    out["Practice Score"]        = result.get("_s2_practice_score", 0)
    out["Location Score"]        = result.get("_s2_location_score", 0)
    out["Matched Firm"]          = result.get("_s2_matched_firm", "")
    out["Matched Practice"]      = result.get("_s2_matched_practice", "")
    out["Validation Decision"]   = result.get("_s2_decision", "")
    out["Validation Reason"]     = result.get("_s2_decision_label", "") or result.get("match_reason", "")
    out["Confidence"]            = result.get("_s2_confidence", "")
    out["Confidence Score"]      = result.get("confidence_score", 0)
    out["Match Status"]          = result.get("match_status", "no_match")

    # ── X Profile Data ─────────────────────────────────────────────────────
    out["Handle"]              = profile.get("username") or top1_handle if profile else top1_handle
    out["Bio"]                 = profile.get("description") or "" if profile else ""
    out["Website"]             = website
    out["Location"]            = profile.get("location") or "" if profile else ""
    out["Joined Date"]         = profile.get("created_at") or "" if profile else ""
    out["Followers"]           = pm.get("followers_count") if profile else None
    out["Following"]           = pm.get("following_count") if profile else None
    out["Tweet Count"]         = pm.get("tweet_count") if profile else None
    out["Verified"]            = profile.get("verified") or False if profile else False
    out["Protected"]           = profile.get("protected") or False if profile else False
    out["Profile Image URL"]   = profile.get("profile_image_url") or "" if profile else ""
    out["Account ID"]          = profile.get("id") or "" if profile else ""

    # ── internal audit field ───────────────────────────────────────────────
    try:
        import json as _json
        out["_stage1_scored_details"] = _json.dumps(result.get("_scored", []), ensure_ascii=False)
    except Exception:
        out["_stage1_scored_details"] = ""

    return out


# ─── I/O helpers ──────────────────────────────────────────────────────────────

def load_input(sample: Optional[int]) -> pd.DataFrame:
    df = pd.read_excel(INPUT_PATH)
    for col in ["Firm", "First Name", "Last Name"]:
        df[col] = df[col].fillna("").astype(str).str.strip()
    df = df[
        (df["Firm"] != "") & (df["First Name"] != "") & (df["Last Name"] != "")
    ].reset_index(drop=True)
    print(f"Loaded {len(df)} valid rows from {INPUT_PATH}")
    if sample is not None:
        df = df.head(sample)
        print(f"Using first {len(df)} rows (--sample {sample})")
    return df


def load_existing() -> pd.DataFrame:
    if OUTPUT_PATH.exists():
        ex = pd.read_excel(OUTPUT_PATH)
        if "match_status" in ex.columns:
            done = int(ex["match_status"].notna().sum())
        else:
            done = 0
        print(f"Resuming: {done} already-processed rows in {OUTPUT_PATH}")
        return ex
    return pd.DataFrame()


def save_results(new_rows: list[dict], existing: pd.DataFrame) -> None:
    """Atomic save: write to .tmp.xlsx then rename over the real file."""
    new_df   = pd.DataFrame(new_rows)
    combined = (
        pd.concat([existing, new_df], ignore_index=True)
        if not existing.empty
        else new_df
    )
    tmp = OUTPUT_PATH.with_suffix(".tmp.xlsx")
    combined.to_excel(tmp, index=False)
    tmp.replace(OUTPUT_PATH)


# ─── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Match attorney X/Twitter profiles.")
    parser.add_argument(
        "--sample", type=int, default=None,
        help="Process only the first N rows (default: all)",
    )
    parser.add_argument(
        "--random-sample", type=int, default=None, dest="random_sample",
        help="Process N randomly sampled rows (default: all)",
    )
    parser.add_argument(
        "--log-file", type=str, default=None, dest="log_file",
        help="Write logs to this file in addition to stderr",
    )
    parser.add_argument("--mode", choices=["test", "prod"], default="test", help="Run in test or prod mode. Test keeps review rows; prod drops them and applies fallback rules")
    args = parser.parse_args()

    if args.log_file:
        file_handler = logging.FileHandler(args.log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.getLogger("match_profiles").addHandler(file_handler)
        logging.getLogger().addHandler(file_handler)

    df       = load_input(args.sample)
    if args.random_sample and args.random_sample < len(df):
        df = df.sample(n=args.random_sample, random_state=42).reset_index(drop=True)
        print(f"Random sampled {len(df)} rows (seed=42)")
    existing = load_existing()

    # Build set of already-done keys from existing output
    done_keys: set[tuple[str, str, str]] = set()
    if not existing.empty and "match_status" in existing.columns:
        done_df = existing[existing["match_status"].notna()]
        if all(c in done_df.columns for c in ["Firm", "First Name", "Last Name"]):
            done_keys = set(
                zip(
                    done_df["Firm"].astype(str),
                    done_df["First Name"].astype(str),
                    done_df["Last Name"].astype(str),
                )
            )

    # Filter to rows not yet processed
    def _is_done(r: pd.Series) -> bool:
        return (str(r["Firm"]), str(r["First Name"]), str(r["Last Name"])) in done_keys

    to_process = df[~df.apply(_is_done, axis=1)].reset_index(drop=True)
    total      = len(to_process)
    print(f"{total} rows to process ({len(df) - total} already done).")

    if total == 0:
        print("Nothing to do.")
        return

    new_rows:      list[dict] = []
    credits:       list[int]  = [0]   # mutable counter for Serper API calls
    last_progress: int        = len(existing)

    try:
        for chunk_start in range(0, total, SAVE_EVERY):
            chunk = to_process.iloc[chunk_start: chunk_start + SAVE_EVERY]

            # ── Stage 1: Serper + snippet scoring ─────────────────────────────
            intermediates: list[tuple[pd.Series, dict]] = []

            for _, row in chunk.iterrows():
                firm  = str(row.get("Firm", "")).strip()
                first = str(row.get("First Name", "")).strip()
                last  = str(row.get("Last Name", "")).strip()

                # Rows with missing key fields: skip immediately
                if not firm or not first or not last:
                    new_rows.append(build_output_row(row, _empty_result(
                        firm, first, last, get_firm_keyword(firm),
                        "missing_name_or_firm",
                    ) | {"match_status": "skipped"}))
                    continue

                result = run_stage1(row, credits)
                intermediates.append((row, result))

            # Export Stage1 intermediate candidates for auditing and official-checks.
            # Create a per-candidate flattened file containing candidate handle, candidate_url,
            # normalized handle/url, and whether it matches the official lists.
            try:
                from pandas import DataFrame

                rows = []
                for r, res in intermediates:
                    attorney = r.get('Attorney Name') or r.get('Attorney') or f"{r.get('First Name','')} {r.get('Last Name','') }".strip()
                    firm = r.get('Firm') or ''
                    scored = res.get('_scored') or []
                    for c in scored:
                        raw_handle = c.get('handle') or ''
                        raw_url = c.get('candidate_url') or c.get('url') or ''
                        nh = _normalize_handle(raw_handle)
                        nu = _normalize_url(raw_url)
                        in_off_handle = bool(nh and nh in OFFICIAL_HANDLES_MAP)
                        in_off_url = bool(nu and nu in OFFICIAL_URLS_MAP)
                        matched_firm = OFFICIAL_HANDLES_MAP.get(nh) if in_off_handle else (OFFICIAL_URLS_MAP.get(nu) if in_off_url else '')
                        rows.append({
                            'Firm': firm,
                            'Attorney': attorney,
                            'Candidate Handle': raw_handle,
                            'Candidate URL': raw_url,
                            'Normalized Candidate Handle': nh,
                            'Normalized Candidate URL': nu,
                            'Handle In Official': in_off_handle,
                            'URL In Official': in_off_url,
                            'Matched Official Firm': matched_firm,
                        })

                if rows:
                    inter_path = Path('stage1_intermediate_candidates.xlsx')
                    df_rows = DataFrame(rows)
                    if inter_path.exists():
                        try:
                            prev = pd.read_excel(inter_path)
                            combined = pd.concat([prev, df_rows], ignore_index=True)
                            combined.to_excel(inter_path, index=False)
                        except Exception:
                            df_rows.to_excel(inter_path, index=False)
                    else:
                        df_rows.to_excel(inter_path, index=False)
            except Exception:
                # Do not fail the whole pipeline for audit export problems
                logger.exception('Failed to write stage1 intermediate candidates file')

            # ── Collect handles that need X API validation ─────────────────────
            all_to_validate: list[str] = []
            seen_validate:   set[str]  = set()
            for _, res in intermediates:
                for h in res.get("to_validate", []):
                    if h.lower() not in seen_validate:
                        seen_validate.add(h.lower())
                        all_to_validate.append(h)

            # ── Batch X API lookup ─────────────────────────────────────────────
            profile_map: dict[str, dict] = {}
            if all_to_validate:
                profile_map = batch_x_lookup(all_to_validate)

            # ── Stage 2 + finalise ────────────────────────────────────────────
            for row, res in intermediates:
                final = apply_stage2(res, profile_map)
                new_rows.append(build_output_row(row, final))

            # ── Atomic save ───────────────────────────────────────────────────
            save_results(new_rows, existing)

            # ── Progress every ~100 rows ──────────────────────────────────────
            total_done = len(existing) + len(new_rows)
            if total_done - last_progress >= 100 or chunk_start + SAVE_EVERY >= total:
                print(f"[{total_done}/{len(df)}] credits_used: ~{credits[0]}")
                last_progress = total_done

    except SerperQuotaError:
        print("Serper quota exhausted. Saving progress and exiting.", file=sys.stderr)
        if new_rows:
            save_results(new_rows, existing)
            print(f"Saved {len(new_rows)} rows to {OUTPUT_PATH}.", file=sys.stderr)
        sys.exit(3)

    except KeyboardInterrupt:
        print("\n[interrupted] saving partial results...", file=sys.stderr)
        if new_rows:
            save_results(new_rows, existing)
            print(f"Saved {len(new_rows)} rows to {OUTPUT_PATH}.")
        sys.exit(0)

    # ── Final summary ──────────────────────────────────────────────────────────
    print(f"\nDone. {len(new_rows)} new rows written to {OUTPUT_PATH}.")
    accepted = sum(1 for r in new_rows if r.get("match_status") == "accepted")
    review   = sum(1 for r in new_rows if r.get("match_status") == "review")
    no_match = sum(1 for r in new_rows if r.get("match_status") == "no_match")
    skipped  = sum(1 for r in new_rows if r.get("match_status") == "skipped")
    print(f"  accepted={accepted}  review={review}  no_match={no_match}  skipped={skipped}")
    print(f"  Serper credits used: ~{credits[0]}")

    # Finalize output according to mode
    from pandas import DataFrame

    FINAL_OUTPUT = Path("attorney_profiles_final.xlsx")
    TEST_OUTPUT = Path("attorney_profiles_with_reviews.xlsx")

    # load combined output
    combined = pd.read_excel(OUTPUT_PATH)

    def finalize_rows(df: pd.DataFrame, mode: str) -> pd.DataFrame:
        rows = []
        for _, r in df.iterrows():
            match_status = r.get("Match Status") or r.get("match_status") or "no_match"
            if mode == "prod" and match_status == "skipped":
                continue
            rows.append({
                "Firm":                r.get("Firm") or "",
                "Attorney":            r.get("Attorney") or r.get("Attorney Name") or "",
                "Office":              r.get("Office") or "",
                "Practice Area":       r.get("Practice Area") or r.get("Title") or "",
                "Candidate Handle":    r.get("Candidate Handle") or r.get("top_handle") or "",
                "Candidate URL":       r.get("Candidate URL") or "",
                "Stage1 Decision":     r.get("Stage1 Decision") or "",
                "Display Name":        r.get("Display Name") or "",
                "Name Match Score":    r.get("Name Match Score") or 0,
                "All Candidates":      r.get("All Candidates") or "",
                "Employment Score":    r.get("Employment Score") or 0,
                "Attorney Score":      r.get("Attorney Score") or 0,
                "Practice Score":      r.get("Practice Score") or 0,
                "Location Score":      r.get("Location Score") or 0,
                "Matched Firm":        r.get("Matched Firm") or "",
                "Matched Practice":    r.get("Matched Practice") or "",
                "Validation Decision": r.get("Validation Decision") or r.get("s2_decision") or "",
                "Validation Reason":   r.get("Validation Reason") or r.get("match_reason") or "",
                "Confidence":          r.get("Confidence") or "",
                "Confidence Score":    r.get("Confidence Score") or r.get("confidence_score") or 0,
                "Match Status":        match_status,
                "Handle":              r.get("Handle") or r.get("Candidate Handle") or r.get("top_handle") or "",
                "Bio":                 r.get("Bio") or r.get("x_bio") or "",
                "Website":             r.get("Website") or "",
                "Location":            r.get("Location") or r.get("x_location") or "",
                "Joined Date":         r.get("Joined Date") or r.get("x_joined") or "",
                "Followers":           r.get("Followers") or r.get("followers") or 0,
                "Following":           r.get("Following") or r.get("following") or 0,
                "Tweet Count":         r.get("Tweet Count") or r.get("tweet_count") or 0,
                "Verified":            r.get("Verified") or False,
                "Protected":           r.get("Protected") or False,
                "Profile Image URL":   r.get("Profile Image URL") or "",
                "Account ID":          r.get("Account ID") or r.get("x_id") or "",
            })
        return DataFrame(rows)

    final_df = finalize_rows(combined, args.mode)
    # Enforce exact final schema and column order required by spec
    FINAL_COLUMNS = [
        "Firm", "Attorney", "Office", "Practice Area",
        "Candidate Handle", "Candidate URL", "Stage1 Decision", "Display Name", "Name Match Score", "All Candidates",
        "Employment Score", "Attorney Score", "Practice Score", "Location Score",
        "Matched Firm", "Matched Practice",
        "Validation Decision", "Validation Reason", "Confidence", "Confidence Score", "Match Status",
        "Handle", "Bio", "Website", "Location", "Joined Date",
        "Followers", "Following", "Tweet Count",
        "Verified", "Protected", "Profile Image URL", "Account ID",
    ]

    # Ensure all expected columns exist in final_df, fill missing with defaults
    for col in FINAL_COLUMNS:
        if col not in final_df.columns:
            final_df[col] = "" if col not in ("X Followers", "X Following", "Match Score") else 0

    final_df = final_df[FINAL_COLUMNS]

    if args.mode == "prod":
        FINAL_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        final_df.to_excel(FINAL_OUTPUT, index=False)
        print(f"Wrote production final file to {FINAL_OUTPUT}")
    else:
        TEST_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        final_df.to_excel(TEST_OUTPUT, index=False)
        print(f"Wrote test output (includes review rows) to {TEST_OUTPUT}")


if __name__ == "__main__":
    main()
