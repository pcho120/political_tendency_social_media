"""Adjust image bonus when image-match likely comes from firm/logo accounts.

Heuristic: if candidate handle or profile indicates an organization (contains firm name
or tokens like 'law','llp','firm') AND name similarity is low, ignore strong image match
by zeroing image_bonus. Recomputes score_with_image and buckets and updates files.
"""
import pandas as pd
from pathlib import Path
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from normalize import normalize_text, name_similarity

DATA = Path('data')


def bucket_score(s):
    if s >= 90:
        return 'high'
    if 60 <= s < 90:
        return 'medium'
    return 'low'


def is_org_handle(handle: str, firm: str) -> bool:
    if not handle or not firm:
        return False
    h = normalize_text(handle)
    f = normalize_text(firm)
    if f and (f in h or h in f):
        return True
    org_tokens = ['law','llp','llc','firm','attorneys','attorney']
    for t in org_tokens:
        if t in h:
            return True
    return False


def main():
    scored_p = DATA / 'attorney_handles_scored.csv'
    feats_p = DATA / 'candidate_features.parquet'
    if not scored_p.exists() or not feats_p.exists():
        print('Required files missing: attorney_handles_scored.csv or candidate_features.parquet')
        return
    scored = pd.read_csv(scored_p)
    feats = pd.read_parquet(feats_p)

    changed = []
    # ensure columns
    if 'image_bonus' not in scored.columns:
        scored['image_bonus'] = 0

    for idx, row in scored.iterrows():
        aid = int(row['attorney_id'])
        firm = row.get('firm','')
        handle = row.get('best_handle') or ''
        # find candidate feature row for this best handle
        cf = feats[(feats['attorney_id']==aid) & (feats['candidate_handle'].str.lstrip('@').str.lower()==str(handle).lstrip('@').lower())]
        candidate_name = cf.iloc[0]['name'] if not cf.empty else ''
        name_sim = name_similarity(candidate_name, row.get('attorney_name','')) if candidate_name else 0.0
        strong_img = bool(row.get('strong_image_match', False))
        orgh = is_org_handle(handle, firm)

        # decision: if org handle and name_sim low and strong image match, ignore image bonus
        if orgh and strong_img and name_sim < 0.6:
            # zero image bonus and mark
            prev = scored.loc[idx, 'image_bonus'] if 'image_bonus' in scored.columns else 0
            if prev != 0:
                scored.loc[idx, 'image_bonus'] = 0
            scored.loc[idx, 'image_evidence'] = 'ignored_logo_match'
            # safely read score value
            base_score = float(scored.loc[idx, 'score']) if 'score' in scored.columns else 0.0
            scored.loc[idx, 'score_with_image'] = base_score + 0
            scored.loc[idx, 'bucket_with_image'] = bucket_score(scored.loc[idx, 'score_with_image'])
            changed.append((aid, handle, name_sim))

    scored.to_csv(scored_p, index=False)
    print(f'Updated {len(changed)} rows by ignoring logo image-bonus')
    if changed:
        print('Examples:')
        for c in changed[:10]:
            print(' ', c)


if __name__ == '__main__':
    main()
