"""Run Stage1-only (Serper search + snippet scoring) for up to N rows.

Behavior:
 - Uses match_profiles.load_input to read source attorney list.
 - Skips rows that already exist with match_status in attorney_profiles_matched.xlsx.
 - For each row, calls match_profiles.run_stage1(row, credits).
 - Does NOT call X API / batch_x_lookup.
 - Writes output Excel: stage1_only_output.xlsx with intermediate fields.

Usage: python3 scripts/run_stage1_only.py --rows 1000
"""
import argparse
from pathlib import Path
import pandas as pd
import importlib
import time

mp = importlib.import_module('match_profiles')

OUT = Path('stage1_only_output.xlsx')

def load_to_process(sample: int | None):
    df = mp.load_input(None)  # load all valid rows
    # load existing matched to skip
    existing = mp.load_existing()
    done_keys = set()
    if not existing.empty and 'match_status' in existing.columns:
        done_df = existing[existing['match_status'].notna()]
        if all(c in done_df.columns for c in ['Firm','First Name','Last Name']):
            done_keys = set(zip(done_df['Firm'].astype(str), done_df['First Name'].astype(str), done_df['Last Name'].astype(str)))

    def _is_done(r):
        return (str(r['Firm']), str(r['First Name']), str(r['Last Name'])) in done_keys

    to_process = df[~df.apply(_is_done, axis=1)].reset_index(drop=True)
    if sample is not None:
        to_process = to_process.head(sample)
    return to_process


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rows', type=int, default=1000)
    args = parser.parse_args()

    # Ensure replay flag per user request: allow live Serper on cache miss
    mp.SERPER_CACHE = True
    mp.SERPER_REPLAY = False

    to_process = load_to_process(args.rows)
    print(f'Will run Stage1 for {len(to_process)} rows (SERPER_REPLAY={mp.SERPER_REPLAY})')

    intermediates = []
    credits = [0]
    start = time.time()

    out_rows = []
    CHUNK_SAVE = 100
    for idx, row in to_process.iterrows():
        try:
            res = mp.run_stage1(row, credits)
            if isinstance(res, dict):
                res['serper_attempts'] = res.get('serper_attempts', 1)
            intermediates.append((row, res))
        except Exception as e:
            print(f'Error on row {idx}: {e}')
            intermediates.append((row, mp._empty_result(str(row.get('Firm') or ''), str(row.get('First Name') or ''), str(row.get('Last Name') or ''), mp.get_firm_keyword(str(row.get('Firm') or '')), 'stage1_exception')))

        # convert immediate to output row and append
        out = mp.build_output_row(row, intermediates[-1][1])
        # enrich with Stage1-specific diagnostics
        try:
            res = intermediates[-1][1]
            top1 = res.get('_top1') or {}
            out['stage1_top_handle'] = top1.get('handle') if isinstance(top1, dict) else ''
            out['stage1_top_score'] = top1.get('score') if isinstance(top1, dict) else None
            # top3 handles with scores and breakdowns
            scored = res.get('_scored') or []
            svals = []
            for c in scored[:3]:
                h = c.get('handle')
                s = c.get('score')
                bd = c.get('score_breakdown') or ''
                if h:
                    if bd:
                        svals.append(f"{h}:{s} [{bd}]")
                    else:
                        svals.append(f"{h}:{s}")
            out['stage1_top3'] = ', '.join(svals)
        except Exception:
            out['stage1_top_handle'] = ''
            out['stage1_top_score'] = None
            out['stage1_top3'] = ''
        # also include per-candidate corp_flag and corp_reason summary
        try:
            res = intermediates[-1][1]
            scored = res.get('_scored') or []
            corp_flags = []
            for c in scored[:5]:
                if c.get('corp_flag'):
                    corp_flags.append(f"{c.get('handle')}:{c.get('corp_reason')}")
            out['corporate_flags'] = ', '.join(corp_flags)
        except Exception:
            out['corporate_flags'] = ''
        out_rows.append(out)

        # periodic save to avoid long-running memory usage / to checkpoint
        if (idx + 1) % CHUNK_SAVE == 0:
            pd.DataFrame(out_rows).to_excel(OUT, index=False)
            print(f'Checkpoint: wrote {len(out_rows)} rows to {OUT} (serper_calls~{credits[0]})')

    elapsed = time.time() - start
    print(f'Done Stage1 for {len(intermediates)} rows. Serper calls approx: {credits[0]}. Elapsed {int(elapsed)}s')

    df_out = pd.DataFrame(out_rows)
    df_out.to_excel(OUT, index=False)
    print(f'Wrote final Stage1-only output to {OUT} (rows={len(df_out)})')


if __name__ == '__main__':
    main()
