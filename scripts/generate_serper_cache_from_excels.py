"""Generate canned Serper JSON responses from existing Excel files (no live API calls).

This script scans known Excel files for candidate handles / top handles and
creates serper_cache/<sha1(query)>.json files with a minimal `organic` result
list that extract_candidates() can parse. Use when you want to run in
SERPER_REPLAY mode without contacting Serper.
"""
from pathlib import Path
import hashlib, json
import pandas as pd

EXCEL_SOURCES = [
    'attorney_x_handles.xlsx',
    'attorney_handles_verified.xlsx',
    'attorney_profiles_matched.xlsx',
    'attorney_profiles_test.xlsx',
]

OUT_DIR = Path('serper_cache')
OUT_DIR.mkdir(exist_ok=True)

def make_query(first, last, firm_keyword):
    return f'"{first} {last}" {firm_keyword} site:x.com'

def sha1_hex(s: str) -> str:
    return hashlib.sha1(s.encode('utf-8')).hexdigest()

def normalize_handle(h: str) -> str:
    if not isinstance(h, str):
        return ''
    h = h.strip()
    if h.startswith('@'):
        h = h[1:]
    return h

def build_organic_items(handles, display_name, firm):
    items = []
    for h in handles:
        if not h:
            continue
        items.append({
            'link': f'https://x.com/{h}',
            'title': display_name or h,
            'snippet': f'{display_name or h} - Partner at {firm}' if firm else f'{display_name or h} - Attorney',
        })
    return items

def main():
    created = 0
    seen_queries = set()
    for src in EXCEL_SOURCES:
        p = Path(src)
        if not p.exists():
            continue
        try:
            df = pd.read_excel(p)
        except Exception:
            continue

        for _, r in df.head(500).iterrows():
            first = str(r.get('First Name') or r.get('first') or '')
            last = str(r.get('Last Name') or r.get('last') or '')
            firm = str(r.get('Firm') or r.get('firm') or '')
            firm_kw = firm.split()[0] if firm else firm

            # candidate_handles / All Candidates / Top Handle / x_username
            raw = ''
            for col in ['candidate_handles', 'All Candidates', 'All Candidates', 'All Candidates', 'Top Handle', 'top_handle', 'x_username', 'Top Handle']:
                if col in df.columns:
                    raw = r.get(col) or raw

            handles = []
            if isinstance(raw, str) and raw.strip():
                for part in raw.split(','):
                    h = normalize_handle(part)
                    if h:
                        handles.append(h)

            # fallback: if test file has x_name/x_username
            if not handles:
                if 'x_username' in df.columns and r.get('x_username'):
                    handles.append(normalize_handle(r.get('x_username')))
                elif 'Top Handle' in df.columns and r.get('Top Handle'):
                    handles.append(normalize_handle(r.get('Top Handle')))

            if not handles:
                continue

            display_name = ''
            for col in ['x_name', 'X_name', 'X_name', 'Attorney Name', 'x_name']:
                if col in df.columns and r.get(col):
                    display_name = str(r.get(col))
                    break

            query = make_query(first, last, firm_kw)
            if query in seen_queries:
                continue
            seen_queries.add(query)

            items = build_organic_items(handles, display_name, firm)
            payload = {'organic': items}

            key = sha1_hex(query)
            outp = OUT_DIR / f'{key}.json'
            try:
                outp.write_text(json.dumps(payload))
                created += 1
            except Exception:
                pass

    print(f'Created {created} cached Serper files in {OUT_DIR}')

if __name__ == '__main__':
    main()
