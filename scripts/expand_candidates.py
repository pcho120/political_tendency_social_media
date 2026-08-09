"""Expand 'All Candidates' from attorney_x_handles.xlsx into row-per-candidate CSV.

Outputs:
- data/candidates.csv with columns [attorney_id, full_name, firm, office_city, query, candidate_handle, source, score_features]

This is a lightweight extractor that turns the comma-separated 'All Candidates'
column into one row per candidate. 'query' is left empty unless candidate_search
queries exist; 'source' is set to 'all_candidates'.
"""
import pandas as pd
from pathlib import Path

DATA = Path('data')
DATA.mkdir(exist_ok=True)

def main():
    src = Path('attorney_x_handles.xlsx')
    if not src.exists():
        print('attorney_x_handles.xlsx not found; run x_test.py first')
        return
    df = pd.read_excel(src)
    rows = []
    for idx, r in df.iterrows():
        aid = idx + 1
        full = f"{r.get('First Name','') or ''} {r.get('Last Name','') or ''}".strip()
        firm = r.get('Firm')
        office = ''
        allc = r.get('All Candidates')
        if not isinstance(allc, str) or not allc.strip():
            continue
        # split by comma and/or pipe
        parts = [p.strip() for p in allc.replace('|',',').split(',') if p.strip()]
        for p in parts:
            rows.append({
                'attorney_id': aid,
                'full_name': full,
                'firm': firm,
                'office_city': office,
                'query': '',
                'candidate_handle': p,
                'source': 'all_candidates',
                'score_features': ''
            })

    outp = DATA / 'candidates.csv'
    pd.DataFrame(rows).to_csv(outp, index=False)
    print(f'Wrote {len(rows):,} candidate rows to {outp}')


if __name__ == '__main__':
    main()
