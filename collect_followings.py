"""Collect X following lists for verified attorneys.

For each attorney in attorney_handles_verified.xlsx (Verified==True),
fetches their following list via X API v2, intersects with elite_accounts.csv
user_ids, and stores the result as a sparse long-format parquet.

Usage:
    python3 collect_followings.py [--max-attorneys N] [--dry-run]

Rate limit: 15 req/15min (app-level) for /following endpoint.
We use 61-second sleep between attorney requests to stay within limit.
"""

import argparse
import os
import sys
import time

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
FOLLOWING_RATE_LIMIT_SLEEP = 61  # seconds between requests
RATE_LIMIT_RETRY_SLEEP = 15 * 60  # 15 minutes on 429
FOLLOWING_URL = "https://api.twitter.com/2/users/{user_id}/following"
OUTPUT_PATH = "attorney_followings.parquet"
ATTORNEYS_PATH = "attorney_handles_verified.xlsx"
ELITE_PATH = "elite_accounts.csv"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _bearer_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _fetch_following_page(user_id: str, token: str, pagination_token: str | None = None) -> dict:
    """Fetch one page of following results. Returns raw JSON dict."""
    params: dict = {"max_results": 1000, "user.fields": "id"}
    if pagination_token:
        params["pagination_token"] = pagination_token
    url = FOLLOWING_URL.format(user_id=user_id)
    resp = requests.get(url, headers=_bearer_headers(token), params=params, timeout=30)
    return resp


