import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote
import re
import filetype
import argparse

OUT = Path('data')
HEADSHOT_DIR = OUT / 'headshots'
HEADSHOT_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
}

EXT_MAP = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}


def get_domain(url):
    return urlparse(url).netloc.lower().replace('www.', '')


def make_abs(src, base):
    if not src:
        return ''
    if src.startswith('//'):
        return 'https:' + src
    if src.startswith('http'):
        return src
    return urljoin(base, src)


def fetch_page(url, timeout=12):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r
    except Exception:
        pass
    return None


def download_image(url, dest: Path):
    r = fetch_page(url)
    if not r:
        return None
    ct = r.headers.get('content-type', '')
    detected = filetype.guess_mime(r.content)
    if not detected and 'image/' not in ct:
        return None
    ext = EXT_MAP.get(detected or '', '.jpg')
    final = dest.with_suffix(ext)
    final.write_bytes(r.content)
    return final


def og_image(soup, base):
    tag = soup.find('meta', property='og:image')
    if tag and tag.get('content'):
        return make_abs(tag['content'], base)
    return ''


FIRM_EXTRACTORS = {}


def extractor(domain_substr):
    def decorator(fn):
        FIRM_EXTRACTORS[domain_substr] = fn
        return fn
    return decorator


@extractor('lw.com')
def _latham(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '') or img.get('data-src', '')
        if 'contenthub.lw.com' in src and 'hidden' not in ' '.join(img.get('class', [])):
            return src
    return ''


@extractor('gibsondunn.com')
def _gibson(soup, url):
    return og_image(soup, url)


