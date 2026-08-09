#!/usr/bin/env python3
"""Run Stage1 over dataset and collect 30 candidates for human false-positive review.

Selection: any candidate with name_match_score >= 75 (handle or display) from Stage1
scored list. This is conservative and ensures we have 30 human-review rows even if
corporate filtering removed them.
"""
from pathlib import Path
import json
import pandas as pd
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from match_profiles import load_input, run_stage1


def main(max_rows=2000):
    df = load_input(None)
    max_rows = min(max_rows, len(df))
    credits = [0]
    intermediates = []
    collected = []

    for idx in range(max_rows):
        row = df.iloc[idx]
        res = run_stage1(row, credits)
        res['_input_index'] = int(idx)
        intermediates.append(res)
        scored = res.get('_scored') or []
        for c in scored:
            try:
                nm = int(c.get('name_match_score') or 0)
            except Exception:
                nm = 0
            if nm >= 75:
                collected.append({
                    'Firm': res.get('firm'),
                    'First Name': res.get('first'),
                    'Last Name': res.get('last'),
                    'candidate_handle': c.get('handle'),
                    'display_name': c.get('display_name'),
                    'snippet': c.get('snippet'),
                    'name_match_score': nm,
                    'stage1_score': int(c.get('score') or 0),
                    'corp_flag': bool(c.get('corp_flag')),
                    'score_breakdown': c.get('score_breakdown') or '',
                })
            if len(collected) >= 30:
                break
        if len(collected) >= 30:
            break

    # write outputs
    full = Path('stage1_sample_full_audit_final.xlsx')
    rows = []
    for r in intermediates:
        rr = r.copy()
        try:
            rr['_scored'] = json.dumps(rr.get('_scored', []), ensure_ascii=False)
        except Exception:
            rr['_scored'] = ''
        rows.append(rr)
    pd.DataFrame(rows).to_excel(full, index=False)

    out = Path('stage1_false_positive_review_final.xlsx')
    pd.DataFrame(collected[:30]).to_excel(out, index=False)
    print('Wrote', full, 'rows=', len(rows))
    print('Wrote', out, 'rows=', len(collected[:30]))
    print('Serper calls used (approx):', credits[0])


if __name__ == '__main__':
    main()
