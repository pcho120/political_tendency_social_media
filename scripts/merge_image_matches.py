"""Merge image pHash results and compute image-match signals per candidate.

Inputs expected:
- data/image_phashes.parquet  (candidate images phash)
- data/headshot_phashes.parquet (firm headshots phash)

Outputs:
- data/image_matches.parquet with columns [attorney_id, candidate_handle, phash_candidate, phash_headshot, hamming_distance, image_score, strong_image_match]
- also updates data/attorney_handles_scored.csv by adding 'image_score' and 'image_evidence' columns when applicable

This script requires only pandas and uses integer hamming distance on hex phash strings.
"""
import pandas as pd
from pathlib import Path

DATA = Path('data')


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        i1 = int(h1, 16)
        i2 = int(h2, 16)
        return (i1 ^ i2).bit_count()
    except Exception:
        return 256


def main():
    a = DATA / 'image_phashes.parquet'
    b = DATA / 'headshot_phashes.parquet'
    if not a.exists() or not b.exists():
        print('Missing phash files. Run compare_images_phash.py first to produce image_phashes.parquet and headshot_phashes.parquet')
        return

    cand = pd.read_parquet(a)
    head = pd.read_parquet(b)

    # ensure types
    cand['attorney_id'] = cand['attorney_id'].astype(int)
    head['attorney_id'] = head['attorney_id'].astype(int)

    rows = []
    for aid, g in cand.groupby('attorney_id'):
        hrow = head[head['attorney_id'] == aid]
        if hrow.empty:
            continue
        ph_head = hrow.iloc[0]['phash']
        for _, r in g.iterrows():
            ph_cand = r['phash']
            dist = hamming_distance_hex(ph_head, ph_cand)
            # image_score: inverse of distance normalized to 0..100 (example)
            score = max(0, 100 - dist)
            strong = dist <= 10
            rows.append({
                'attorney_id': aid,
                'candidate_handle': r['candidate_handle'],
                'phash_candidate': ph_cand,
                'phash_headshot': ph_head,
                'hamming_distance': dist,
                'image_score': score,
                'strong_image_match': strong
            })

    out = DATA / 'image_matches.parquet'
    pd.DataFrame(rows).to_parquet(out, index=False)
    print(f'Wrote {len(rows):,} image match rows to {out}')

    # merge into attorney_handles_scored.csv if present
    scored_p = DATA / 'attorney_handles_scored.csv'
    if scored_p.exists():
        scored = pd.read_csv(scored_p)
        # map best image score per attorney
        imgdf = pd.DataFrame(rows)
        if not imgdf.empty:
            best_img = imgdf.sort_values(['attorney_id', 'image_score'], ascending=[True, False]).groupby('attorney_id').first().reset_index()
            scored = scored.merge(best_img[['attorney_id','image_score','strong_image_match','hamming_distance']], on='attorney_id', how='left')
            scored['image_score'] = scored['image_score'].fillna(0)
            scored['image_evidence'] = scored.apply(lambda r: 'strong_image_match' if r.get('strong_image_match') else ( 'weak_image_match' if r.get('image_score',0)>0 else ''), axis=1)
            scored.to_csv(scored_p, index=False)
            print('Updated', scored_p)


if __name__ == '__main__':
    main()
