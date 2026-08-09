"""Aggregate attorneys_scored.csv by law firm.

Usage: python3 aggregate_firms.py
"""
from __future__ import annotations
from pathlib import Path
import pandas as pd
import numpy as np

INPUT_PATH = Path("attorneys_scored.csv")
OUTPUT_PATH = Path("firm_summary.csv")


def main():
    if not INPUT_PATH.exists():
        write_empty()
        return

    df = pd.read_csv(INPUT_PATH)

    if len(df) == 0 or 'Firm' not in df.columns:
        write_empty()
        return

    # Need attorney_list_split.xlsx for total n_attorneys per firm
    # (scored CSV only has attorneys with X handles — need denominator)
    total_per_firm = pd.DataFrame()
    split_path = Path("attorney_list_split.xlsx")
    if split_path.exists():
        try:
            split = pd.read_excel(split_path)
            total_per_firm = split.groupby('Firm').size().rename('n_attorneys').reset_index()
        except Exception:
            total_per_firm = pd.DataFrame()

    # Scored subset: ensure theta column exists
    if 'theta' in df.columns:
        scored = df.dropna(subset=['theta'])
    else:
        scored = df.iloc[0:0]

    have_ideo = 'ideology_label' in df.columns

    def pct(series, label):
        if series is None or len(series) == 0:
            return 0.0
        return float((series == label).sum() / len(series) * 100)

    def summarize_group(g: pd.DataFrame):
        n = len(g)
        mean_theta = g['theta'].mean() if 'theta' in g.columns and n > 0 else np.nan
        std_theta = g['theta'].std() if 'theta' in g.columns and n > 0 else np.nan
        if have_ideo:
            il = g['ideology_label']
            pct_l = pct(il, 'Liberal')
            pct_m = pct(il, 'Moderate')
            pct_c = pct(il, 'Conservative')
        else:
            pct_l = pct_m = pct_c = 0.0
        return pd.Series({
            'n_scored': n,
            'mean_theta': mean_theta,
            'std_theta': std_theta,
            'pct_liberal': pct_l,
            'pct_moderate': pct_m,
            'pct_conservative': pct_c,
        })

    if len(scored) == 0:
        # No scored rows — produce empty with potential n_attorneys from split
        if len(total_per_firm) > 0:
            out = total_per_firm.copy()
            out['n_scored'] = 0
            out['mean_theta'] = np.nan
            out['std_theta'] = np.nan
            out['pct_liberal'] = 0.0
            out['pct_moderate'] = 0.0
            out['pct_conservative'] = 0.0
        else:
            write_empty()
            return
    else:
        summary = scored.groupby('Firm').apply(lambda g: summarize_group(g), include_groups=False).reset_index()

        # Merge total counts if available
        if len(total_per_firm) > 0:
            out = summary.merge(total_per_firm, on='Firm', how='left')
            out['n_attorneys'] = out['n_attorneys'].fillna(out['n_scored']).astype(int)
        else:
            out = summary.copy()
            out['n_attorneys'] = out['n_scored']

        # Assign confidence
        out['confidence'] = out['n_scored'].apply(
            lambda n: 'high' if n >= 10 else ('medium' if n >= 3 else 'low')
        )

        # Sort by mean_theta (most liberal -> most conservative)
        out = out.sort_values('mean_theta', na_position='last').reset_index(drop=True)

    cols = ['Firm', 'n_attorneys', 'n_scored', 'mean_theta', 'std_theta',
            'pct_liberal', 'pct_moderate', 'pct_conservative', 'confidence']
    # Ensure all cols present in out
    for c in cols:
        if c not in out.columns:
            out[c] = np.nan if c in ('mean_theta', 'std_theta') else 0 if c.startswith('pct_') or c in ('n_attorneys','n_scored') else ''

    out = out[[c for c in cols]]

    out.to_csv(OUTPUT_PATH, index=False)
    print(f"Wrote {len(out)} firms to {OUTPUT_PATH}")
    if 'Firm' in out.columns and 'n_scored' in out.columns and 'mean_theta' in out.columns and 'confidence' in out.columns:
        print(out[['Firm', 'n_scored', 'mean_theta', 'confidence']].to_string(index=False))


def write_empty():
    cols = ['Firm', 'n_attorneys', 'n_scored', 'mean_theta', 'std_theta',
            'pct_liberal', 'pct_moderate', 'pct_conservative', 'confidence']
    pd.DataFrame(columns=cols).to_csv(OUTPUT_PATH, index=False)
    print(f"No scored data — wrote empty {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
