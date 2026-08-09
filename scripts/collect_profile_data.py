import requests
import pandas as pd
import time
import json
from pathlib import Path

OUT = Path('data')
OUT.mkdir(exist_ok=True)

INPUT = OUT / 'reliable_accounts_strict.csv'
OUTPUT = OUT / 'attorney_profiles.csv'

try:
    from api_keys import TWITTER_BEARER_TOKEN as BEARER
except ImportError:
    import os
    BEARER = os.environ.get('X_BEARER_TOKEN', '')

HEADERS = {'Authorization': f'Bearer {BEARER}'}
FIELDS = 'created_at,public_metrics,description,location,url,entities'


def fetch_user(user_id_str: str):
    url = f'https://api.twitter.com/2/users/{user_id_str}'
    r = requests.get(url, params={'user.fields': FIELDS}, headers=HEADERS, timeout=15)
    if r.status_code == 200:
        return r.json().get('data', {})
    if r.status_code == 429:
        print(f'  [429 rate limit] sleeping 60s')
        time.sleep(61)
        r2 = requests.get(url, params={'user.fields': FIELDS}, headers=HEADERS, timeout=15)
        if r2.status_code == 200:
            return r2.json().get('data', {})
    return {}


def resolve_url(entities):
    if not entities:
        return ''
    urls = entities.get('url', {}).get('urls', [])
    if urls:
        return urls[0].get('expanded_url', '') or urls[0].get('url', '')
    return ''


def main():
    df = pd.read_csv(INPUT)
    print(f'입력: {len(df):,}명')

    done = set()
    rows = []
    if OUTPUT.exists():
        prev = pd.read_csv(OUTPUT)
        done = set(prev['user_id_str'].astype(str).tolist())
        rows = prev.to_dict('records')
        print(f'이미 처리됨: {len(done):,}명 (재실행 시 스킵)')

    todo = df[~df['user_id_str'].astype(str).isin(done)]
    print(f'처리 대상: {len(todo):,}명')
    print()

    for i, (_, row) in enumerate(todo.iterrows()):
        uid = str(row['user_id_str']).strip()
        if not uid or uid == 'nan':
            continue

        data = fetch_user(uid)
        if not data:
            rows.append({
                'user_id_str': uid,
                'handle': row['Top Handle'],
                'atty_name': f"{row['First Name']} {row['Last Name']}",
                'firm': row['Firm'],
                'tier': row.get('tier', ''),
                'x_name': '',
                'description': row.get('X_description', ''),
                'location': '',
                'url': '',
                'followers_count': row.get('X_followers_count', ''),
                'following_count': '',
                'tweet_count': '',
                'created_at': '',
                'fetch_status': 'error',
            })
        else:
            pm = data.get('public_metrics', {})
            rows.append({
                'user_id_str': uid,
                'handle': row['Top Handle'],
                'atty_name': f"{row['First Name']} {row['Last Name']}",
                'firm': row['Firm'],
                'tier': row.get('tier', ''),
                'x_name': data.get('name', ''),
                'description': data.get('description', ''),
                'location': data.get('location', ''),
                'url': resolve_url(data.get('entities')),
                'followers_count': pm.get('followers_count', ''),
                'following_count': pm.get('following_count', ''),
                'tweet_count': pm.get('tweet_count', ''),
                'created_at': data.get('created_at', ''),
                'fetch_status': 'ok',
            })

        if (i + 1) % 50 == 0:
            pd.DataFrame(rows).to_csv(OUTPUT, index=False)
            done_cnt = sum(1 for r in rows if r['fetch_status'] == 'ok')
            print(f'  진행: {i+1}/{len(todo)} | 성공: {done_cnt}')

        time.sleep(0.1)

    pd.DataFrame(rows).to_csv(OUTPUT, index=False)
    ok = sum(1 for r in rows if r['fetch_status'] == 'ok')
    print(f'\n완료: {len(rows):,}명 처리 | 성공: {ok:,}명')
    print(f'저장: {OUTPUT}')


if __name__ == '__main__':
    main()
