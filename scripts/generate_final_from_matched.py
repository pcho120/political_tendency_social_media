"""Generate final Excel outputs from attorney_profiles_matched.xlsx without calling Serper.

Creates:
 - attorney_profiles_with_reviews.xlsx (test mode, keeps review rows)
 - attorney_profiles_final.xlsx (prod mode, drops review rows)

This reuses the pipeline's finalization logic but runs offline against the existing
matched file so you can inspect outputs immediately.
"""
from pathlib import Path
import pandas as pd

INPUT = Path('attorney_profiles_matched.xlsx')
OUT_TEST = Path('attorney_profiles_with_reviews.xlsx')
OUT_PROD = Path('attorney_profiles_final.xlsx')

FINAL_COLUMNS = [
    "Firm",
    "Attorney Name",
    "Office Location",
    "Top Handle",
    "Match Score",
    "Match Status",
    "Firm Mentioned In Bio",
    "Lawyer Mentioned In Bio",
    "Candidate 1",
    "Candidate 2",
    "Candidate 3",
    "X Bio",
    "X Joined Date",
    "X Followers",
    "X Following",
]

def coerce_handles(val):
    if val is None:
        return []
    if isinstance(val, float) and pd.isna(val):
        return []
    s = str(val)
    if not s.strip():
        return []
    parts = [p.strip() for p in s.split(',') if p.strip()]
    return parts

def derive_rows(df, mode='test'):
    rows = []
    for _, r in df.iterrows():
        firm = r.get('Firm') or r.get('firm') or ''
        first = r.get('First Name') or r.get('first') or ''
        last = r.get('Last Name') or r.get('last') or ''
        attorney_name = r.get('Attorney Name') or f"{first} {last}".strip()
        office = r.get('Office') or r.get('Offices') or r.get('office') or r.get('office_location') or ''
        candidate_handles = coerce_handles(r.get('candidate_handles') or r.get('All Candidates') or '')
        cand1 = candidate_handles[0] if len(candidate_handles) > 0 else ''
        cand2 = candidate_handles[1] if len(candidate_handles) > 1 else ''
        cand3 = candidate_handles[2] if len(candidate_handles) > 2 else ''

        x_bio = r.get('x_bio') or r.get('x_description') or r.get('profile_description') or ''
        x_joined = r.get('x_joined') or r.get('created_at') or r.get('joined_date') or ''
        followers = r.get('followers') if r.get('followers') is not None else r.get('followers_count') if 'followers_count' in r.index else 0
        following = r.get('following') if r.get('following') is not None else r.get('following_count') if 'following_count' in r.index else 0

        match_status = r.get('match_status') or r.get('Status') or 'no_match'
        match_score = r.get('confidence_score') or r.get('Match Score') or 0

        firm_mentioned = False
        lawyer_mentioned = False
        try:
            if x_bio and firm:
                if isinstance(firm, str) and len(firm) > 2 and firm.lower() in str(x_bio).lower():
                    firm_mentioned = True
            if x_bio and any(w in str(x_bio).lower() for w in ['attorney','partner','lawyer','counsel','esq']):
                lawyer_mentioned = True
        except Exception:
            pass

        if mode == 'prod' and match_status == 'review':
            continue

        top_handle = r.get('top_handle') or cand1
        if mode == 'prod' and match_status != 'accepted':
            top_handle = top_handle or cand1

        rowout = {
            'Firm': firm,
            'Attorney Name': attorney_name,
            'Office Location': office,
            'Top Handle': top_handle,
            'Match Score': match_score,
            'Match Status': match_status,
            'Firm Mentioned In Bio': firm_mentioned,
            'Lawyer Mentioned In Bio': lawyer_mentioned,
            'Candidate 1': cand1,
            'Candidate 2': cand2,
            'Candidate 3': cand3,
            'X Bio': x_bio,
            'X Joined Date': x_joined,
            'X Followers': followers or 0,
            'X Following': following or 0,
        }
        rows.append(rowout)
    out_df = pd.DataFrame(rows)
    for col in FINAL_COLUMNS:
        if col not in out_df.columns:
            out_df[col] = '' if col not in ('X Followers','X Following','Match Score') else 0
    out_df = out_df[FINAL_COLUMNS]
    return out_df

def main():
    if not INPUT.exists():
        print('Input file not found:', INPUT)
        return
    df = pd.read_excel(INPUT)
    test_df = derive_rows(df, mode='test')
    prod_df = derive_rows(df, mode='prod')
    test_df.to_excel(OUT_TEST, index=False)
    prod_df.to_excel(OUT_PROD, index=False)
    print(f'Wrote {OUT_TEST} ({len(test_df)} rows) and {OUT_PROD} ({len(prod_df)} rows)')

if __name__ == '__main__':
    main()
