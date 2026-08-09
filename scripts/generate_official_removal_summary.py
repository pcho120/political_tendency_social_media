from pathlib import Path
import sys
import subprocess
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def main(sample: int = 100):
    raw_path = Path('stage1_raw_candidates.xlsx')
    if not raw_path.exists():
        subprocess.run(
            ['python3', 'scripts/generate_stage1_raw_candidates.py', '--sample', str(sample)],
            check=True,
        )
    raw = pd.read_excel(raw_path)

    # ── official_account_removal_summary.xlsx ──────────────────────────────
    official_dropped = raw[raw['Dropped Reason'] == 'official_firm_account'].copy()

    def get_firm(row):
        nh = mp._normalize_handle(str(row.get('Extracted Handle') or ''))
        nu = mp._normalize_url(str(row.get('Raw Google URL') or ''))
        if nh in mp.OFFICIAL_HANDLES_MAP:
            return mp.OFFICIAL_HANDLES_MAP[nh]
        if nu in mp.OFFICIAL_URLS_MAP:
            return mp.OFFICIAL_URLS_MAP[nu]
        return 'Unknown'

    if not official_dropped.empty:
        official_dropped['Official Firm'] = official_dropped.apply(get_firm, axis=1)

    summary_rows = []
    groups = official_dropped.groupby('Official Firm') if not official_dropped.empty else []
    for firm, grp in groups:
        off_info = mp.OFFICIAL_FIRM_ACCOUNTS.get(firm, {})
        attorneys = grp['Attorney'].dropna().unique().tolist()
        handles = grp['Extracted Handle'].dropna().unique().tolist()
        urls = grp['Raw Google URL'].dropna().unique().tolist()
        summary_rows.append({
            'Official Firm': firm,
            'Official Handle': off_info.get('handle', ''),
            'Official URL': off_info.get('url', ''),
            'Times Found in Raw Candidates': len(grp),
            'Unique Attorneys Matched': len(attorneys),
            'Unique Candidate URLs': len(urls),
            'Removed Before Name Gate (count)': len(grp),
            'Sample Attorneys': ', '.join(attorneys[:10]),
            'Expected Official Handle': off_info.get('handle', ''),
            'Matched Handle': ', '.join(handles),
            'Expected Official URL': off_info.get('url', ''),
            'Matched URL': ', '.join(urls[:3]),
        })

    summary_df = pd.DataFrame(summary_rows)
    if not summary_df.empty:
        summary_df = summary_df.sort_values('Times Found in Raw Candidates', ascending=False)
    summary_df.to_excel('official_account_removal_summary.xlsx', index=False)
    print(f'Wrote official_account_removal_summary.xlsx with {len(summary_df)} firms')

    # ── funnel 통계 ────────────────────────────────────────────────────────
    mp.SERPER_REPLAY = True
    mp._RAW_CANDIDATES_LOG.clear()
    input_df = pd.read_excel('attorney_list_split.xlsx').head(sample)
    credits = [0]

    name_gate_pass = 0
    corp_reject = 0
    final_pass = 0

    for _, row in input_df.iterrows():
        res = mp.run_stage1(row, credits)
        scored = res.get('_scored') or []
        for c in scored:
            nm = c.get('name_match_score')
            if nm is None:
                first = str(row.get('First Name') or '')
                last = str(row.get('Last Name') or '')
                handle = c.get('handle') or ''
                display = c.get('display_name') or ''
                nm = max(mp.name_match(first, last, handle), mp.name_match(first, last, display))
            if nm >= 75:
                name_gate_pass += 1
                if c.get('corp_flag'):
                    corp_reject += 1
                else:
                    final_pass += 1

    # ── 출력 ──────────────────────────────────────────────────────────────
    raw_total = len(raw)
    official_removed = int((raw['Dropped Reason'] == 'official_firm_account').sum())
    remaining = raw_total - official_removed
    official_pct = official_removed / raw_total * 100 if raw_total else 0

    print(f"\n{'='*52}")
    print(f"  Stage1 Candidate Funnel  (sample={sample})")
    print(f"{'='*52}")
    print(f"  Raw Candidates            {raw_total:>8,}")
    print(f"  Official Removed          {official_removed:>8,}   ({official_pct:.1f}%)")
    print(f"  Remaining                 {remaining:>8,}")
    print(f"  Name Gate Pass            {name_gate_pass:>8,}")
    print(f"  Corporate Reject          {corp_reject:>8,}")
    print(f"  Final Pass                {final_pass:>8,}")
    print(f"{'='*52}")
    print(f"\n  Official Account 등장률: {official_pct:.2f}%")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample', type=int, default=100)
    args = parser.parse_args()
    main(sample=args.sample)
