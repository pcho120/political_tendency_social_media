#!/usr/bin/env python3
"""Collect false-positive candidates from existing Stage1 audit .xlsx files in repo.

This scans known audit files (stage1_sample_*.xlsx, stage1_score_audit.xlsx, etc.),
parses the _scored or _stage1_scored_details column (JSON/list), and extracts
entries where name_match_score >= 75 and corp_flag is True. Writes up to 30 rows
to stage1_false_positive_review_v3.xlsx.
"""
from pathlib import Path
import json
import pandas as pd
import ast


def parse_scored(cell):
    if cell is None:
        return []
    if isinstance(cell, list):
        return cell
    if isinstance(cell, str):
        s = cell.strip()
        if not s:
            return []
        # try json
        try:
            return json.loads(s)
        except Exception:
            try:
                return ast.literal_eval(s)
            except Exception:
                return []
    return []


def main():
    patterns = [
        'stage1_sample_*.xlsx',
        'stage1_score_audit.xlsx',
        'stage1_validation_audit.xlsx',
        'stage1_sample_100_output*.xlsx',
        'stage1_only_output.xlsx',
    ]
    files = []
    for p in patterns:
        files.extend(sorted(Path('.').glob(p)))

    rows = []
    for f in files:
        try:
            df = pd.read_excel(f)
        except Exception:
            continue
        scored_col = None
        for c in ['_scored', '_stage1_scored_details', '_scored_details']:
            if c in df.columns:
                scored_col = c
                break
        if not scored_col:
            # try fallback column names
            for c in df.columns:
                if isinstance(c, str) and 'scor' in c.lower():
                    scored_col = c
                    break
        if not scored_col:
            continue

        for _, r in df.iterrows():
            cell = r.get(scored_col)
            scored = parse_scored(cell)
            for c in scored:
                try:
                    nm = int(c.get('name_match_score') or 0)
                    corp = bool(c.get('corp_flag'))
                except Exception:
                    continue
                if nm >= 75 and corp:
                    rows.append({
                        'source_file': str(f),
                        'Firm': r.get('Firm') if 'Firm' in r else r.get('firm'),
                        'First Name': r.get('First Name') if 'First Name' in r else r.get('first'),
                        'Last Name': r.get('Last Name') if 'Last Name' in r else r.get('last'),
                        'candidate_handle': c.get('handle'),
                        'display_name': c.get('display_name'),
                        'snippet': c.get('snippet'),
                        'name_match_score': nm,
                        'stage1_score': int(c.get('score') or 0),
                        'score_breakdown': c.get('score_breakdown') or '',
                        'corp_reason': c.get('corp_reason') or '',
                    })
                if len(rows) >= 30:
                    break
            if len(rows) >= 30:
                break
        if len(rows) >= 30:
            break

    out = Path('stage1_false_positive_review_v3.xlsx')
    pd.DataFrame(rows[:30]).to_excel(out, index=False)
    print('Wrote', out, 'rows=', len(rows[:30]))


if __name__ == '__main__':
    main()
