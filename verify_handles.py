"""Verify attorney X handles via X API v2.

Reads attorney_x_handles.xlsx, looks up each non-empty Top Handle via
GET /2/users/by?usernames=... (batches of 100), saves verified results.

Usage:
    python3 verify_handles.py

Requires: api_keys.py with TWITTER_BEARER_TOKEN set.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import requests

try:
    from api_keys import TWITTER_BEARER_TOKEN
except ImportError:
    print("ERROR: api_keys.py not found.", file=sys.stderr)
    sys.exit(1)

INPUT_PATH = Path("attorney_x_handles.xlsx")
OUTPUT_PATH = Path("attorney_handles_verified.xlsx")
X_API_BASE = "https://api.twitter.com/2"
BATCH_SIZE = 100          # max usernames per /users/by request
REQUEST_TIMEOUT = 20
RATE_LIMIT_PAUSE = 1.0    # seconds between batches (conservative)

OUTPUT_COLS = [
    "Firm", "First Name", "Last Name", "Top Handle",
    "X_user_id", "X_name", "X_description", "X_followers_count",
    "Verified", "Verify_reason",
]


def _write_empty_output() -> None:
    """Write OUTPUT_PATH with correct columns and no rows."""
    pd.DataFrame(columns=OUTPUT_COLS).to_excel(OUTPUT_PATH, index=False)
    print(f"Wrote empty {OUTPUT_PATH}.")


def _make_empty_row(handle: str, reason: str) -> dict:
    return {
        "Top Handle": handle,
        "X_user_id": None,
        "X_name": None,
        "X_description": None,
        "X_followers_count": None,
        "Verified": False,
        "Verify_reason": reason,
    }


def _fetch_batch(handles: list[str]) -> requests.Response:
    """Call GET /2/users/by for a batch of up to 100 handles."""
    url = f"{X_API_BASE}/users/by"
    params = {
        "usernames": ",".join(h.lstrip("@") for h in handles),
        "user.fields": "id,name,description,public_metrics",
    }
    headers = {"Authorization": f"Bearer {TWITTER_BEARER_TOKEN}"}
    return requests.get(url, params=params, headers=headers,
                        timeout=REQUEST_TIMEOUT)


def _verify_batch(
    handles: list[str], last_names: list[str]
) -> tuple[list[dict], str]:
    """Look up one batch via X API v2.

    Returns (results, status) where status is "ok" or "auth_error".
    """
    resp = _fetch_batch(handles)

    if resp.status_code in (401, 403):
        print(
            f"ERROR: X API auth failed (HTTP {resp.status_code}). "
            "Check TWITTER_BEARER_TOKEN in api_keys.py.",
            file=sys.stderr,
        )
        return [_make_empty_row(h, "auth_error") for h in handles], "auth_error"

    if resp.status_code == 429:
        print("Rate-limited (HTTP 429). Sleeping 60s and retrying once…",
              file=sys.stderr)
        time.sleep(60)
        resp = _fetch_batch(handles)
        if resp.status_code == 429:
            print("Still rate-limited after retry. Marking batch as rate_limited.",
                  file=sys.stderr)
            return [_make_empty_row(h, "rate_limited") for h in handles], "ok"

    if not resp.ok:
        print(
            f"HTTP error {resp.status_code} for batch. Marking as api_error.",
            file=sys.stderr,
        )
        return [_make_empty_row(h, "api_error") for h in handles], "ok"

    payload = resp.json()
    found: dict[str, dict] = {
        u["username"].lower(): u for u in payload.get("data", [])
    }

    results: list[dict] = []
    for handle, last_name in zip(handles, last_names):
        key = handle.lstrip("@").lower()
        user = found.get(key)
        if user:
            pm = user.get("public_metrics", {})
            x_name = user.get("name", "")
            verify_reason = (
                "name_match"
                if last_name and last_name.lower() in x_name.lower()
                else "no_name_match"
            )
            results.append({
                "Top Handle": handle,
                "X_user_id": user.get("id"),
                "X_name": x_name,
                "X_description": user.get("description", ""),
                "X_followers_count": pm.get("followers_count"),
                "Verified": True,
                "Verify_reason": verify_reason,
            })
        else:
            results.append(_make_empty_row(handle, "not_found"))

    return results, "ok"


def main() -> None:
    dry_run = "YOUR_" in TWITTER_BEARER_TOKEN
    if dry_run:
        print(
            "WARNING: TWITTER_BEARER_TOKEN looks like a placeholder. "
            "Running in dry-run mode; all rows will be marked Verified=False.",
            file=sys.stderr,
        )

    # Graceful exit when input file is missing
    if not INPUT_PATH.exists():
        print(f"WARNING: {INPUT_PATH} not found. Writing empty output.",
              file=sys.stderr)
        _write_empty_output()
        sys.exit(0)

    df = pd.read_excel(INPUT_PATH)

    if "Top Handle" not in df.columns:
        print("WARNING: 'Top Handle' column not found. Writing empty output.",
              file=sys.stderr)
        _write_empty_output()
        sys.exit(0)

    df["Top Handle"] = df["Top Handle"].fillna("").astype(str).str.strip()
    handle_mask = df["Top Handle"] != ""
    handle_rows = df[handle_mask].copy()

    if handle_rows.empty:
        print("No handles to verify. Writing empty output.")
        _write_empty_output()
        sys.exit(0)

    print(f"Verifying {len(handle_rows)} handles from {INPUT_PATH}…")

    last_name_col = "Last Name" if "Last Name" in df.columns else None
    handles_list = handle_rows["Top Handle"].tolist()
    last_names_list = (
        handle_rows[last_name_col].fillna("").astype(str).tolist()
        if last_name_col
        else [""] * len(handles_list)
    )

    verify_map: dict[str, dict] = {}
    auth_failed = False

    for start in range(0, len(handles_list), BATCH_SIZE):
        batch_handles = handles_list[start : start + BATCH_SIZE]
        batch_lnames = last_names_list[start : start + BATCH_SIZE]
        batch_num = start // BATCH_SIZE + 1
        print(f"  Batch {batch_num}: {len(batch_handles)} handles…")

        if dry_run:
            for h in batch_handles:
                verify_map[h.lstrip("@").lower()] = _make_empty_row(h, "dry_run")
            continue

        results, status = _verify_batch(batch_handles, batch_lnames)
        for r in results:
            verify_map[r["Top Handle"].lstrip("@").lower()] = r

        if status == "auth_error":
            auth_failed = True
            # Mark all remaining handles as auth_error and stop
            for h in handles_list[start + len(batch_handles) :]:
                verify_map[h.lstrip("@").lower()] = _make_empty_row(h, "auth_error")
            break

        if start + BATCH_SIZE < len(handles_list):
            time.sleep(RATE_LIMIT_PAUSE)

    # Attach verified columns to the full dataframe (all rows, not just handle rows)
    for col in ("X_user_id", "X_name", "X_description", "X_followers_count"):
        df[col] = None
    df["Verified"] = False
    df["Verify_reason"] = ""

    for idx, row in df[handle_mask].iterrows():
        key = row["Top Handle"].lstrip("@").lower()
        r = verify_map.get(key)
        if r:
            for col in ("X_user_id", "X_name", "X_description",
                        "X_followers_count", "Verified", "Verify_reason"):
                df.at[idx, col] = r.get(col)

    # Reorder: OUTPUT_COLS first, then any extra columns from original df
    present = [c for c in OUTPUT_COLS if c in df.columns]
    extras = [c for c in df.columns if c not in OUTPUT_COLS]
    df = df[present + extras]

    df.to_excel(OUTPUT_PATH, index=False)
    print(f"Saved {len(df)} rows to {OUTPUT_PATH}.")

    if auth_failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
