import pandas as pd
import re
import time
import random
import sys
import os
from pathlib import Path
from ddgs import DDGS
from rapidfuzz import fuzz

sys.path.insert(0, os.path.dirname(__file__))
from normalize import normalize_text

DATA = Path('data')
DATA.mkdir(exist_ok=True)

INPUT_HANDLES = Path('attorney_x_handles.xlsx')
INPUT_ATTORNEYS = Path('attorney_list_split.xlsx')
OUTPUT = DATA / 'ddg_verified.csv'

_SKIP = {'intent','share','home','search','i','hashtag','twitter','x','compose',
         'login','signup','about','tos','privacy','help','settings'}


def firm_tokens(firm: str):
    return [t for t in normalize_text(firm).split() if len(t) >= 4]


def is_org_handle(handle: str, firm: str) -> bool:
    h = handle.lower()
    return any(tok in h for tok in firm_tokens(firm))


def name_in_handle(handle: str, first: str, last: str) -> bool:
    h = normalize_text(handle)
    return normalize_text(first) in h or normalize_text(last) in h


def verify_handle_ddg(first: str, last: str, firm: str, handle: str,
                      max_results: int = 5) -> bool:
    h = handle.lstrip('@')
    fn = normalize_text(first)
    ln = normalize_text(last)
    ftokens = firm_tokens(firm)

    queries = [
        f'site:x.com/{h} "{first} {last}"',
        f'"@{h}" "{first} {last}" "{firm}"',
        f'site:x.com/{h} "{firm}"',
    ]

    ddgs = DDGS()
    for q in queries:
        try:
            results = list(ddgs.text(q, max_results=max_results))
            for r in results:
                text = (r.get('body', '') + ' ' + r.get('title', '')).lower()
                name_score = fuzz.partial_ratio(f'{fn} {ln}', text)
                name_ok = name_score >= 70
                firm_ok = any(tok in text for tok in ftokens)
                if name_ok and firm_ok:
                    return True
        except Exception:
            pass
        time.sleep(random.uniform(1.5, 3.0))
    return False


def pick_best_candidate(candidates: list, first: str, last: str, firm: str,
                        max_verify: int = 3) -> tuple:
    fn = normalize_text(first)
    ln = normalize_text(last)
    ftokens = firm_tokens(firm)

    def score_candidate(h):
        h_norm = normalize_text(h.lstrip('@'))
        name_score = fuzz.token_sort_ratio(f'{fn} {ln}', h_norm)
        has_last = ln in h_norm
        has_first = fn in h_norm
        is_org = any(tok in h_norm for tok in ftokens)
        if is_org:
            return -100
        bonus = 30 if has_last else (10 if has_first else 0)
        return name_score + bonus

    scored = sorted(candidates, key=score_candidate, reverse=True)
    top = [h for h in scored if score_candidate(h) > 0][:max_verify]

    for h in top:
        if verify_handle_ddg(first, last, firm, h):
            return h, score_candidate(h)
        time.sleep(random.uniform(2.0, 4.0))

    return '', 0


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample', type=int, default=0,
                        help='처리할 변호사 수 (0=전체)')
    parser.add_argument('--resume', action='store_true', default=True,
                        help='이미 처리된 항목 스킵')
    args = parser.parse_args()

    df = pd.read_excel(INPUT_HANDLES)
    df = df[df['All Candidates'].notna() & (df['All Candidates'].str.strip() != '')].copy()
    df['full_name'] = (df['First Name'].astype(str).str.strip() + ' ' +
                       df['Last Name'].astype(str).str.strip())

    if args.sample > 0:
        df = df.head(args.sample)

    done_keys = set()
    rows = []
    if args.resume and OUTPUT.exists():
        prev = pd.read_csv(OUTPUT)
        done_keys = set(prev['full_name'].astype(str) + '|' + prev['firm'].astype(str))
        rows = prev.to_dict('records')
        print(f'이미 처리됨: {len(done_keys):,}명 스킵')

    todo = df[~(df['full_name'].astype(str) + '|' + df['Firm'].astype(str)).isin(done_keys)]
    print(f'처리 대상: {len(todo):,}명')
    print()

    for i, (_, r) in enumerate(todo.iterrows()):
        first = str(r['First Name']).strip()
        last  = str(r['Last Name']).strip()
        firm  = str(r['Firm']).strip()
        full  = f'{first} {last}'

        cands_raw = str(r['All Candidates'])
        candidates = [c.strip() for c in cands_raw.split(',') if c.strip()]

        top_handle, confidence = pick_best_candidate(candidates, first, last, firm)

        status = 'verified' if top_handle else 'no_match'
        rows.append({
            'full_name': full,
            'firm': firm,
            'first_name': first,
            'last_name': last,
            'ddg_handle': top_handle,
            'ddg_confidence': confidence,
            'all_candidates': cands_raw,
            'status': status,
        })

        print(f'[{i+1}/{len(todo)}] {full} ({firm}): {top_handle or "(없음)"} [{status}]')

        if (i + 1) % 25 == 0:
            pd.DataFrame(rows).to_csv(OUTPUT, index=False)
            found = sum(1 for r2 in rows if r2['status'] == 'verified')
            print(f'  → 저장 ({found}/{len(rows)} 검증됨)')

        time.sleep(random.uniform(1.0, 2.5))

    pd.DataFrame(rows).to_csv(OUTPUT, index=False)
    found = sum(1 for r2 in rows if r2['status'] == 'verified')
    print(f'\n완료: {found}/{len(rows)} 검증됨')
    print(f'저장: {OUTPUT}')


if __name__ == '__main__':
    main()
