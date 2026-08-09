#!/usr/bin/env python3
"""Run Stage1 for the first N rows and export intermediate candidate-level data.

This script calls match_profiles.run_stage1 directly for a sample of input rows
and writes stage1_intermediate_candidates.xlsx with per-candidate normalized
handles/urls and official-list membership flags.
"""
from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def main(sample=100, input_path='attorney_list_split.xlsx'):
    p = Path(input_path)
    if not p.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    df = pd.read_excel(p).head(sample)

    rows = []
    credits = [0]
    for _, r in df.iterrows():
        res = mp.run_stage1(r, credits)
        scored = res.get('_scored') or []
        attorney = r.get('Attorney Name') or r.get('Attorney') or f"{r.get('First Name','')} {r.get('Last Name','') }".strip()
        firm = r.get('Firm') or ''
        for c in scored:
            raw_handle = c.get('handle') or ''
            raw_url = c.get('candidate_url') or c.get('url') or ''
            nh = mp._normalize_handle(raw_handle)
            nu = mp._normalize_url(raw_url)
            in_off_handle = bool(nh and nh in mp.OFFICIAL_HANDLES_MAP)
            in_off_url = bool(nu and nu in mp.OFFICIAL_URLS_MAP)
            matched_firm = mp.OFFICIAL_HANDLES_MAP.get(nh) if in_off_handle else (mp.OFFICIAL_URLS_MAP.get(nu) if in_off_url else '')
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

    out = pd.DataFrame(rows)
    out.to_excel('stage1_intermediate_candidates.xlsx', index=False)
    print('Wrote stage1_intermediate_candidates.xlsx with', len(out), 'rows')


if __name__ == '__main__':
    main()
