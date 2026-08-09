#!/usr/bin/env python3
"""Audit Official Firm Account lookup behavior.

Produces reports requested by reviewer to diagnose why official_filtered is 0.

Uses stage1_sample_official_test.xlsx (generated previously) as candidates source.
"""
from pathlib import Path
import json
import pandas as pd
from collections import Counter

import match_profiles as mp


def safe_load_official(path='firm_account.xlsx'):
    mp.load_official_firm_accounts(path)
    # return maps
    return mp.OFFICIAL_FIRM_ACCOUNTS, mp.OFFICIAL_HANDLES_MAP, mp.OFFICIAL_URLS_MAP


def parse_stage1_sample(path='stage1_sample_official_test.xlsx'):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Stage1 sample file not found: {path}")
    df = pd.read_excel(p)
    rows = []
    for _, r in df.iterrows():
        # _scored may be JSON string or python list
        raw = r.get('_scored')
        if pd.isna(raw) or not raw:
            continue
        try:
            scored = json.loads(raw)
        except Exception:
            # maybe it's already a list-like string representation
            try:
                scored = eval(raw)
            except Exception:
                scored = []
        for c in scored:
            rows.append({'Attorney': r.get('Attorney Name') or r.get('Attorney') or r.get('first') or '',
                         'candidate': c})
    return rows


def normalize_candidate(cand):
    handle = (cand.get('handle') or '')
    url = (cand.get('candidate_url') or cand.get('url') or '')
    nh = mp._normalize_handle(handle)
    nu = mp._normalize_url(url)
    return handle, url, nh, nu


def main():
    # 1. load official
    OFF_ACCTS, OFF_HANDLES, OFF_URLS = safe_load_official()
    total_firms = len(OFF_ACCTS)
    total_handles = len(OFF_HANDLES)
    total_urls = len(OFF_URLS)

    print('=== Official dataset summary ===')
    print('Total firms loaded:', total_firms)
    print('Total handles loaded:', total_handles)
    print('Total URLs loaded:', total_urls)

    # 2. first 20 official handles
    first20 = []
    for i, (firm, v) in enumerate(OFF_ACCTS.items()):
        if i >= 20:
            break
        first20.append({'Firm': firm, 'Official Handle': v.get('handle',''), 'Official URL': v.get('url','')})
    df_first20 = pd.DataFrame(first20)
    df_first20.to_excel('official_first20.xlsx', index=False)

    # 3. candidate-level report
    parsed = parse_stage1_sample()
    out_rows = []
    counts = Counter()
    reasons_counter = Counter()

    for entry in parsed:
        attorney = entry['Attorney']
        cand = entry['candidate']
        raw_handle, raw_url, nh, nu = normalize_candidate(cand)
        matched_handle = ''
        matched_url = ''
        matched_firm = ''
        official_match = False
        reason = ''

        if not OFF_ACCTS:
            reason = 'firm_account.xlsx not loaded'
            reasons_counter[reason] += 1
        else:
            if nh and nh in OFF_HANDLES:
                matched_firm = OFF_HANDLES.get(nh,'')
                matched_handle = OFF_ACCTS.get(matched_firm,{}).get('handle','')
                matched_url = OFF_ACCTS.get(matched_firm,{}).get('url','')
                official_match = True
            if not official_match and nu and nu in OFF_URLS:
                matched_firm = OFF_URLS.get(nu,'')
                matched_handle = OFF_ACCTS.get(matched_firm,{}).get('handle','')
                matched_url = OFF_ACCTS.get(matched_firm,{}).get('url','')
                official_match = True

            if not official_match:
                # classify failure reason and record a human-readable reason string
                rr = []
                if not nh and raw_handle:
                    reasons_counter['Handle normalization mismatch'] += 1
                    rr.append('handle_normalization_mismatch')
                elif not raw_handle:
                    reasons_counter['Candidate handle missing'] += 1
                    rr.append('candidate_handle_missing')
                else:
                    # handle present but not in official list
                    rr.append('handle_not_in_official_list')
                if not nu and raw_url:
                    reasons_counter['URL normalization mismatch'] += 1
                    rr.append('url_normalization_mismatch')
                elif not raw_url:
                    reasons_counter['Candidate URL missing'] += 1
                    rr.append('candidate_url_missing')
                else:
                    # url present but not in official list
                    rr.append('url_not_in_official_list')
                if not raw_handle and not raw_url:
                    reasons_counter['Candidate handle and URL missing'] += 1
                reason = "; ".join(rr)

        out_rows.append({
            'Attorney': attorney,
            'Candidate Handle': raw_handle,
            'Candidate URL': raw_url,
            'Normalized Candidate Handle': nh,
            'Normalized Candidate URL': nu,
            'Matched Official Handle': matched_handle,
            'Matched Official URL': matched_url,
            'Matched Firm': matched_firm,
            'Official Match': 'YES' if official_match else 'NO',
            'Official Reject Reason': reason,
        })

        counts['candidates_checked'] += 1
        if official_match:
            # determine by which method
            mh = bool(matched_handle)
            mu = bool(matched_url)
            if mh and mu:
                counts['matched_both'] += 1
            elif mh:
                counts['matched_handle'] += 1
            elif mu:
                counts['matched_url'] += 1
        else:
            counts['not_matched'] += 1

    df_out = pd.DataFrame(out_rows)
    df_out.to_excel('official_lookup_candidates.xlsx', index=False)

    # 4. summary
    summary = {
        'Candidates checked': counts.get('candidates_checked',0),
        'Matched by Handle': counts.get('matched_handle',0),
        'Matched by URL': counts.get('matched_url',0),
        'Matched by Both': counts.get('matched_both',0),
        'Not Matched': counts.get('not_matched',0),
    }
    print('\n=== Official Lookup Summary ===')
    for k,v in summary.items():
        print(f"{k}: {v}")

    # 5. failure reasons breakdown
    print('\n=== Official Lookup Failure Reasons ===')
    for k,v in reasons_counter.items():
        print(f"{k}: {v}")

    # save summary
    pd.DataFrame([summary]).to_excel('official_lookup_summary.xlsx', index=False)
    pd.DataFrame(list(reasons_counter.items()), columns=['Reason','Count']).to_excel('official_lookup_failure_reasons.xlsx', index=False)

    print('\nWrote files: official_first20.xlsx, official_lookup_candidates.xlsx, official_lookup_summary.xlsx, official_lookup_failure_reasons.xlsx')


if __name__ == '__main__':
    main()
