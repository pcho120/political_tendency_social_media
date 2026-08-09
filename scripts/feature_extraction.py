"""Fetch X profile fields for candidate handles and extract features.

This script expects a CSV at data/candidates.csv with columns:
  attorney_id, full_name, firm, office_city, candidate_handle

It will call the X API /2/users/by/username/{username} with fields:
  name, username, description, location, url
and optionally fetch recent tweets if --fetch_posts is provided.

By default the script runs in --dry-run mode and DOES NOT call the network.
Set --dry-run False to actually call the X API. The script reads api_keys.py
for X_BEARER_TOKEN or uses the X_BEARER_TOKEN env var.

Outputs:
- data/candidate_features.parquet with one row per candidate and extracted fields
"""
import argparse
import os
import pandas as pd
import time
from pathlib import Path
from urllib.parse import urlparse

OUT = Path('data')
OUT.mkdir(exist_ok=True)


def resolve_domain(url: str) -> str:
    if not isinstance(url, str) or not url:
        return ''
    try:
        p = urlparse(url if '://' in url else '//' + url)
        host = p.netloc or p.path
        host = host.split(':')[0]
        if host.startswith('www.'):
            host = host[4:]
        return host.lower()
    except Exception:
        return ''


def call_x_user_lookup(username: str, bearer: str):
    import requests
    url = f'https://api.twitter.com/2/users/by/username/{username}'
    params = {
        'user.fields': 'name,username,description,location,url,verified,profile_image_url'
    }
    headers = {'Authorization': f'Bearer {bearer}'}
    r = requests.get(url, params=params, headers=headers, timeout=10)
    if r.status_code == 200:
        return r.json()
    else:
        return {'error': r.status_code, 'text': r.text}


def main():
    p = Path('data/candidates.csv')
    if not p.exists():
        print('data/candidates.csv not found. Run Serper collector to produce candidates first.')
        return
    df = pd.read_csv(p)

    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', default=False, help='Call X API and fetch real profile data')
    parser.add_argument('--sample', type=int, default=0, help='Process only N candidates (0 = all)')
    parser.add_argument('--fetch-posts', action='store_true', help='Fetch recent posts (may cost more)')
    args = parser.parse_args()

    if args.sample > 0:
        df = df.head(args.sample)

    bearer = None
    # try api_keys module
    try:
        import api_keys
        bearer = getattr(api_keys, 'TWITTER_BEARER_TOKEN', None)
    except Exception:
        bearer = os.environ.get('X_BEARER_TOKEN')

    # If import-based lookup failed or returned falsy, try a safe file-read fallback
    if not bearer:
        try:
            p = Path('api_keys.py')
            if p.exists():
                # execute in a restricted namespace to extract variable
                ns = {}
                code = p.read_text()
                exec(code, {}, ns)
                bearer = ns.get('TWITTER_BEARER_TOKEN') or ns.get('TWITTER_BEARER_TOKEN')
        except Exception:
            bearer = bearer

    rows = []
    for i, r in df.iterrows():
        username = str(r.get('candidate_handle') or '').lstrip('@')
        base = {
            'attorney_id': r.get('attorney_id'),
            'full_name': r.get('full_name'),
            'firm': r.get('firm'),
            'office_city': r.get('office_city'),
            'candidate_handle': username,
        }
        if not args.live:
            # dry-run mode: do not call network; create placeholder features
            base.update({
                'name': '', 'description': '', 'location': '', 'url': '', 'url_domain': '', 'verified': False,
                'lookup_status': 'dry-run'
            })
            rows.append(base)
            continue

        if not bearer:
            print('No X bearer token found in api_keys.TWITTER_BEARER_TOKEN or X_BEARER_TOKEN env var; abort')
            return

        resp = call_x_user_lookup(username, bearer)
        if 'data' in resp:
            u = resp['data']
            base.update({
                'name': u.get('name'),
                'description': u.get('description'),
                'location': u.get('location'),
                'url': u.get('url'),
                'url_domain': resolve_domain(u.get('url') or ''),
                'verified': u.get('verified', False),
                'profile_image_url': u.get('profile_image_url'),
                'has_image': bool(u.get('profile_image_url')),
                'profile_image_local': '',
                'lookup_status': 'ok'
            })
        else:
            base.update({'name': '', 'description': '', 'location': '', 'url': '', 'url_domain': '', 'verified': False, 'lookup_status': str(resp.get('error'))})
        # If profile_image_url present and live, download image to disk for later analysis
        if args.live and base.get('profile_image_url'):
            try:
                import requests
                img_url = base['profile_image_url']
                # get higher-res by replacing '_normal' per Twitter image convention if present
                img_url_hi = img_url.replace('_normal', '')
                r = requests.get(img_url_hi, timeout=10)
                if r.status_code == 200:
                    p = OUT / 'profile_images'
                    p.mkdir(exist_ok=True)
                    fname = f"{base.get('attorney_id')}_{username}.jpg"
                    fp = p / fname
                    with open(fp, 'wb') as f:
                        f.write(r.content)
                    base['profile_image_local'] = str(fp)
                else:
                    base['profile_image_local'] = ''
            except Exception:
                base['profile_image_local'] = ''

        rows.append(base)
        time.sleep(0.05)

    outp = OUT / 'candidate_features.parquet'
    pd.DataFrame(rows).to_parquet(outp, index=False)
    print(f'Wrote {len(rows):,} rows to {outp}')


if __name__ == '__main__':
    main()
