#!/usr/bin/env python3
"""Scan dataset quietly and collect 30 false-positive candidates (name matched but corp_flag True).

This script reduces logging and runs until 30 such candidates are found or dataset exhausted.
Writes stage1_false_positive_review_v5.xlsx and stage1_sample_full_audit_v5.xlsx
"""
from pathlib import Path
import json
import pandas as pd
import logging
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from match_profiles import load_input, run_stage1


def main(max_rows=20000):
    # silence noisy logging from match_profiles during large runs
    logging.getLogger('match_profiles').setLevel(logging.WARNING)

    df = load_input(None)
    max_rows = min(max_rows, len(df))
    credits = [0]
    intermediates = []
    false_rows = []

    for idx in range(max_rows):
        row = df.iloc[idx]
        res = run_stage1(row, credits)
        res['_input_index'] = int(idx)
        intermediates.append(res)

        scored = res.get('_scored') or []
        for c in scored:
            try:
                nm = int(c.get('name_match_score') or 0)
                corp = bool(c.get('corp_flag'))
            except Exception:
                continue
            if nm >= 75 and corp:
                false_rows.append({
                    'Firm': res.get('firm'),
                    'First Name': res.get('first'),
                    'Last Name': res.get('last'),
                    'candidate_handle': c.get('handle'),
                    'display_name': c.get('display_name'),
                    'snippet': c.get('snippet'),
                    'name_match_score': nm,
                    'stage1_score': int(c.get('score') or 0),
                    'score_breakdown': c.get('score_breakdown') or '',
                    'corp_reason': c.get('corp_reason') or '',
                })
            if len(false_rows) >= 30:
                break
        if len(false_rows) >= 30:
            break

    out_full = Path('stage1_sample_full_audit_v5.xlsx')
    rows = []
    for r in intermediates:
        rr = r.copy()
        try:
            rr['_scored'] = json.dumps(rr.get('_scored', []), ensure_ascii=False)
        except Exception:
            rr['_scored'] = ''
        rows.append(rr)
    pd.DataFrame(rows).to_excel(out_full, index=False)

    out_fp = Path('stage1_false_positive_review_v5.xlsx')
    pd.DataFrame(false_rows[:30]).to_excel(out_fp, index=False)

    print('Wrote', out_full, 'rows=', len(rows))
    print('Wrote', out_fp, 'rows=', len(false_rows[:30]))
    print('Serper calls used (approx):', credits[0])


if __name__ == '__main__':
    main()
