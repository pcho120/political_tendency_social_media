#!/usr/bin/env python3
"""
Stage2 runner (dry-run safe).

This script prepares for Stage2 (X API) runs without calling the API by default.
It can:
 - validate batch CSVs produced from Stage1
 - check environment variables (TWITTER_BEARER_TOKEN)
 - produce a template output CSV/XLSX with the final schema but placeholder X fields

Usage:
  python scripts/run_stage2.py --batch data/stage2_batches/batch_01.csv --out out/stage2_batch_01.csv

Options:
  --dry-run  (default) : do not call X API; produce placeholder outputs
  --execute            : actually call the X API (NOT implemented here; will error until enabled)

This keeps us safe while preparing for Stage2 execution.
"""
from __future__ import annotations
import argparse
import os
import csv
from pathlib import Path
import sys
import pandas as pd


FINAL_COLUMNS = [
    "Firm",
    "Attorney Name",
    "Office Location",
    "Top Handle",
    "Match Score",
    "Match Status",
    "Firm Mentioned In Bio",
    "Lawyer Mentioned In Bio",
    "Candidate 1",
    "Candidate 2",
    "Candidate 3",
    "X Bio",
    "X Joined Date",
    "X Followers",
    "X Following",
]


def validate_batch(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Batch file not found: {path}")
    df = pd.read_csv(path)
    if 'handle' not in df.columns:
        raise ValueError(f"Batch CSV must contain 'handle' column: {path}")
    return df


def env_check():
    token = os.environ.get('TWITTER_BEARER_TOKEN') or os.environ.get('X_BEARER_TOKEN')
    return bool(token)


def produce_placeholder_outputs(batch_df: pd.DataFrame, out_path: Path, source_stage1: Path | None = None):
    # For each handle create a row with placeholders
    rows = []
    for handle in batch_df['handle'].astype(str):
        rows.append({
            'Firm': '',
            'Attorney Name': '',
            'Office Location': '',
            'Top Handle': handle,
            'Match Score': 0,
            'Match Status': 'candidate',
            'Firm Mentioned In Bio': False,
            'Lawyer Mentioned In Bio': False,
            'Candidate 1': '',
            'Candidate 2': '',
            'Candidate 3': '',
            'X Bio': '',
            'X Joined Date': '',
            'X Followers': '',
            'X Following': '',
        })
    out_df = pd.DataFrame(rows, columns=FINAL_COLUMNS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # choose CSV or Excel by extension
    if out_path.suffix.lower() in ('.xls', '.xlsx'):
        out_df.to_excel(out_path, index=False)
    else:
        out_df.to_csv(out_path, index=False)
    return out_path


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True, help='Path to batch CSV produced from Stage1')
    parser.add_argument('--out', required=False, help='Output path (CSV or XLSX). Default: out/<batchname>_stage2.csv')
    parser.add_argument('--dry-run', dest='dry_run', action='store_true', default=True,
                        help='Do not call X API (default)')
    parser.add_argument('--execute', dest='dry_run', action='store_false', help='Call X API (not implemented)')
    args = parser.parse_args(argv)

    batch_path = Path(args.batch)
    try:
        batch_df = validate_batch(batch_path)
    except Exception as e:
        print('ERROR validating batch:', e, file=sys.stderr)
        return 2

    out_path = Path(args.out) if args.out else Path('out') / (batch_path.stem + '_stage2.csv')

    if args.dry_run:
        print('Running dry-run: producing placeholder Stage2 output for', len(batch_df), 'handles')
        produced = produce_placeholder_outputs(batch_df, out_path)
        print('Wrote placeholder outputs to', produced)
        # Inform about env
        has_token = env_check()
        print('TWITTER/X token present:', has_token)
        if not has_token:
            print('No token found. To run actual Stage2, set TWITTER_BEARER_TOKEN and run with --execute')
        return 0
    else:
        # execute branch - not implemented to avoid accidental API calls
        print('Execute requested but not implemented. To enable, implement X API client and retry.', file=sys.stderr)
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
