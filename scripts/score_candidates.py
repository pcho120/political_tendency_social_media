import pandas as pd
import re
import sys
import os
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
from normalize import normalize_text, canonical_domain, name_similarity

DATA = Path('data')
DATA.mkdir(exist_ok=True)

WEIGHTS = {
    'direct_x_link_personal':    100,
    'name_exact_match':           40,
    'name_strong_match':          25,
    'bio_contains_firm':          40,
    'profile_url_firm_domain':    25,
    'location_matches_office':    15,
    'bio_mentions_practice':      15,
    'handle_contains_name':       20,
    'bio_other_employer':        -35,
    'location_conflict':         -30,
    'unrelated_profession':      -25,
    'name_weak_no_support':      -20,
    'org_account':               -40,
    'empty_profile':             -15,
}

ORG_KEYWORDS = [
    'llp','llc','law firm','lawfirm','legal','attorneys','associates',
    'partners','group','counsel','& co','barristers','solicitors',
]

UNRELATED = [
    'engineer','software','developer','musician','artist','actor',
    'teacher','professor','journalist','reporter','photographer',
    'chef','chef','nurse','doctor','physician',
]


def is_org_handle(handle, name, desc, firm):
    h = normalize_text(handle)
    d = normalize_text(desc)
    f = normalize_text(firm)
    f_tokens = [t for t in f.split() if len(t) > 3]
    if any(tok in h for tok in f_tokens):
        return True
    if any(kw in h for kw in ORG_KEYWORDS):
        return True
    if any(kw in d for kw in ORG_KEYWORDS) and name_similarity(name, '') < 0.1:
        return True
    return False


def extract_outbound_handles(outbound_str):
    if not isinstance(outbound_str, str):
        return set()
    handles = set()
    for part in outbound_str.split('|'):
        part = part.strip()
        m = re.search(r'(?:twitter\.com|x\.com)/([A-Za-z0-9_]{1,50})', part)
        if m:
            h = m.group(1).lower()
            if h not in ('intent','share','home','search','i','hashtag'):
                handles.add(h)
    return handles


def compute_score(row, attorney_row, direct_handles):
    score = 0
    evidence = []

    firm       = str(attorney_row.get('Firm') or '')
    atty_name  = str(attorney_row.get('Attorney Name') or '')
    office     = str(attorney_row.get('Offices') or '')
    pa         = str(attorney_row.get('Practice Areas') or '')

    firm_norm  = normalize_text(firm)
    atty_norm  = normalize_text(atty_name)

    candidate  = normalize_text(str(row.get('candidate_handle') or '')).lstrip('@')
    x_name     = str(row.get('name') or '')
    desc_raw   = str(row.get('description') or '')
    location   = normalize_text(str(row.get('location') or ''))
    url_domain = normalize_text(str(row.get('url_domain') or ''))
    desc       = normalize_text(desc_raw)

    # 프로필이 완전히 비어있으면 패널티
    if not x_name and not desc_raw and not location:
        score += WEIGHTS['empty_profile']
        evidence.append('empty_profile')

    # 조직 계정 감지 → 강한 패널티
    if is_org_handle(candidate, x_name, desc_raw, firm):
        score += WEIGHTS['org_account']
        evidence.append('org_account')
        return score, evidence

    # 1. 로펌 페이지에서 직접 연결된 개인 X 링크 (+100)
    #    반드시 후보 핸들이 직접 링크에 포함되어야 함 (로펌 공식 계정 링크 제외)
    if candidate and candidate in direct_handles:
        score += WEIGHTS['direct_x_link_personal']
        evidence.append('direct_x_link_personal')

    # 2. 이름 매칭
    name_sim = name_similarity(x_name, atty_name) if x_name else 0.0

    if name_sim >= 0.92:
        score += WEIGHTS['name_exact_match']
        evidence.append('name_exact_match')
    elif name_sim >= 0.75:
        score += WEIGHTS['name_strong_match']
        evidence.append('name_strong_match')

    # 핸들에 이름 토큰 포함 여부
    name_tokens = [t for t in atty_norm.split() if len(t) >= 3]
    if name_tokens and any(tok in candidate for tok in name_tokens):
        score += WEIGHTS['handle_contains_name']
        evidence.append('handle_contains_name')

    # 이름이 약하고 지지 증거 없을 때 패널티
    if name_sim < 0.6 and 'direct_x_link_personal' not in evidence and 'handle_contains_name' not in evidence:
        score += WEIGHTS['name_weak_no_support']
        evidence.append('name_weak_no_support')

    # 3. bio에 firm명 포함
    firm_tokens = [t for t in firm_norm.split() if len(t) >= 4]
    if firm_tokens and any(tok in desc for tok in firm_tokens):
        score += WEIGHTS['bio_contains_firm']
        evidence.append('bio_contains_firm')

    # 4. 프로필 URL 도메인이 firm 도메인과 일치
    firm_domain = ''
    profile_url = attorney_row.get('Profile URL')
    if isinstance(profile_url, str) and profile_url:
        firm_domain = canonical_domain(profile_url)
    if url_domain and firm_domain and (
        firm_domain in url_domain or url_domain in firm_domain
    ):
        score += WEIGHTS['profile_url_firm_domain']
        evidence.append('profile_url_firm_domain')

    # 5. location 일치
    if office and location:
        city_tokens = [normalize_text(c.strip()) for c in office.split(';')[0].split(',')]
        if any(ct and ct in location for ct in city_tokens):
            score += WEIGHTS['location_matches_office']
            evidence.append('location_matches_office')

    # 6. practice area bio 포함
    if pa:
        pa_tokens = [normalize_text(t.strip()) for t in pa.split(';') if len(t.strip()) > 4]
        if any(t and t in desc for t in pa_tokens):
            score += WEIGHTS['bio_mentions_practice']
            evidence.append('bio_mentions_practice')

    # 7. 다른 고용주 패널티
    m = re.search(r'\bat\s+([\w &.-]{4,40})', desc)
    if m:
        other = normalize_text(m.group(1))
        if other and not any(tok in other for tok in firm_tokens):
            score += WEIGHTS['bio_other_employer']
            evidence.append('bio_other_employer')

    # 8. 비관련 직종 패널티
    if any(kw in desc for kw in UNRELATED):
        score += WEIGHTS['unrelated_profession']
        evidence.append('unrelated_profession')

    return score, evidence