def fetch_all_following_ids(user_id: str, token: str) -> list[str]:
    """Paginate through /following and return all followed user_ids."""
    all_ids: list[str] = []
    next_token = None

    while True:
        resp = _fetch_following_page(user_id, token, pagination_token=next_token)

        if resp.status_code == 429:
            print(f"  [429] Rate limited — sleeping {RATE_LIMIT_RETRY_SLEEP // 60} min, then retrying once...")
            time.sleep(RATE_LIMIT_RETRY_SLEEP)
            resp = _fetch_following_page(user_id, token, pagination_token=next_token)

        if resp.status_code in (401, 403):
            print(f"  [ERROR] HTTP {resp.status_code}: authentication/authorization failure. Exiting.")
            sys.exit(1)

        if not resp.ok:
            print(f"  [WARN] HTTP {resp.status_code} for user_id={user_id} — skipping attorney.")
            return []

        data = resp.json()
        for user in data.get("data", []):
            all_ids.append(str(user["id"]))

        next_token = data.get("meta", {}).get("next_token")
        if not next_token:
            break

        # Small inter-page sleep to be safe (API allows sequential pagination)
        time.sleep(1)

    return all_ids


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--max-attorneys", type=int, default=None, metavar="N",
                        help="Stop after collecting N attorneys (default: all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would be done but don't call the API")
    args = parser.parse_args()

    # --- Placeholder guard ---
    token = os.environ.get("TWITTER_BEARER_TOKEN", "")
    if not token:
        try:
            from api_keys import TWITTER_BEARER_TOKEN as _tok
            token = _tok
        except ImportError:
            token = ""

    if "YOUR_" in token:
        print("[WARN] TWITTER_BEARER_TOKEN looks like a placeholder — treating as implicit dry-run.")
        args.dry_run = True

    # --- Check inputs exist; graceful early exit if missing ---
    inputs_missing = not os.path.exists(ATTORNEYS_PATH) or not os.path.exists(ELITE_PATH)
    if inputs_missing:
        missing = [p for p in (ATTORNEYS_PATH, ELITE_PATH) if not os.path.exists(p)]
        print(f"[INFO] Missing input file(s): {missing}. Writing empty parquet and exiting.")
        empty = pd.DataFrame(columns=["attorney_user_id", "elite_user_id"])
        empty.to_parquet(OUTPUT_PATH, index=False)
        sys.exit(0)

    # --- Load attorneys ---
    attorneys_df = pd.read_excel(ATTORNEYS_PATH)
    if "Verified" not in attorneys_df.columns:
        print("[WARN] 'Verified' column not found in attorneys file — using all rows.")
        verified_df = attorneys_df
    else:
        verified_df = attorneys_df[attorneys_df["Verified"] == True].copy()

    print(f"[INFO] {len(verified_df)} verified attorneys loaded.")

    # --- Load elite accounts ---
    elite_df = pd.read_csv(ELITE_PATH, dtype={'user_id': str})
    if "user_id" not in elite_df.columns:
        print("[WARN] 'user_id' column not found in elite_accounts.csv — elite_user_id_set will be empty.")
        print("[INFO] Following collection will be skipped (no user_ids to intersect against).")
        elite_user_id_set: set[str] = set()
    else:
        elite_user_id_set = set(elite_df["user_id"].dropna().astype(str))
        print(f"[INFO] {len(elite_user_id_set)} elite user_ids loaded.")

    # --- Load existing output for resume support ---
    if os.path.exists(OUTPUT_PATH):
        existing_df = pd.read_parquet(OUTPUT_PATH)
        done_ids: set[str] = set(existing_df["attorney_user_id"].astype(str))
        print(f"[INFO] Resuming: {len(done_ids)} attorneys already processed.")
    else:
        existing_df = pd.DataFrame(columns=["attorney_user_id", "elite_user_id"])
        done_ids = set()

    # --- Determine attorney_user_id column name ---
    uid_col = None
    for candidate in ("user_id", "attorney_user_id", "twitter_id", "id"):
        if candidate in verified_df.columns:
            uid_col = candidate
            break
    handle_col = None
    for candidate in ("Top Handle", "handle", "screen_name", "username", "twitter_handle"):
        if candidate in verified_df.columns:
            handle_col = candidate
            break

    if uid_col is None:
        print("[WARN] No user_id column found in attorneys file. Cannot collect followings.")
        print("[INFO] Expected one of: user_id, attorney_user_id, twitter_id, id")

    # --- Apply --max-attorneys limit ---
    attorneys_to_process = verified_df
    if args.max_attorneys is not None:
        attorneys_to_process = verified_df.head(args.max_attorneys)

    total = len(attorneys_to_process)
    new_rows: list[dict] = []

    # --- Main collection loop ---
    for i, (_, row) in enumerate(attorneys_to_process.iterrows()):
        handle = str(row[handle_col]) if handle_col and handle_col in row else f"row_{i}"
        try:
            attorney_uid = str(int(float(row[uid_col]))) if uid_col and uid_col in row and pd.notna(row[uid_col]) else None
        except (ValueError, TypeError):
            attorney_uid = None

        # Resume: skip already-done
        if attorney_uid and attorney_uid in done_ids:
            print(f"[{i+1}/{total}] {handle}: already collected — skipping.")
            continue

        if args.dry_run:
            print(f"[DRY-RUN] Would collect following for {handle}")
            continue

        # No user_id → can't call API
        if attorney_uid is None or pd.isna(attorney_uid) or attorney_uid == "nan":
            print(f"[{i+1}/{total}] {handle}: no user_id — skipping.")
            continue

        # No elite ids to intersect against → nothing to collect
        if not elite_user_id_set:
            print(f"[{i+1}/{total}] {handle}: elite_user_id_set empty — skipping collection.")
            continue

        # Fetch following list
        try:
            following_ids = fetch_all_following_ids(attorney_uid, token)
        except Exception as exc:
            print(f"[{i+1}/{total}] {handle}: unexpected error ({exc}) — skipping.")
            continue

        # Intersect with elite set
        elite_hits = [fid for fid in following_ids if fid in elite_user_id_set]
        print(f"[{i+1}/{total}] {handle}: {len(elite_hits)} elite follows")

        for elite_uid in elite_hits:
            new_rows.append({"attorney_user_id": attorney_uid, "elite_user_id": elite_uid})

        # Rate limit sleep (skip after last attorney)
        if i < total - 1:
            print(f"  [rate limit] sleeping {FOLLOWING_RATE_LIMIT_SLEEP}s...")
            time.sleep(FOLLOWING_RATE_LIMIT_SLEEP)

    # --- Merge and save ---
    if new_rows:
        new_df = pd.DataFrame(new_rows, columns=["attorney_user_id", "elite_user_id"])
        merged = pd.concat([existing_df, new_df], ignore_index=True).drop_duplicates()
    else:
        merged = existing_df.copy()

    merged.to_parquet(OUTPUT_PATH, index=False)
    print(f"[INFO] Saved {len(merged)} rows to {OUTPUT_PATH}.")


if __name__ == "__main__":
    main()
