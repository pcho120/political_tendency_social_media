#!/usr/bin/env python3
"""
Generate Stage1 review reports from stage1_only_output.xlsx without calling X API.

Outputs:
 - stage1_candidates_over70.xlsx
 - duplicate_handles_report.xlsx
 - corporate_handle_candidates.xlsx
 - manual_review_sample.xlsx (with clickable hyperlinks)

Uses the _stage1_scored_details field written by match_profiles.build_output_row.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from collections import defaultdict


IN = Path('stage1_only_output.xlsx')
OUT_OVER70 = Path('stage1_candidates_over70.xlsx')
OUT_DUP = Path('duplicate_handles_report.xlsx')
OUT_CORP = Path('corporate_handle_candidates.xlsx')
OUT_SAMPLE = Path('manual_review_sample.xlsx')


def load_stage1():
    if not IN.exists():
        raise FileNotFoundError(f"Stage1 output not found: {IN}")
    df = pd.read_excel(IN)
    return df


def extract_over70(df: pd.DataFrame):
    rows = []
    for _, r in df.iterrows():
        raw = r.get('_stage1_scored_details')
        if pd.isna(raw) or not raw:
            continue
        try:
            details = json.loads(raw)
        except Exception:
            # it may already be a python list
            try:
                details = raw
            except Exception:
                details = []

        for c in details:
            try:
                sc = int(c.get('score') or 0)
            except Exception:
                sc = 0
            if sc >= 70:
                rows.append({
                    'Firm': r.get('Firm') or '',
                    'Attorney Name': r.get('Attorney Name') or '',
                    'Office Location': r.get('x_location') or '',
                    'Law Firm URL': r.get('Profile URL') or '',
                    'Candidate Handle': c.get('handle') or '',
                    'Candidate X URL': f"https://x.com/{(c.get('handle') or '').lstrip('@')}",
                'Candidate Display Name': c.get('display_name') or '',
                'Name Match Source': c.get('name_match_source') or 'NONE',
                    'Serper Snippet': c.get('snippet') or '',
                    'Stage1 Score': sc,
                    'Score Breakdown': c.get('score_breakdown') or '',
                    'Match Status': r.get('match_status') or '',
                })

    out = pd.DataFrame(rows)
    # enforce column order
    cols = ['Firm','Attorney Name','Office Location','Law Firm URL','Candidate Handle','Candidate X URL','Candidate Display Name','Serper Snippet','Stage1 Score','Score Breakdown','Match Status']
    for c in cols:
        if c not in out.columns:
            out[c] = ''
    return out[cols]


def duplicate_report(over70: pd.DataFrame):
    if over70.empty:
        return pd.DataFrame(columns=['Handle','Count','Matched Lawyers','Firms'])
    grp = over70.groupby('Candidate Handle').agg(
        Count=('Candidate Handle','size'),
        Matched_Lawyers=('Attorney Name', lambda x: '; '.join(sorted(set(x)))) ,
        Firms=('Firm', lambda x: '; '.join(sorted(set(x))))
    ).reset_index().rename(columns={'Candidate Handle':'Handle','Matched_Lawyers':'Matched Lawyers'})
    grp = grp.sort_values('Count', ascending=False)
    return grp[['Handle','Count','Matched Lawyers','Firms']]


def corporate_candidates(over70: pd.DataFrame):
    rows = []
    if over70.empty:
        return pd.DataFrame(columns=['Handle','Count','Matched Lawyers','Firms','Reason'])
    grp = over70.groupby('Candidate Handle')
    for handle, g in grp:
        count = len(g)
        reasons = []
        # rule: matched to >=3 lawyers
        if count >= 3:
            reasons.append('matched>=3')
        # heuristics based on handle/display/snippet
        h = (handle or '').lower()
        sample = g.iloc[0]
        dn = (sample['Candidate Display Name'] or '').lower()
        sn = (sample['Serper Snippet'] or '').lower()
        kw_handles = ['firm','law','legal','newsroom','magazine','journal','news','media','recruiting','careers','press','office','attorneys','partners']
        for kw in kw_handles:
            if kw in h:
                reasons.append(f'handle_contains:{kw}')
                break
        kw_disp = ['llp','law firm','attorneys','lawyers','legal','news','journal','magazine']
        for kw in kw_disp:
            if kw in dn:
                reasons.append(f'display_contains:{kw}')
                break
        kw_snip = ['official','official account','law firm','news','journal','magazine','press','recruiting','careers','events','association','society']
        for kw in kw_snip:
            if kw in sn:
                reasons.append(f'snippet_contains:{kw}')
                break
        if reasons:
            rows.append({'Handle':handle,'Count':count,'Matched Lawyers':'; '.join(sorted(set(g['Attorney Name']))),'Firms':'; '.join(sorted(set(g['Firm']))),'Reason':'; '.join(reasons)})
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values('Count', ascending=False)
    return out


def write_manual_sample(over70: pd.DataFrame):
    if over70.empty:
        pd.DataFrame().to_excel(OUT_SAMPLE, index=False)
        return
    sample = over70.sample(n=min(20, len(over70)), random_state=42).reset_index(drop=True)
    # write with pandas then set hyperlinks using openpyxl
    with pd.ExcelWriter(OUT_SAMPLE, engine='openpyxl') as w:
        sample.to_excel(w, index=False, sheet_name='manual_review')
    # post-process to set hyperlinks
    try:
        from openpyxl import load_workbook
        wb = load_workbook(OUT_SAMPLE)
        ws = wb.active
        # find columns
        headers = {cell.value:cell.column for cell in next(ws.iter_rows(min_row=1,max_row=1))}
        cx_col = headers.get('Candidate X URL')
        lf_col = headers.get('Law Firm URL')
        # apply hyperlink style
        for row in range(2, 2 + len(sample)):
            if cx_col:
                cell = ws.cell(row=row, column=cx_col)
                url = cell.value
                if url and str(url).startswith('http'):
                    cell.hyperlink = url
                    cell.style = 'Hyperlink'
            if lf_col:
                cell = ws.cell(row=row, column=lf_col)
                url = cell.value
                if url and str(url).startswith('http'):
                    cell.hyperlink = url
                    cell.style = 'Hyperlink'
        wb.save(OUT_SAMPLE)
    except Exception:
        # best-effort: if openpyxl not available or fails, leave file as-is
        pass


def main():
    df = load_stage1()
    over70 = extract_over70(df)
    over70.to_excel(OUT_OVER70, index=False)
    dup = duplicate_report(over70)
    dup.to_excel(OUT_DUP, index=False)
    corp = corporate_candidates(over70)
    corp.to_excel(OUT_CORP, index=False)
    write_manual_sample(over70)
    print('Wrote:', OUT_OVER70, OUT_DUP, OUT_CORP, OUT_SAMPLE)


if __name__ == '__main__':
    main()