@extractor('cooley.com')
def _cooley(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'bio-images' in src:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('reedsmith.com')
def _reed(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        cls = ' '.join(img.get('class', []))
        if 'cloudinary' in src and 'bio' in cls.lower():
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('paulweiss.com')
def _paulweiss(soup, url):
    for img in soup.find_all('img'):
        cls = ' '.join(img.get('class', []))
        if 'bioImg' in cls:
            return make_abs(img.get('src', ''), url)
    return og_image(soup, url)


@extractor('davispolk.com')
def _davis(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'lawyer-images' in src:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('bakerlaw.com')
def _baker(soup, url):
    og = og_image(soup, url)
    if og and 'wp-content/uploads' in og:
        return og
    for img in soup.find_all('img'):
        alt = (img.get('alt') or '').lower()
        if alt.startswith('photo of'):
            raw = img.get('src', '')
            m = re.search(r'url=([^&]+)', raw)
            if m:
                return unquote(m.group(1))
    return og


@extractor('milbank.com')
def _milbank(soup, url):
    for img in soup.find_all('img'):
        cls = ' '.join(img.get('class', []))
        if 'attorney-header__image' in cls:
            return make_abs(img.get('src', ''), url)
    return og_image(soup, url)


@extractor('sullcrom.com')
def _sullcrom(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '') or img.get('data-src', '')
        if re.search(r'lawyers?|people|bio|headshot|attorney', src, re.I):
            return make_abs(src, url)
    return ''


@extractor('huschblackwell.com')
def _husch(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'hbfiles.blob' in src or 'bio' in src:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('winston.com')
def _winston(soup, url):
    og = og_image(soup, url)
    if og and 'winstontaylor.com/img' in og:
        return og
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'winstontaylor.com/img' in src:
            return src
    return og


@extractor('hunton.com')
def _hunton(soup, url):
    og = og_image(soup, url)
    if og and re.search(r'\d{5,}', og):
        return og
    return og


@extractor('nixonpeabody.com')
def _nixon(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'bio-headshots' in src:
            return make_abs(src, url)
    og = og_image(soup, url)
    if og and 'bio-headshots' in og:
        m = re.search(r'url=([^&]+)', og)
        if m:
            return unquote(m.group(1))
    return og


@extractor('dechert.com')
def _dechert(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'lawyerheadshots' in src:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('mcguirewoods.com')
def _mcguire(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if 'wp-content/uploads' in src and 'logo' not in src.lower():
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('fisherphillips.com')
def _fisher(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'/a/web/.+\.(jpg|png|webp)', src):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('cozen.com')
def _cozen(soup, url):
    for img in soup.find_all('img'):
        cls = ' '.join(img.get('class', []))
        src = img.get('src', '')
        if 'peopleHphoto' in cls or '/bios/' in src:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('fragomen.com')
def _fragomen(soup, url):
    for img in soup.find_all('img'):
        cls = ' '.join(img.get('class', []))
        src = img.get('src', '')
        if 'printMedia' in cls:
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('proskauer.com')
def _proskauer(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'bio|people|headshot|portrait|lawyer|attorney', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('btlaw.com')
def _btlaw(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('mayerbrown.com')
def _mayer(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('littler.com')
def _littler(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('pillsburylaw.com')
def _pillsbury(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('foley.com')
def _foley(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('bipc.com')
def _bipc(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('stblaw.com')
def _stb(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer|team', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('wilmerhale.com')
def _wilmer(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


@extractor('paulhastings.com')
def _paulhastings(soup, url):
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if re.search(r'people|bio|headshot|attorney|lawyer|professional', src, re.I):
            return make_abs(src, url)
    return og_image(soup, url)


def generic_extractor(soup, url):
    best_score = -1
    best_src = ''
    for img in soup.find_all('img'):
        src = img.get('src', '') or img.get('data-src', '') or ''
        if not src:
            continue
        score = 0
        sl = src.lower()
        alt = (img.get('alt') or '').lower()
        cls = ' '.join(img.get('class', [])).lower()
        for kw in ['bio', 'headshot', 'portrait', 'people', 'person', 'attorney', 'lawyer', 'photo']:
            if kw in sl: score += 6
            if kw in alt: score += 4
            if kw in cls: score += 3
        for bad in ['logo', 'icon', 'svg', 'banner', 'background', 'social', 'rss']:
            if bad in sl: score -= 8
        if re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', sl):
            score += 2
        if score > best_score:
            best_score = score
            best_src = src
    if best_score >= 6:
        return make_abs(best_src, url)
    return og_image(soup, url)


def extract_headshot_url(soup, profile_url):
    domain = get_domain(profile_url)
    for key, fn in FIRM_EXTRACTORS.items():
        if key in domain:
            result = fn(soup, profile_url)
            if result:
                return result
    return generic_extractor(soup, profile_url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample-file', type=str, help='Newline list of attorney_ids to limit crawl')
    parser.add_argument('--no-resume', action='store_true', default=False, help='Do not skip already-processed ids')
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
            print(f'Limiting to {len(sample_ids)} attorney ids')

    out_csv = OUT / 'headshots.csv'
    existing = {}
    if not args.no_resume and out_csv.exists():
        prev = pd.read_csv(out_csv)
        existing = {int(r['attorney_id']): r.to_dict() for _, r in prev.iterrows()}
        print(f'Resuming: {len(existing)} already processed')

    rows = list(existing.values())
    processed_ids = set(existing.keys())

    for idx, r in df.iterrows():
        aid = idx + 1
        if sample_ids is not None and aid not in sample_ids:
            continue
        if aid in processed_ids:
            continue

        profile = r.get('Profile URL')
        name = r.get('Attorney Name', '')
        firm = r.get('Firm', '')
        base_row = {
            'attorney_id': aid, 'full_name': name, 'firm': firm,
            'profile_url': profile or '', 'headshot_url': '',
            'headshot_local': '', 'has_headshot': False, 'headshot_mime': '',
        }

        if not profile or str(profile).strip() == '':
            rows.append(base_row)
            continue

        resp = fetch_page(profile)
        if not resp:
            rows.append(base_row)
            time.sleep(0.5)
            continue

        soup = BeautifulSoup(resp.text, 'html.parser')
        img_url = extract_headshot_url(soup, profile)

        if not img_url:
            rows.append(base_row)
            time.sleep(0.5)
            continue

        dest = HEADSHOT_DIR / str(aid)
        saved = download_image(img_url, dest)

        if saved:
            detected = (filetype.guess_mime(saved.read_bytes()) or "unknown")
            base_row.update({
                'headshot_url': img_url,
                'headshot_local': str(saved),
                'has_headshot': True,
                'headshot_mime': detected or 'unknown',
            })
        else:
            base_row['headshot_url'] = img_url

        rows.append(base_row)

        if len(rows) % 100 == 0:
            pd.DataFrame(rows).to_csv(out_csv, index=False)
            done = sum(1 for x in rows if x.get('has_headshot'))
            print(f'Progress: {len(rows)} processed, {done} headshots saved')

        time.sleep(0.7)

    pd.DataFrame(rows).to_csv(out_csv, index=False)
    done = sum(1 for x in rows if x.get('has_headshot'))
    print(f'Done. {done}/{len(rows)} headshots saved to {HEADSHOT_DIR}')


if __name__ == '__main__':
    main()
