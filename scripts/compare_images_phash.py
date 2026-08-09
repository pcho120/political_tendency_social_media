"""Compute pHash for firm headshots and candidate profile images and store results.

Requires:
  pip install pillow imagehash

Inputs:
 - data/firm_headshots.csv (optional) or scripts to extract headshots
 - data/candidate_features.parquet with profile_image_local

Outputs:
 - data/image_phashes.parquet with columns [attorney_id, candidate_handle, image_path, phash]
"""
from PIL import Image
import imagehash
import pandas as pd
from pathlib import Path

DATA = Path('data')


def compute_phash(p: Path):
    try:
        img = Image.open(p)
        h = imagehash.phash(img)
        return str(h)
    except Exception:
        return None


def main():
    feats = pd.read_parquet(DATA / 'candidate_features.parquet')
    rows = []
    for _, r in feats.iterrows():
        imgp = r.get('profile_image_local')
        # guard against NaN/float and empty values
        if pd.isna(imgp) or not str(imgp).strip():
            continue
        imgp_str = str(imgp)
        p = Path(imgp_str)
        if not p.exists():
            continue
        ph = compute_phash(p)
        if ph is None:
            continue
        rows.append({
            'attorney_id': r.get('attorney_id'),
            'candidate_handle': r.get('candidate_handle'),
            'image_path': str(p),
            'phash': ph
        })
    out = DATA / 'image_phashes.parquet'
    pd.DataFrame(rows).to_parquet(out, index=False)
    print(f'Wrote {len(rows):,} phash rows to {out}')


if __name__ == '__main__':
    main()
