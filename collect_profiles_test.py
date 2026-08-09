#!/usr/bin/env python3
"""
collect_profiles_test.py

Batch fetch X (Twitter) user profiles for attorneys listed in
attorney_handles_linkedin.xlsx where linkedin_confirmed == 1.

Usage:
  python collect_profiles_test.py            # all 1882
  python collect_profiles_test.py --sample 5  # first 5 batches (500 handles)

Saves output to attorney_profiles_test.xlsx
"""
import argparse
import math
import os
import sys
import time
from typing import List

import pandas as pd
import requests

from api_keys import TWITTER_BEARER_TOKEN


INPUT_FN = "attorney_handles_linkedin.xlsx"
OUTPUT_FN = "attorney_profiles_test.xlsx"
BATCH_SIZE = 100


def clean_handle(h: str) -> str:
    if pd.isna(h):
        return ""
    h = str(h).strip()
    if h.startswith("@"):
        return h[1:]
    return h


def load_input() -> pd.DataFrame:
    df = pd.read_excel(INPUT_FN)
    # filter linkedin_confirmed == 1
    df = df[df.get("linkedin_confirmed") == 1].reset_index(drop=True)
    return df


def prepare_output_df(input_df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "Firm",
        "First Name",
        "Last Name",
        "Top Handle",
        "x_id",
        "x_name",
        "x_username",
        "bio",
        "location",
        "joined_date",
        "followers_count",
        "following_count",
        "tweet_count",
        "listed_count",
        "media_count",
        "profile_fetched",
    ]
    out = input_df[["Firm", "First Name", "Last Name", "Top Handle"]].copy()
    for c in cols[4:]:
        out[c] = pd.NA
    return out


def chunked(iterable: List[str], size: int):
    for i in range(0, len(iterable), size):
        yield i, iterable[i : i + size]


def fetch_batch(batch: List[str]):
    params = {
        "usernames": ",".join(batch),
        "user.fields": "description,created_at,public_metrics,location",
    }
    headers = {"Authorization": f"Bearer {TWITTER_BEARER_TOKEN}"}
    try:
        resp = requests.get(
            "https://api.x.com/2/users/by",
            params=params,
            headers=headers,
            timeout=20,
        )
    except requests.RequestException as e:
        print("Request failed:", e)
        return None, None, None

    if resp.status_code == 401:
        print("Invalid Bearer Token")
        sys.exit(1)
    if resp.status_code == 429:
        # sleep and retry once
        time.sleep(60)
        resp = requests.get(
            "https://api.x.com/2/users/by",
            params=params,
            headers=headers,
            timeout=20,
        )
        if resp.status_code == 429:
            print("Rate limited (429) after retry")
            sys.exit(1)

    if not resp.ok:
        print(f"HTTP {resp.status_code}: {resp.text}")
        sys.exit(1)

    data = resp.json()
    users = {u["username"].lower(): u for u in data.get("data", [])}
    errors = data.get("errors", [])
    not_found = set()
    for e in errors:
        # errors may include 'value' or 'username'
        val = e.get("value") or e.get("username")
        if val:
            not_found.add(str(val).lstrip("@").lower())
    return users, not_found, data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=None, help="number of batches to run")
    args = parser.parse_args()

    if not os.path.exists(INPUT_FN):
        print(f"Input file not found: {INPUT_FN}")
        sys.exit(1)

    input_df = load_input()
    handles = input_df["Top Handle"].fillna("").astype(str).apply(clean_handle).tolist()
    total_handles = len(handles)
    total_batches = math.ceil(total_handles / BATCH_SIZE)

    STRING_COLS = ["x_id", "x_name", "x_username", "bio", "location", "joined_date"]
    NUM_COLS = ["followers_count", "following_count", "tweet_count", "listed_count", "media_count"]

    if os.path.exists(OUTPUT_FN):
        out_df = pd.read_excel(OUTPUT_FN)
        for c in STRING_COLS + NUM_COLS + ["profile_fetched"]:
            if c in out_df.columns:
                out_df[c] = out_df[c].astype(object)
    else:
        out_df = prepare_output_df(input_df)

    # ensure index alignment
    out_df = out_df.reset_index(drop=True)

    fetched_count = 0
    notfound_count = 0

    for bidx, batch in chunked(handles, BATCH_SIZE):
        batch_no = bidx // BATCH_SIZE + 1
        if args.sample is not None and batch_no > args.sample:
            break

        # Check resume: if all handles in this slice have profile_fetched not null, skip
        slice_idx = range(bidx, min(bidx + BATCH_SIZE, total_handles))
        existing = out_df.loc[slice_idx, "profile_fetched"]
        if existing.notna().all():
            print(f"[batch {batch_no}/{total_batches}] handles {bidx+1}-{min(bidx+BATCH_SIZE,total_handles)} — already fetched, skipping")
            continue

        users, not_found, raw = fetch_batch(batch)
        if users is None and not_found is None:
            print("Skipping batch due to request failure")
            continue

        got = 0
        for i, h in enumerate(batch):
            idx = bidx + i
            lh = h.lower()
            if users and lh in users:
                u = users[lh]
                out_df.at[idx, "x_id"] = u.get("id")
                out_df.at[idx, "x_name"] = u.get("name")
                out_df.at[idx, "x_username"] = u.get("username")
                out_df.at[idx, "bio"] = u.get("description")
                out_df.at[idx, "location"] = u.get("location")
                out_df.at[idx, "joined_date"] = u.get("created_at")
                pm = u.get("public_metrics") or {}
                out_df.at[idx, "followers_count"] = pm.get("followers_count")
                out_df.at[idx, "following_count"] = pm.get("following_count")
                out_df.at[idx, "tweet_count"] = pm.get("tweet_count")
                out_df.at[idx, "listed_count"] = pm.get("listed_count")
                # media_count may not exist in public_metrics; set if present
                out_df.at[idx, "media_count"] = pm.get("media_count")
                out_df.at[idx, "profile_fetched"] = True
                got += 1
            else:
                # not found
                out_df.at[idx, "profile_fetched"] = False
                notfound_count += 1

        fetched_count += got
        print(f"[batch {batch_no}/{total_batches}] handles {bidx+1}-{min(bidx+BATCH_SIZE,total_handles)} — got {got} profiles")

        # Save after each batch so resume works
        out_df.to_excel(OUTPUT_FN, index=False)

    print(f"Done. total fetched: {fetched_count}, total not found: {notfound_count}")


if __name__ == "__main__":
    main()
