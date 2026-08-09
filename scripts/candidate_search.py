"""Build evidence-seeking search queries for attorneys and export query list.

This script does NOT call any external search APIs. It produces a CSV of queries
that should be executed by the Serper / search runner. The goal is to produce
several focused queries per attorney so we can gather multiple candidate
handles for scoring.

Outputs:
- data/candidates_queries.csv: columns [attorney_id, full_name, firm, office_city, query, pattern_tag]
"""
import pandas as pd
import os
from pathlib import Path
from normalize import normalize_text

OUT = Path('data')
OUT.mkdir(exist_ok=True)


def build_queries(row):
    # Inputs
    full_name = str(row.get('Attorney Name') or '').strip()
    firm = str(row.get('Firm') or '').strip()
    office = str(row.get('Offices') or '').strip()
    # normalized parts
    qname = f'"{full_name}"'
    qfirm = f'"{firm}"' if firm else ''
    domain = ''
    # Some rows might already have Profile URL - extract domain
    profile = row.get('Profile URL')
    if profile and isinstance(profile, str) and profile.strip():
        try:
            domain = profile.split('//')[-1].split('/')[0]
        except Exception:
            domain = ''

    queries = []
    # pattern 1: name + firm on X
    if qfirm:
        queries.append((f'{qname} {qfirm} site:x.com', 'name+firm_site_x'))
        queries.append((f'{qname} {qfirm} site:x.com -"/status/"', 'name+firm_site_x_no_status'))
        if office:
            queries.append((f'{qname} "{office}" {qfirm} site:x.com', 'name+office+firm_site_x'))
        # include Twitter as alternate term
        queries.append((f'{qname} {qfirm} (Twitter OR X)', 'name+firm_twitter_alt'))

    # pattern 2: name on firm site
    if domain:
        queries.append((f'{qname} site:{domain}', 'name_site_firmdomain'))
    else:
        queries.append((f'{qname} site:{normalize_text(firm).replace(" ", "")}.com', 'name_site_inferred'))

    # pattern 3: include practice area if available
    pa = row.get('Practice Areas')
    if isinstance(pa, str) and pa.strip():
        first_pa = pa.split(';')[0].strip()
        queries.append((f'{qname} "{first_pa}" site:x.com', 'name+practice_site_x'))

    # dedupe and return list
    seen = set()
    out = []
    for q, tag in queries:
        if q in seen:
            continue
        seen.add(q)
        out.append((q, tag))
    return out


def main():
    # input: attorney list
    src = Path('attorney_list_split.xlsx')
    if not src.exists():
        print('Missing attorney_list_split.xlsx in repo root; aborting')
        return
    df = pd.read_excel(src)
    rows = []
    for idx, r in df.iterrows():
        aid = idx + 1
        qs = build_queries(r)
        for q, tag in qs:
            rows.append({
                'attorney_id': aid,
                'full_name': r.get('Attorney Name'),
                'firm': r.get('Firm'),
                'office_city': r.get('Offices'),
                'query': q,
                'pattern_tag': tag,
            })
    outp = OUT / 'candidates_queries.csv'
    pd.DataFrame(rows).to_csv(outp, index=False)
    print(f'Wrote {len(rows):,} queries to {outp}')


if __name__ == '__main__':
    main()
