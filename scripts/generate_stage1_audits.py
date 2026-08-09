#!/usr/bin/env python3
"""Produce Stage1 audit spreadsheets and a false-positive review sample (30 rows).

Usage: python3 scripts/generate_stage1_audits.py [max_rows]
"""
from pathlib import Path
import json
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from match_profiles import load_input, run_stage1


def main(max_rows: int = 1000):
    df = load_input(None)
    df = df.head(max_rows)
    credits = [0]
    intermediates = []
    false_rows = []

    for idx, row in df.iterrows():
        res = run_stage1(row, credits)
        # attach original index for traceability
        res['_input_index'] = int(idx)
        intermediates.append(res)

        # inspect scored candidates for false positives (name matched but corp_flag True)
        scored = res.get('_scored') or []
        for c in scored:
            try:
                if int(c.get('name_match_score') or 0) >= 75 and c.get('corp_flag'):
                    false_rows.append({
                        'Firm': res.get('firm'),
                        'First Name': res.get('first'),
                        'Last Name': res.get('last'),
                        'candidate_handle': c.get('handle'),
                        'display_name': c.get('display_name'),
                        'snippet': c.get('snippet'),
                        'name_match_score': int(c.get('name_match_score') or 0),
                        'stage1_score': int(c.get('score') or 0),
                        'score_breakdown': c.get('score_breakdown'),
                        'corp_reason': c.get('corp_reason') or '',
                    })
            except Exception:
                continue
            if len(false_rows) >= 30:
                break
        if len(false_rows) >= 30:
            break

    # Write full Stage1 audit (intermediates)
    out_full = Path('stage1_sample_full_audit.xlsx')
    # Convert intermediates to DataFrame; store _scored as JSON string for inspection
    rows = []
    for r in intermediates:
        row = r.copy()
        try:
            row['_scored'] = json.dumps(row.get('_scored', []), ensure_ascii=False)
        except Exception:
            row['_scored'] = ''
        rows.append(row)
    pd.DataFrame(rows).to_excel(out_full, index=False)

    # Write false-positive review file (up to 30 rows)
    out_fp = Path('stage1_false_positive_review_v3.xlsx')
    pd.DataFrame(false_rows[:30]).to_excel(out_fp, index=False)

    print('Wrote', out_full, 'rows=', len(rows))
    print('Wrote', out_fp, 'rows=', len(false_rows[:30]))
    print('Serper calls used (approx):', credits[0])


if __name__ == '__main__':
    max_rows = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    main(max_rows)
