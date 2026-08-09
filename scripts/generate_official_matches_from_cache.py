#!/usr/bin/env python3
"""Generate official account matches using existing Serper cache (no live API calls).

This script sets SERPER_REPLAY=True to avoid live Serper calls and iterates the
entire attorney list, running Stage1 against cached Serper results where available.
It writes two outputs:
- stage1_intermediate_full_from_cache.xlsx (per-candidate rows)
- official_account_matches.xlsx (aggregated per-official-firm counts and sample attorneys)
"""
from pathlib import Path
import sys
import pandas as pd
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def main(sample: int | None = None):
    mp.SERPER_REPLAY = True
    input_path = Path('attorney_list_split.xlsx')
    if not input_path.exists():
        raise FileNotFoundError('attorney_list_split.xlsx not found')
    df = pd.read_excel(input_path)
    if sample is not None:
        df = df.head(sample)

    rows = []
    firm_agg = defaultdict(lambda: {'hits': 0, 'attorneys': set(), 'sample_attorneys': set(), 'official_handle': '', 'official_url': ''})
    credits = [0]
    total = len(df)
    print('Processing', total, 'rows (SERPER_REPLAY=True; using cache only)')
    for i, r in df.iterrows():
        if i % 500 == 0 and i > 0:
            print(f'  {i}/{total}')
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
            if matched_firm:
                fa = firm_agg[matched_firm]
                fa['hits'] += 1
                fa['attorneys'].add(attorney)
                if len(fa['sample_attorneys']) < 5:
                    fa['sample_attorneys'].add(attorney)
                off = mp.OFFICIAL_FIRM_ACCOUNTS.get(matched_firm, {})
                fa['official_handle'] = off.get('handle','')
                fa['official_url'] = off.get('url','')

    out = pd.DataFrame(rows)
    out_path = Path('stage1_intermediate_full_from_cache.xlsx')
    out.to_excel(out_path, index=False)
    print('Wrote', out_path, 'with', len(out), 'rows')

    # build official_account_matches.xlsx
    agg_rows = []
    for firm, info in firm_agg.items():
        agg_rows.append({
            'Official Firm': firm,
            'Official Handle': info.get('official_handle',''),
            'Official URL': info.get('official_url',''),
            'Candidate Hits': info.get('hits',0),
            'Unique Attorneys': len(info.get('attorneys',[])),
            'Sample Attorneys': ', '.join(list(info.get('sample_attorneys',[])))
        })
    agg_df = pd.DataFrame(agg_rows)
    if not agg_df.empty:
        agg_df = agg_df.sort_values('Candidate Hits', ascending=False)
    else:
        # ensure expected columns exist even if empty
        agg_df = pd.DataFrame(columns=['Official Firm', 'Official Handle', 'Official URL', 'Candidate Hits', 'Unique Attorneys', 'Sample Attorneys'])
    agg_df.to_excel('official_account_matches.xlsx', index=False)
    print('Wrote official_account_matches.xlsx with', len(agg_df), 'rows')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample', type=int, default=None, help='Process only first N rows (cache-only)')
    args = parser.parse_args()
    main(sample=args.sample)
