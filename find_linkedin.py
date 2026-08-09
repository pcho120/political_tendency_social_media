"""Find LinkedIn profiles for attorneys and confirm firm match.

Pipeline:
1. Read attorney_x_handles.xlsx, filter rows where Top Handle is not empty/NaN.
2. For each attorney, query Serper for '"First Last" "Firm" site:linkedin.com'.
3. Extract linkedin_url and linkedin_snippet from top result.
4. Check firm name match in snippet -> linkedin_confirmed (True/False/None).
5. Save incrementally to attorney_handles_linkedin.xlsx; re-runs skip done rows.

Usage:
    python find_linkedin.py              # process all
    python find_linkedin.py --sample 20  # test run
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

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


INPUT_PATH = Path("attorney_x_handles.xlsx")
OUTPUT_PATH = Path("attorney_handles_linkedin.xlsx")
SERPER_URL = "https://google.serper.dev/search"

REQUEST_TIMEOUT = 20
REQUEST_DELAY = 0.3       # seconds between queries
BACKOFF_429 = 30          # seconds to wait on rate-limit before one retry
SAVE_EVERY = 50           # save checkpoint every N newly processed rows
CREDIT_REPORT_EVERY = 100 # print running credit count every N rows

# Sentinel stored in linkedin_url when a search returned 0 organic results
NO_RESULTS_SENTINEL = "(none)"


# ---------------------------------------------------------------------------
# Firm match
# ---------------------------------------------------------------------------

def firm_match(snippet: str, firm: str) -> bool:
    """Return True if firm name (or first significant word) appears in snippet."""
    if not snippet or not firm:
        return False
    # try full firm name first
    if firm.lower() in snippet.lower():
        return True
    # try first word of firm (e.g. "Latham" from "Latham & Watkins")
    first_word = firm.split()[0]
    if len(first_word) > 4 and first_word.lower() in snippet.lower():
        return True
    return False


# ---------------------------------------------------------------------------
# Serper API
# ---------------------------------------------------------------------------

class QuotaExhausted(Exception):
    pass


class RateLimited(Exception):
    pass


def serper_search(query: str) -> dict:
    resp = requests.post(
        SERPER_URL,
        json={"q": query, "num": 1},
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code == 402:
        raise QuotaExhausted()
    if resp.status_code == 429:
        raise RateLimited()
    if resp.status_code == 401:
        print("ERROR: Serper rejected API key (401). Check api_keys.py.", file=sys.stderr)
        sys.exit(2)
    resp.raise_for_status()
    return resp.json()


def search_linkedin(
    first: str, last: str, firm: str
) -> tuple[str, str, bool | None]:
    """Return (linkedin_url, linkedin_snippet, linkedin_confirmed).

    linkedin_confirmed:
        True  — firm name found in snippet
        False — URL found but firm name not in snippet
        None  — no organic results
    linkedin_url will be NO_RESULTS_SENTINEL, "ERROR", or a real URL.
    """
    query = f'"{first} {last}" "{firm}" site:linkedin.com'

    try:
        data = serper_search(query)
    except QuotaExhausted:
        raise  # propagate so main() can save & exit
    except RateLimited:
        print(f"  [429 rate-limited] waiting {BACKOFF_429}s then retrying once...",
              file=sys.stderr)
        time.sleep(BACKOFF_429)
        try:
            data = serper_search(query)
        except Exception as retry_exc:
            print(f"  [retry failed] {retry_exc}", file=sys.stderr)
            return "ERROR", "", None
    except requests.RequestException as exc:
        print(f"  [net error] {exc}", file=sys.stderr)
        return "ERROR", "", None

    organics = data.get("organic", [])
    if not organics:
        return NO_RESULTS_SENTINEL, "", None

    top = organics[0]
    url = top.get("link", "").strip()
    snippet = top.get("snippet", "").strip()

    if not url:
        return NO_RESULTS_SENTINEL, snippet, None

    confirmed = firm_match(snippet, firm)
    return url, snippet, confirmed


# ---------------------------------------------------------------------------
# Data loading / saving
# ---------------------------------------------------------------------------

def load_working_df() -> pd.DataFrame:
    """Load or create the working output dataframe.

    - Starts from the filtered input (Top Handle non-empty).
    - If output already exists, uses it directly (preserves any filled linkedin columns).
    - Adds the three linkedin columns if missing.
    """
    # Always read input to know the full filtered set
    base = pd.read_excel(INPUT_PATH)
    mask = base["Top Handle"].notna() & (
        base["Top Handle"].astype(str).str.strip() != ""
    )
    base = base[mask].reset_index(drop=True)
    print(f"Input: {len(base)} rows with non-empty Top Handle")

    if OUTPUT_PATH.exists():
        df = pd.read_excel(OUTPUT_PATH)
        # Ensure linkedin columns present (handles partial/old output files)
        for col in ("linkedin_url", "linkedin_snippet", "linkedin_confirmed"):
            if col not in df.columns:
                df[col] = pd.NA
        done = df["linkedin_url"].notna().sum()
        remaining = df["linkedin_url"].isna().sum()
        print(
            f"Resuming: {len(df)} rows in output — "
            f"{done} already processed, {remaining} remaining"
        )
        return df

    # First run: attach empty linkedin columns to the filtered input
    for col in ("linkedin_url", "linkedin_snippet", "linkedin_confirmed"):
        base[col] = pd.NA
    print("Starting fresh — output file will be created.")
    return base


def save_df(df: pd.DataFrame) -> None:
    """Atomic save via temp file."""
    tmp = OUTPUT_PATH.with_suffix(".tmp.xlsx")
    df.to_excel(tmp, index=False)
    tmp.replace(OUTPUT_PATH)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Find LinkedIn profiles for attorneys and confirm firm match."
    )
    parser.add_argument(
        "--sample", type=int, default=None,
        help="Process only N unprocessed rows (test/dry-run mode)",
    )
    args = parser.parse_args()

    df = load_working_df()

    # Identify rows still needing processing
    todo_indices = df.index[df["linkedin_url"].isna()].tolist()
    if args.sample is not None:
        todo_indices = todo_indices[: args.sample]

    total_todo = len(todo_indices)
    print(f"To process: {total_todo} rows\n")

    if total_todo == 0:
        print("Nothing to do — all rows already processed.")
        return

    credits_used = 0
    processed_since_save = 0

    try:
        for seq, idx in enumerate(todo_indices, 1):
            row = df.loc[idx]
            firm = str(row["Firm"]).strip()
            first = str(row["First Name"]).strip()
            last = str(row["Last Name"]).strip()

            print(f"[{seq}/{total_todo}] {first} {last} @ {firm}")

            try:
                url, snippet, confirmed = search_linkedin(first, last, firm)
            except QuotaExhausted:
                print(
                    "Serper quota exhausted (402). Saving progress and stopping.",
                    file=sys.stderr,
                )
                save_df(df)
                print(
                    f"Progress saved to {OUTPUT_PATH}. "
                    f"Credits used this session: ~{credits_used}"
                )
                sys.exit(3)

            credits_used += 1

            # Store results — use pd.NA only for snippet/confirmed when absent
            df.at[idx, "linkedin_url"] = url  # always a non-NA string (url, ERROR, or sentinel)
            df.at[idx, "linkedin_snippet"] = snippet if snippet else pd.NA
            df.at[idx, "linkedin_confirmed"] = 1 if confirmed is True else (0 if confirmed is False else pd.NA)

            # Human-readable status for stdout
            if url == "ERROR":
                status_str = "error"
            elif url == NO_RESULTS_SENTINEL:
                status_str = "no-results"
            elif confirmed is True:
                status_str = "confirmed"
            elif confirmed is False:
                status_str = "no-firm-match"
            else:
                status_str = "url-found"
            print(f"  -> {url} [{status_str}]")

            # Running credit estimate every 100 rows
            if credits_used % CREDIT_REPORT_EVERY == 0:
                print(f"  [credits used this session: ~{credits_used}]")

            processed_since_save += 1
            if processed_since_save >= SAVE_EVERY:
                save_df(df)
                processed_since_save = 0
                print(f"  [checkpoint saved after {seq} rows]")

            time.sleep(REQUEST_DELAY)

    except KeyboardInterrupt:
        print("\n[interrupted] saving partial results...", file=sys.stderr)

    finally:
        save_df(df)
        done_total = df["linkedin_url"].notna().sum()
        print(f"\nSaved: {OUTPUT_PATH}")
        print(f"Total processed in output: {done_total} / {len(df)} rows")
        print(f"Credits used this session: ~{credits_used}")


if __name__ == "__main__":
    main()
