"""Search X (Twitter) handles for attorneys via Serper.dev (Google Search API).

Pipeline:
1. Read attorney_list_split.xlsx, drop blanks/NaN, dedupe by (Firm, First, Last).
2. Random sample N rows (seeded for reproducibility).
3. Query Serper for `"First Last" "Firm" (site:x.com OR site:twitter.com)`.
4. Extract candidate handles from result URLs and snippets.
5. Save incrementally to attorney_x_handles.xlsx; re-runs skip rows already done.

Usage:
    python x_test.py --sample 100        # test run (recommended first)
    python x_test.py --sample 1000       # full run
    python x_test.py --sample 1000 --seed 42

Cost: 1 Serper credit per query. Free tier = 2500/month.
"""

from __future__ import annotations

import argparse
import html
import random
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests

try:
    from api_keys import SERPER_API_KEY
except ImportError:
    print("ERROR: api_keys.py not found or missing SERPER_API_KEY.", file=sys.stderr)
    sys.exit(1)

if not SERPER_API_KEY:
    print("ERROR: SERPER_API_KEY is empty in api_keys.py.", file=sys.stderr)
    sys.exit(1)


INPUT_PATH = Path("attorney_list_split.xlsx")
OUTPUT_PATH = Path("attorney_x_handles.xlsx")
SERPER_URL = "https://google.serper.dev/search"

REQUEST_TIMEOUT = 20
BASE_DELAY = 0.5          # gentle pacing between queries (Serper allows bursts)
BACKOFF_BASE = 5.0
BACKOFF_MAX_RETRIES = 4
LONG_PAUSE = 60
BLOCK_STREAK_THRESHOLD = 5
SAVE_EVERY = 25
RESULTS_PER_QUERY = 5

# Matches twitter.com/<handle> or x.com/<handle>. Excludes non-profile paths
# (search, intent, i/web/status, share, etc.). Handle = 1-15 chars [A-Za-z0-9_].
_HANDLE_RE = re.compile(
    r"https?://(?:www\.|mobile\.)?(?:twitter|x)\.com/"
    r"(?!(?:search|intent|share|hashtag|i|home|explore|notifications|messages|"
    r"compose|settings|login|signup|about|tos|privacy|help)(?:[/?#]|$))"
    r"([A-Za-z0-9_]{1,15})(?:[/?#]|$)",
    re.IGNORECASE,
)


def extract_handles_from_url(url: str) -> str | None:
    m = _HANDLE_RE.match(unquote(url))
    return m.group(1) if m else None


def extract_handles_from_text(text: str) -> list[str]:
    decoded = html.unescape(unquote(text))
    out: list[str] = []
    for m in _HANDLE_RE.finditer(decoded):
        h = m.group(1)
        if h not in out:
            out.append(h)
    return out


class Blocked(Exception):
    pass


