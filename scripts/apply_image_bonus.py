"""Apply image-match bonus to existing scored candidates and re-bucket confidence.

Rules:
- If strong_image_match == True -> add +80
- Else add floor(image_score * 0.4) (so image_score 100 -> +40)

Updates data/attorney_handles_scored.csv and data/review_queue.csv
and writes data/attorney_handles_scored_with_image.csv as backup.
"""
import pandas as pd
from pathlib import Path
import math

DATA = Path('data')


def bucket_score(s):
    if s >= 90:
        return 'high'
    if 60 <= s < 90:
        return 'medium'
    return 'low'


def main():
    scored_p = DATA / 'attorney_handles_scored.csv'
    if not scored_p.exists():
        print(f'{scored_p} not found; run score_candidates.py first')
        return
    df = pd.read_csv(scored_p)
    # ensure image columns exist
    if 'image_score' not in df.columns:
        df['image_score'] = 0
    if 'strong_image_match' not in df.columns:
        df['strong_image_match'] = False

    def image_bonus(row):
        try:
            if bool(row.get('strong_image_match')):
                return 80
            img = float(row.get('image_score') or 0)
            return math.floor(img * 0.4)
        except Exception:
            return 0

    df['image_bonus'] = df.apply(image_bonus, axis=1)
    # best-available: add image_bonus to existing 'score' to make 'score_with_image'
    df['score_with_image'] = df.get('score', 0) + df['image_bonus']
    df['bucket_with_image'] = df['score_with_image'].apply(bucket_score)

    # write backup and overwrite main scored file
    out_backup = DATA / 'attorney_handles_scored_with_image.csv'
    df.to_csv(out_backup, index=False)
    df.to_csv(scored_p, index=False)
    print('Updated', scored_p)
    print('Wrote backup to', out_backup)

    # regenerate review_queue: medium confidence after image bonus
    review = df[df['bucket_with_image'] == 'medium'][['attorney_id','attorney_name','firm','best_handle','score_with_image','image_bonus']]
    reviewp = DATA / 'review_queue.csv'
    review.to_csv(reviewp, index=False)
    print('Wrote', len(review), 'medium-confidence rows to', reviewp)

    # summary
    counts = df['bucket_with_image'].value_counts().to_dict()
    print('Buckets after image bonus:', counts)


if __name__ == '__main__':
    main()
