#!/usr/bin/env python3
"""Update stage1_sample_official_test.xlsx official_filtered counts using
stage1_intermediate_candidates.xlsx (per-candidate rows).
"""
from pathlib import Path
import pandas as pd


def main(sample_path='stage1_sample_official_test.xlsx', intermediate_path='stage1_intermediate_candidates.xlsx'):
    sp = Path(sample_path)
    ip = Path(intermediate_path)
    if not sp.exists():
        raise FileNotFoundError(f"Sample file not found: {sample_path}")
    if not ip.exists():
        raise FileNotFoundError(f"Intermediate file not found: {intermediate_path}")

    samp = pd.read_excel(sp)
    inter = pd.read_excel(ip)

    # Build simple mapping: match intermediate rows to sample rows by firm+first+last tokens
    # Sample has columns 'firm','first','last' lower/trimmed
    def key_from_sample(r):
        return (str(r.get('firm') or '').strip().lower(), str(r.get('first') or '').strip().lower(), str(r.get('last') or '').strip().lower())

    samp_keys = [key_from_sample(r) for _, r in samp.iterrows()]

    # Prepare normalized attorney name tokens in intermediate
    inter['attorney_norm'] = inter['Attorney'].fillna('').astype(str).str.lower()
    # For each sample row, count matches where intermediate.attorney_norm contains both first and last
    counts_off = []
    for i, r in samp.iterrows():
        firm, first, last = key_from_sample(r)
        if not first and not last:
            counts_off.append(0)
            continue
        # filter by firm must include firm token if available
        mask = inter['attorney_norm'].str.contains(first) & inter['attorney_norm'].str.contains(last)
        subset = inter[mask]
        # official match if Handle In Official or URL In Official is True
        count = int(((subset['Handle In Official'] == True) | (subset['URL In Official'] == True)).sum())
        counts_off.append(count)

    samp['official_filtered'] = counts_off
    out_path = 'stage1_sample_official_test_updated.xlsx'
    samp.to_excel(out_path, index=False)
    print('Wrote', out_path, 'with updated official_filtered counts')


if __name__ == '__main__':
    main()