def serper_search(query: str) -> dict:
    resp = requests.post(
        SERPER_URL,
        json={"q": query, "num": RESULTS_PER_QUERY},
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code == 429:
        raise Blocked("HTTP 429 rate-limited")
    if resp.status_code == 401:
        print("ERROR: Serper rejected API key (401). Check api_keys.py.",
              file=sys.stderr)
        sys.exit(2)
    if resp.status_code == 402:
        print("ERROR: Serper quota exhausted (402). Stopping.", file=sys.stderr)
        sys.exit(3)
    if resp.status_code == 400:
        print(f"ERROR: Serper rejected request (400): {resp.text[:200]}",
              file=sys.stderr)
        print("This is a code bug, not a transient error. Stopping.",
              file=sys.stderr)
        sys.exit(4)
    resp.raise_for_status()
    return resp.json()


def search_with_retry(query: str, block_state: dict) -> tuple[str, dict]:
    delay = BACKOFF_BASE
    for attempt in range(BACKOFF_MAX_RETRIES):
        try:
            data = serper_search(query)
            block_state["streak"] = 0
            return "ok", data
        except Blocked as exc:
            block_state["streak"] += 1
            print(f"  [blocked: {exc}] backoff {delay:.0f}s "
                  f"({attempt + 1}/{BACKOFF_MAX_RETRIES}, "
                  f"streak={block_state['streak']})", file=sys.stderr)
            if block_state["streak"] >= BLOCK_STREAK_THRESHOLD:
                print(f"  [long pause {LONG_PAUSE}s]", file=sys.stderr)
                time.sleep(LONG_PAUSE)
                block_state["streak"] = 0
            else:
                time.sleep(delay)
            delay *= 2
        except requests.RequestException as exc:
            print(f"  [net error] {exc}", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    return "blocked", {}


def parse_results(data: dict) -> list[str]:
    candidates: list[str] = []
    for item in data.get("organic", []):
        link = item.get("link", "")
        handle = extract_handles_from_url(link)
        if handle and handle not in candidates:
            candidates.append(handle)
        snippet = item.get("snippet", "") + " " + item.get("title", "")
        for h in extract_handles_from_text(snippet):
            if h not in candidates:
                candidates.append(h)
    return ["@" + h for h in candidates]


# Generic firm-account keywords. If a handle contains any of these substrings,
# it's almost certainly the firm's official account, not a personal one.
_FIRM_KEYWORDS = (
    "_law", "law_", "lawllp", "llp", "_llp",
    "attorneys", "lawyers", "lawfirm", "_firm", "firm_",
    "tweets", "official", "_pllc", "pllc",
)


def _firm_tokens(firm: str) -> list[str]:
    """Significant tokens from a firm name (length >= 4, alpha only, lowercased)."""
    stop = {"and", "the", "law", "llp", "pllc", "group", "associates"}
    toks = re.findall(r"[A-Za-z]+", firm.lower())
    return [t for t in toks if len(t) >= 4 and t not in stop]


def classify_handle(handle: str, first: str, last: str, firm: str) -> tuple[int, str]:
    """Score a handle as a personal-account candidate.

    Returns (score, reason). Higher score = more likely personal.
        100  last name appears in handle (strongest signal)
         80  first-initial + last name (e.g. 'plau' for Paul Lau)
         60  first name (>=3 chars) appears in handle
          0  no name match
         -1  rejected (firm-account signal)
    """
    h = handle.lstrip("@").lower()
    first_l = re.sub(r"[^a-z]", "", first.lower())
    last_l = re.sub(r"[^a-z]", "", last.lower())

    for tok in _firm_tokens(firm):
        if tok in h:
            return -1, f"firm-token:{tok}"
    for kw in _FIRM_KEYWORDS:
        if kw in h:
            return -1, f"firm-keyword:{kw}"

    if last_l and len(last_l) >= 3 and last_l in h:
        return 100, "last-match"
    if first_l and last_l and (first_l[0] + last_l) in h:
        return 80, "initial-last"
    if first_l and len(first_l) >= 3 and first_l in h:
        return 60, "first-match"
    return 0, "no-name-match"


def pick_best_handle(handles: list[str], first: str, last: str,
                     firm: str) -> tuple[str, str]:
    """Return (best_handle, reason). Empty handle if no personal match."""
    scored = [(h, *classify_handle(h, first, last, firm)) for h in handles]
    personal = [(h, s, r) for h, s, r in scored if s > 0]
    if not personal:
        return "", "none"
    personal.sort(key=lambda x: -x[1])
    best = personal[0]
    return best[0], best[2]


def build_queries(first: str, last: str, firm: str) -> list[str]:
    fn = first.strip()
    ln = last.strip()
    fr = firm.strip()
    full = f"{fn} {ln}"
    return [
        f'"{full}" "{fr}" site:x.com',
        f'"{full}" "{fr}" twitter',
    ]


def build_query(first: str, last: str, firm: str) -> str:
    return build_queries(first, last, firm)[0]


def load_sample(sample_size: int, seed: int) -> pd.DataFrame:
    df = pd.read_excel(INPUT_PATH)
    df = df[["Firm", "First Name", "Last Name"]].copy()
    for col in df.columns:
        df[col] = df[col].fillna("").astype(str).str.strip()
    df = df[(df["First Name"] != "") & (df["Last Name"] != "") & (df["Firm"] != "")]
    before = len(df)
    df = df.drop_duplicates(subset=["Firm", "First Name", "Last Name"])
    after = len(df)
    print(f"After cleaning: {after} unique rows (dropped {before - after} dupes/blanks)")
    if sample_size > after:
        print(f"Requested {sample_size} but only {after} available; using all.")
        return df.reset_index(drop=True)
    return df.sample(n=sample_size, random_state=seed).reset_index(drop=True)


def load_existing() -> pd.DataFrame:
    if OUTPUT_PATH.exists():
        existing = pd.read_excel(OUTPUT_PATH)
        print(f"Resuming: {len(existing)} rows already in {OUTPUT_PATH}")
        return existing
    return pd.DataFrame(columns=["Firm", "First Name", "Last Name",
                                 "Top Handle", "Match Reason",
                                 "All Candidates", "Status"])


def save(rows: list[dict], existing: pd.DataFrame) -> None:
    combined = pd.concat([existing, pd.DataFrame(rows)], ignore_index=True)
    tmp = OUTPUT_PATH.with_suffix(".tmp.xlsx")
    combined.to_excel(tmp, index=False)
    tmp.replace(OUTPUT_PATH)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=100,
                        help="Number of attorneys to sample (default: 100)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed (default: 42)")
    parser.add_argument("--input-file", type=str, default="",
                        help="CSV with Firm/First Name/Last Name columns to process instead of random sample")
    parser.add_argument("--force", action="store_true",
                        help="Re-query even if attorney already in output file")
    args = parser.parse_args()

    if args.input_file:
        sample = pd.read_csv(args.input_file)
        for col in ["Firm", "First Name", "Last Name"]:
            sample[col] = sample[col].fillna("").astype(str).str.strip()
        print(f"Loaded {len(sample)} rows from {args.input_file}")
    else:
        sample = load_sample(args.sample, args.seed)
    existing = load_existing()
    done_keys = set(zip(
        existing["Firm"].astype(str),
        existing["First Name"].astype(str),
        existing["Last Name"].astype(str),
    ))

    new_rows: list[dict] = []
    block_state = {"streak": 0}
    total = len(sample)

    try:
        for i, row in sample.iterrows():
            firm, first, last = row["Firm"], row["First Name"], row["Last Name"]
            key = (firm, first, last)
            if key in done_keys and not args.force:
                continue

            print(f"[{i + 1}/{total}] {first} {last} @ {firm}")
            # 여러 쿼리 패턴을 순서대로 시도, 후보 발견 시 중단
            handles: list[str] = []
            status = "ok"
            for q in build_queries(first, last, firm):
                status, data = search_with_retry(q, block_state)
                if status == "ok":
                    found = parse_results(data)
                    for h in found:
                        if h not in handles:
                            handles.append(h)
                    # 개인계정 후보가 나오면 다음 쿼리 스킵
                    personal = [h for h in handles if classify_handle(h, first, last, firm)[0] > 0]
                    if personal:
                        break
                time.sleep(0.3)
            top, reason = pick_best_handle(handles, first, last, firm)

            new_rows.append({
                "Firm": firm,
                "First Name": first,
                "Last Name": last,
                "Top Handle": top,
                "Match Reason": reason,
                "All Candidates": ", ".join(handles),
                "Status": status,
            })
            print(f"  -> {top or '(none)'} [{reason}] "
                  f"from {len(handles)} candidate(s)")

            if len(new_rows) % SAVE_EVERY == 0:
                save(new_rows, existing)
                print(f"  [saved {len(new_rows)} new rows]")

            time.sleep(BASE_DELAY)
    except KeyboardInterrupt:
        print("\n[interrupted] saving partial results...", file=sys.stderr)
    finally:
        if new_rows:
            save(new_rows, existing)
            print(f"Wrote {len(new_rows)} new rows to {OUTPUT_PATH} "
                  f"(total now: {len(existing) + len(new_rows)})")
        else:
            print("No new rows to save.")


if __name__ == "__main__":
    main()