def bucket_score(s):
    if s >= 90:
        return 'high'
    if s >= 60:
        return 'medium'
    return 'low'


def load_inputs():
    feats_p = DATA / 'candidate_features.parquet'
    if not feats_p.exists():
        raise FileNotFoundError(f'{feats_p} not found')
    feats = pd.read_parquet(feats_p)

    firm_links_p = DATA / 'firm_links.csv'
    links = pd.read_csv(firm_links_p) if firm_links_p.exists() else pd.DataFrame(
        columns=['attorney_id', 'outbound_links'])

    attorneys = pd.read_parquet('data/attorneys_enriched.parquet')

    return feats, links, attorneys


def main():
    feats, links, attorneys = load_inputs()

    # attorney_id -> 직접 연결된 개인 X 핸들 집합 (로펌 공식 계정 제외)
    links_map = {}
    for _, r in links.iterrows():
        aid = int(r['attorney_id'])
        handles = extract_outbound_handles(str(r.get('outbound_links') or ''))
        if handles:
            links_map[aid] = handles

    results = []
    review_rows = []

    for aid, group in feats.groupby('attorney_id'):
        atty = attorneys[attorneys['attorney_id'] == aid]
        if atty.empty:
            continue
        attorney_row = atty.iloc[0]
        direct_handles = links_map.get(int(aid), set())

        cand_scores = []
        for _, row in group.iterrows():
            s, ev = compute_score(row, attorney_row, direct_handles)
            cand_scores.append((s, ev, row))

        cand_scores.sort(key=lambda x: x[0], reverse=True)
        best_score, best_ev, best_row = cand_scores[0]
        bucket = bucket_score(best_score)

        result = {
            'attorney_id':   aid,
            'attorney_name': attorney_row.get('Attorney Name'),
            'firm':          attorney_row.get('Firm'),
            'best_handle':   best_row.get('candidate_handle'),
            'x_name':        best_row.get('name'),
            'x_description': str(best_row.get('description') or '')[:150],
            'x_location':    best_row.get('location'),
            'x_url_domain':  best_row.get('url_domain'),
            'score':         best_score,
            'bucket':        bucket,
            'evidence':      ';'.join(best_ev),
            'profile_url':   attorney_row.get('Profile URL'),
        }
        results.append(result)

        if bucket == 'medium':
            review_rows.append(result)

    out = DATA / 'attorney_handles_scored.csv'
    pd.DataFrame(results).to_csv(out, index=False)
    print(f'Wrote {len(results):,} scored rows to {out}')

    rev = DATA / 'review_queue.csv'
    pd.DataFrame(review_rows).to_csv(rev, index=False)
    print(f'Wrote {len(review_rows):,} medium-confidence rows to {rev}')

    counts = pd.DataFrame(results)['bucket'].value_counts().to_dict()
    print('Bucket 분포:', counts)


if __name__ == '__main__':
    main()
