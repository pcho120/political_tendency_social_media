from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def main(sample: int = 100):
    mp.SERPER_REPLAY = True
    mp._RAW_CANDIDATES_LOG.clear()

    input_path = Path('attorney_list_split.xlsx')
    df = pd.read_excel(input_path).head(sample)
    credits = [0]

    for _, row in df.iterrows():
        mp.run_stage1(row, credits)

    out = pd.DataFrame(mp._RAW_CANDIDATES_LOG, columns=[
        'Attorney',
        'Raw Google Title',
        'Raw Google URL',
        'Extracted Display Name',
        'Extracted Handle',
        'Official Handle Match',
        'Official URL Match',
        'Dropped Reason',
        'Name Match Score',
        'Candidate Survived',
    ])
    out.to_excel('stage1_raw_candidates.xlsx', index=False)
    print(f'Wrote stage1_raw_candidates.xlsx with {len(out)} rows')
    print(f'Official dropped: {(~out["Candidate Survived"]).sum()}')
    print(f'Survived: {out["Candidate Survived"].sum()}')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample', type=int, default=100)
    args = parser.parse_args()
    main(sample=args.sample)
