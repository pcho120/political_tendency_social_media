#!/usr/bin/env python3
"""
Add a `bio_mention` column to attorney_profiles_test.xlsx using the provided logic,
save the file, and print a summary: total rows, rows with bio, rows with mention.

Usage: python3 scripts/add_bio_mention.py
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd


def check_bio(row: pd.Series) -> str:
    bio = str(row['bio']) if pd.notna(row['bio']) else ''
    firm = str(row['Firm']) if pd.notna(row['Firm']) else ''

    if not bio or bio == 'nan':
        return ''

    mentioned = []
    bio_lower = bio.lower()

    if 'lawyer' in bio_lower:
        mentioned.append('lawyer')
    if 'attorney' in bio_lower:
        mentioned.append('attorney')

    # firm: first word longer than 4 chars, skip 'and','the','&'
    firm_words = [w for w in firm.split() if len(w) > 4 and w.lower() not in ('and', 'the', '&')]
    for word in firm_words:
        if word.lower() in bio_lower:
            mentioned.append(firm)
            break

    if mentioned:
        # preserve order and dedupe
        return 'mentioned ' + ', '.join(dict.fromkeys(mentioned))
    return ''


def main() -> int:
    path = Path(__file__).resolve().parents[1] / 'attorney_profiles_test.xlsx'
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2

    df = pd.read_excel(path)

    # Ensure expected columns exist; if not, create empty ones to avoid KeyError
    if 'bio' not in df.columns:
        df['bio'] = ''
    if 'Firm' not in df.columns:
        df['Firm'] = ''

    total_rows = len(df)
    # Apply the check_bio function row-wise
    df['bio_mention'] = df.apply(check_bio, axis=1)

    # Count rows with bio (non-empty and not literal 'nan')
    def has_bio(val) -> bool:
        if pd.isna(val):
            return False
        s = str(val)
        return bool(s and s != 'nan')

    rows_with_bio = sum(1 for v in df['bio'] if has_bio(v))
    rows_with_mention = sum(1 for v in df['bio_mention'] if v and str(v).strip())

    # Save back to the same file (overwrite)
    df.to_excel(path, index=False)

    # Print summary
    print(f"Updated file: {path}")
    print(f"Total rows: {total_rows}")
    print(f"Rows with bio: {rows_with_bio}")
    print(f"Rows with mention: {rows_with_mention}")

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
