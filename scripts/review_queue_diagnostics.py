"""Produce diagnostics for review_queue.csv rows showing signal breakdown.

Writes data/review_queue_diagnostics.csv and prints a short summary.
"""
import pandas as pd
from pathlib import Path
import sys, os
# ensure scripts/ is on path so we can import normalize.py
sys.path.insert(0, os.path.dirname(__file__))
from normalize import normalize_text, name_similarity, canonical_domain

DATA = Path('data')


def main():
    scored_p = DATA / 'attorney_handles_scored.csv'
    review_p = DATA / 'review_queue.csv'
    feats_p = DATA / 'candidate_features.parquet'
    firm_links_p = DATA / 'firm_links.csv'

    if not review_p.exists():
        print('review_queue.csv not found')
        return
    scored = pd.read_csv(scored_p)
    review = pd.read_csv(review_p)
    feats = pd.read_parquet(feats_p)
    firm_links = pd.read_csv(firm_links_p) if firm_links_p.exists() else pd.DataFrame()

    rows = []
    for _, r in review.iterrows():
        aid = int(r['attorney_id'])
        handle = r.get('candidate_handle') or r.get('best_handle')
        sc = scored[scored['attorney_id'] == aid].iloc[0]
        cf = feats[(feats['attorney_id']==aid) & (feats['candidate_handle'].str.lstrip('@').str.lower()==str(handle).lstrip('@').lower())]
        cf = cf.iloc[0] if not cf.empty else None

        candidate_name = cf['name'] if cf is not None else ''
        desc = cf['description'] if cf is not None else ''
        url_dom = cf['url_domain'] if cf is not None else ''

        name_sim = name_similarity(candidate_name, sc['attorney_name']) if candidate_name else 0.0
        tokens = normalize_text(sc['attorney_name']).split()
        first, last = tokens[0], tokens[-1]
        name_in = False
        if cf is not None:
            name_in = (first in normalize_text(candidate_name)) or (last in normalize_text(candidate_name)) or (first in normalize_text(handle)) or (last in normalize_text(handle))

        firm = sc.get('firm','')
        firm_norm = normalize_text(str(firm))
        bio_has_firm = firm_norm and (firm_norm in normalize_text(desc))
        profile_domain_match = False
        if url_dom and firm_norm:
            profile_domain_match = firm_norm.replace(' ','') in url_dom

        # firm links
        has_firm_link = False
        if not firm_links.empty:
            fl = firm_links[firm_links['attorney_id']==aid]
            if not fl.empty:
                ol='|'.join(fl['outbound_links'].fillna(''))
                if str(handle).lstrip('@').lower() in ol.lower():
                    has_firm_link = True

        # image fields from scored df
        image_score = sc.get('image_score', 0)
        strong_image = bool(sc.get('strong_image_match', False))

        rows.append({
            'attorney_id': aid,
            'attorney_name': sc['attorney_name'],
            'firm': sc.get('firm',''),
            'best_handle': sc.get('best_handle',''),
            'candidate_handle': handle,
            'score': sc.get('score',0),
            'score_with_image': sc.get('score_with_image', sc.get('score',0)),
            'image_bonus': sc.get('image_bonus',0),
            'image_score': image_score,
            'strong_image_match': strong_image,
            'name_similarity': round(name_sim,3),
            'name_token_present': name_in,
            'bio_contains_firm': bool(bio_has_firm),
            'profile_domain_match': profile_domain_match,
            'firm_links_has_twitter': has_firm_link,
        })

    out = pd.DataFrame(rows)
    outp = DATA / 'review_queue_diagnostics.csv'
    out.to_csv(outp, index=False)
    print('Wrote', outp)

    print('\nSummary:')
    print('Total review rows:', len(out))
    print('Name token present count:', out['name_token_present'].sum())
    print('Name similarity <0.6 count:', (out['name_similarity']<0.6).sum())
    print('bio_contains_firm count:', out['bio_contains_firm'].sum())
    print('profile_domain_match count:', out['profile_domain_match'].sum())
    print('strong_image_match count:', out['strong_image_match'].sum())
    print('firm_links_has_twitter count:', out['firm_links_has_twitter'].sum())

    bad = out[(out['name_token_present']==False) & (out['score_with_image']>=80)]
    print('\nCases with no name token but high score (>=80):', len(bad))
    if not bad.empty:
        print(bad[['attorney_id','attorney_name','best_handle','candidate_handle','score_with_image','image_bonus','image_score','strong_image_match']].to_string(index=False))


if __name__ == '__main__':
    main()
