"""Extract outbound social links from attorney profile pages.

Reads attorney_list_split.xlsx and attorney_handles_verified.xlsx to find
Profile URL values. For each profile URL, fetch the page (with polite rate
limiting) and extract outbound <a href> links. Save results to data/firm_links.csv
with columns: attorney_id, full_name, firm, profile_url, outbound_links (pipe-separated).

This is a best-effort extractor: firm pages vary widely. It returns any
twitter.com or x.com links it finds, and any other outbound links for later
inspection.
"""
import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
from pathlib import Path

OUT = Path('data')
OUT.mkdir(exist_ok=True)

HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; Bot/1.0)'}


def extract_links_from_page(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, 'html.parser')
        links = []
        for a in soup.find_all('a', href=True):
            href = a['href'].strip()
            if href:
                links.append(href)
        return links
    except Exception:
        return []


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample-file', type=str, help='Optional newline list of attorney_ids to limit crawl')
    args = parser.parse_args()

    src = Path('attorney_list_split.xlsx')
    if not src.exists():
        print('attorney_list_split.xlsx not found; abort')
        return

    df = pd.read_excel(src)

    sample_ids = None
    if args.sample_file:
        sf = Path(args.sample_file)
        if sf.exists():
            sample_ids = set(int(x.strip()) for x in sf.read_text().splitlines() if x.strip())
            print(f'Limiting crawl to {len(sample_ids)} attorney ids from {sf}')
    # build simple mapping by full name
    df['full_name'] = df['Attorney Name'].str.strip()

    out_rows = []
    for idx, r in df.iterrows():
        attorney_id = idx + 1
        if sample_ids is not None and attorney_id not in sample_ids:
            continue
        profile = r.get('Profile URL')
        if not profile or str(profile).strip() == '':
            continue
        links = extract_links_from_page(profile)
        # filter unique
        links = list(dict.fromkeys(links))
        out_rows.append({
            'attorney_id': attorney_id,
            'full_name': r.get('Attorney Name'),
            'firm': r.get('Firm'),
            'profile_url': profile,
            'outbound_links': '|'.join(links),
        })
        time.sleep(0.8)  # polite crawl

    outp = OUT / 'firm_links.csv'
    pd.DataFrame(out_rows).to_csv(outp, index=False)
    print(f'Wrote {len(out_rows):,} rows to {outp}')


if __name__ == '__main__':
    main()
