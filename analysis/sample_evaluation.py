"""Sample evaluation: pick 100 attorneys from scored results and produce manual review CSV

This script computes a proxy precision by checking presence of strong evidence
signals (direct_x_link_on_bio, bio_contains_firm, profile_url_points_firm_domain,
display_name_matches). It writes data/sample_manual_review.csv for human review and
prints summary statistics.
"""
import pandas as pd
from pathlib import Path
import random

DATA = Path('data')
IN = DATA / 'attorney_handles_scored.csv'
OUT = DATA / 'sample_manual_review.csv'


def proxy_is_correct(evidence_str):
    if not isinstance(evidence_str, str):
        return False
    strong = ['direct_x_link_on_bio', 'bio_contains_firm', 'profile_url_points_firm_domain', 'display_name_matches']
    for s in strong:
        if s in evidence_str:
            return True
    return False


def main(sample_n=100):
    if not IN.exists():
        print(f'{IN} not found; run score_candidates.py first')
        return
    df = pd.read_csv(IN)
    # ensure unique attorneys
    df_unique = df.drop_duplicates(subset=['attorney_id'])
    n = min(sample_n, len(df_unique))
    sampled = df_unique.sample(n=n, random_state=42)

    sampled['proxy_correct'] = sampled['evidence'].apply(proxy_is_correct)
    proxy_precision = sampled['proxy_correct'].mean()

    sampled.to_csv(OUT, index=False)
    print(f'Sampled {n} attorneys. Proxy precision: {proxy_precision:.3f}')
    print(f'Wrote manual review CSV to {OUT}')


if __name__ == '__main__':
    main()
