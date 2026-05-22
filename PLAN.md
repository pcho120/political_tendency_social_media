# Twitter 기반 미국 변호사 정치성향 추정 — PoC 계획서

**작성일**: 2026-05-06 (마지막 업데이트: 2026-05-15)
**상태**: 매칭 가능성 검증 단계 (Stage 2 hit-rate pilot)
**이전 접근**: DIME 매칭 방식 (폐기, scripts/output/data 모두 삭제)

---

## 0. 결정 요약

| 항목 | 결정 |
|---|---|
| **방법론** | Barberá (2015) follower-based ideal point estimation |
| **변호사→Twitter 매칭** | B4 하이브리드 (로펌 웹 스크래핑 + X Search API + bio NLP 검증) |
| **데이터 소스** | X API v2 (`following` 엔드포인트 중심) |
| **최종 목표** | AmLaw200 엑셀 변호사 **70,790명 전체** 추정 |
| **현재 PoC 단계** | Stage 2 매칭 가능성(hit rate) 사전 검증 — Stage 3 진입 전 GO/NO-GO 게이트 |
| **산출물** | `attorneys_scored.csv`, `matches.csv`, `report.md` (이전 DIME 산출물과 동일 포맷) |

---

## 0.5. 매칭 가능성 검증 결과 (2026-05-15)

Stage 3(이념 추정)는 Stage 2(X 매칭) hit rate 가정에 전적으로 의존. 따라서 Stage 2를 인라인 검색(Exa)으로 사전 검증.

| Pilot | 모집단 | 표본 | 검증 X 매칭 | 비고 |
|---|---|---|---|---|
| 1 | Latham US Partner | 18명 | **0 / 18 (0%)** | LinkedIn 5/18 (28%) |
| 2 | Rutan & Tucker (regional, seed=42 무작위) | 20명 | **0 / 20 (0%)** | LinkedIn 10/20 (50%), 미검증 X 후보 2건 (낮은 신뢰) |
| 3 | AmLaw200 stratified (79 firms × 2명, seed=42) | 158명 | **진행 중** (background librarian) | 결과 수신 후 본 표 업데이트 |

**도구 제약**: `webfetch https://x.com/...` 봇 차단 → 직접 검증 불가, Exa snippet + 외부 corroboration에 의존.

**GO/NO-GO 기준** (Pilot 3 결과 기반):
- 검증 X hit rate **≥ 15%** → Stage 3 진입, 70,790 전체 확장
- **5–15%** → 사용자에 보고, 부분 표본만 추정 또는 hybrid 시그널 추가
- **< 5%** → X-only 방법론 폐기 권고, LinkedIn/FEC/DIME 결합 등 대안 제안

---

## 1. 학계 근거

### 핵심 방법론
- **Barberá, P. (2015)** "Birds of the Same Feather Tweet Together: Bayesian Ideal Point Estimation Using Twitter Data" *Political Analysis* 23(1): 76-91
  - PDF: http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf
  - 검증: DW-NOMINATE와 r ≈ 0.86-0.89

### Post-Musk 검증된 후속 구현 (2022-2026)
- **Vendeville et al. (2025)** "Mapping the political landscape from data traces" — 979k X 사용자 대상 다차원 follower-based scaling — https://hal.science/hal-05222448
- **Hanley et al. (2025)** "Twits, Toxic Tweets" — 89.6M tweets, 43k 사용자 correspondence analysis — GitHub: https://github.com/hanshanley/twits
- **sdmccabe/new-tweetscores (2021)** — Python 포팅 베이스로 차용 가능 — https://github.com/sdmccabe/new-tweetscores

### 폐기된 도구
- **`tweetscores` (R, Barberá 본인)**: 2021 마지막 업데이트, Twitter API v1.1 의존 → **사용 불가**

---

## 2. 파이프라인

```
[Stage 1] 변호사 명단 추출
  AmLaw200_2025...xlsx → Top 10 로펌 필터 → name + firm 정규화
        ↓ data/top10_partners.csv

[Stage 2] 변호사 → X handle 매칭 (B4 하이브리드)
  ├─ B1: 로펌 변호사 디렉토리 스크래핑 (프로필에서 twitter.com 링크 추출)
  └─ B2: X Search API ("FirstName LastName" + lawyer/attorney/firm)
       ↓ B5: bio NLP 검증 (LLM: "Is this person a lawyer at [firm]?")
        ↓ data/twitter_matches.csv

[Stage 3] Ideology 추정 (Barberá A1)
  ├─ 3a. Elite referent set 구축 (~600 accounts, DW-NOMINATE 매핑)
  ├─ 3b. 매칭된 변호사 each → GET /2/users/:id/following 수집
  └─ 3c. Correspondence analysis (lawyer × elite binary matrix → θ)
        ↓

[Stage 4] 분류 + 리포트
  θ → quantile cutoff → left/center/right
  + confidence (bio match 강도 + n_elite_followed)
  → output/attorneys_scored.csv, output/matches.csv, output/report.md
```

---

## 3. 단계별 상세

### Stage 1: 변호사 명단
- **입력**: `AmLaw200_2025 Rank_gross revenue_with_websites_attorneys.xlsx` (프로젝트 루트)
- **필터**: AmLaw Top 10 로펌, title이 partner류만 (PoC 단순화)
- **정규화**: 이름 (lowercase, suffix 제거), 로펌명 (alias 매핑)
- **출력**: `data/top10_partners.csv` — `attorney_id, name_normalized, firm_normalized, office, title`

### Stage 2: Twitter 매칭 (가장 어려움)

#### B1 — 로펌 디렉토리 스크래핑
- Top 10 로펌 각각의 변호사 프로필 URL 패턴 조사
- 각 프로필에서 `twitter.com/...` 또는 `x.com/...` 링크 정규식 추출
- **예상 hit rate**: 5-15% (대부분 변호사가 공식 트위터 미노출)

#### B2 — X Search API
- 쿼리 패턴: `"FirstName LastName" lawyer OR attorney OR partner [firmname_keyword]`
- 결과 후보들에 대해 bio 검증으로 필터링
- 동명이인 처리: 후보 ≥2명 시 confidence='low'로 마킹

#### B5 — Bio NLP 검증 (정밀도 핵심)
- 후보 1명당 LLM 호출 1건
- 프롬프트: `"Bio: '{bio_text}'. Is this person likely a lawyer/attorney at {firm}? Answer yes/no/maybe."`
- 모델: GPT-4o-mini 정도 (호출당 ~$0.0001, 1500회 ≈ $0.15)

**예상 매칭률**: 1,200명 중 100-250명 (10-20%)

### Stage 3: Barberá 방법론

#### 3a. Elite referent set (~600 accounts)
| 카테고리 | 개수 | 출처 |
|---|---|---|
| 119th Congress | ~530 | https://github.com/alexlitel/congresstweets-accounts |
| 주요 미디어 | ~30 | NYT, WSJ, Fox News, MSNBC, CNN, Politico 등 (수동 큐레이션) |
| SCOTUS + 법학 elite | ~30 | SCOTUSblog, Lawfare, Above the Law, 주요 law professors |

- 각 elite의 ideal point φ는 **DW-NOMINATE** (https://voteview.com) 에서 매핑

#### 3b. Following 수집
- API: `GET /2/users/:id/following`
- Rate limit: 300 req/15min (충분, ~250명 매칭 시 30분 이내)
- elite 계정만 필터링하여 sparse binary matrix 구축

#### 3c. Correspondence analysis
- **라이브러리**: `prince` (Python, CA 표준) 또는 `sdmccabe/new-tweetscores` 차용
- **입력**: lawyer × elite binary follow matrix
- **출력**: 각 변호사의 첫 번째 차원 좌표 = θ (이념 점수)
- **검증 기준**: elite의 추정 θ vs DW-NOMINATE 상관계수 **r > 0.85** 충족 필요. 미달 시 PoC 결과 신뢰성 의문 → referent set 재구축

### Stage 4: 분류 + 리포트
- **Cutoff** (학계 표준 quantile 기반):
  - θ < -0.5 → left
  - -0.5 ≤ θ ≤ 0.5 → center
  - θ > 0.5 → right
- **Confidence**:
  - **high**: bio match 강함 + elite follow ≥10
  - **medium**: bio match 중간 + elite follow 5-9
  - **low**: 둘 중 하나만 또는 elite follow 3-4
- **출력 컬럼**: `attorney_id, name, firm, twitter_handle, theta, bucket, confidence, n_elite_followed, bio_match_score`

---

## 4. Coverage 예상치 (정직)

| 단계 | 비율 | Top 10 partners ~1,200명 기준 |
|---|---|---|
| Twitter 계정 보유 | 15-25% | 180-300 |
| 매칭 성공 (B4) | 40-70% | 70-210 |
| ≥3 elite follow (Barberá 최소 기준) | 60-80% | 40-170 |
| **최종 가용 추정치** | **3-15%** | **40-170명** |

> ⚠️ DIME 방식 16.9%보다 **확실히 낮을 가능성 높음**. 단, Twitter는 더 최신이며 현재 활동을 반영. 미매칭 85%+는 본질적으로 추정 불가 (no public Twitter presence).

---

## 5. X API vs 대안 서비스 비교

| 옵션 | 비용 (PoC ~10k 호출) | Rate limit | 합법성 | 안정성 | 권장 |
|---|---|---|---|---|---|
| **X API v2 (공식)** | $0~$190 (정책 확인 필요)¹ | 300 req/15min | ✅ 공식 | ✅ 99%+ | ⭐ **권장** |
| Apify Twitter Scraper | ~$12-20 | 액터별 상이 | ⚠️ ToS 위반 가능 | 중 | 비추 |
| Bright Data dataset | $500-1,000+ | 무관 | ✅ 합법 | ✅ 높음 | 과잉 |
| twscrape (OSS) | 무료 | 본인 계정 의존 | ❌ 계정 정지 위험 | 낮음 (X 변경 시 깨짐) | 비추 |
| Scweet/snscrape | 무료 | 동상 | ❌ ToS 위반 | 매우 낮음 | 비추 |

¹ **비용 불확실성**: 두 차례 조사 결과 상충
- 조사 A: `following` 엔드포인트는 크레딧 무소모 (rate limit만 제약) → **사실상 무료**
- 조사 B: pay-per-use 환산 시 ~$190
- **시작 시점에 https://docs.x.com/x-api/getting-started/pricing 직접 확인 필요**

**결정**: **X API v2 사용**. 비용이 $0이든 $190이든 PoC 규모에선 모두 수용 가능. 합법성/안정성에서 압도적.

### Setup
1. https://developer.x.com 가입
2. Project + App 생성
3. Bearer Token 확보
4. Python: `pip install tweepy`

---

## 6. 학계 정직성 보장

- 모든 산출물에 명시: "Estimated via Barberá (2015) follower-based method, replicated per Vendeville et al. (2025)"
- 미매칭 85%+는 **추정 불가**로 명시
- Validation 섹션 필수: elite의 추정 θ vs DW-NOMINATE 상관계수를 report.md에 첨부

---

## 7. 리스크 & 대응

| 리스크 | 확률 | 대응 |
|---|---|---|
| 변호사 매칭률 < 5% | 중 | PoC 실패 인정, 매칭 전략 재설계 |
| Elite calibration r < 0.85 | 낮음 | Vendeville 코드 직접 차용, referent set 확장 |
| X API rate limit 병목 | 낮음 | 300 req/15min은 PoC에 충분 |
| 동명이인 오매칭 | 중 | bio NLP 임계값 상향, low confidence는 헤드라인 제외 |
| 좌편향 극단 (변호사=좌 다수) | 높음 | DIME 결과(좌 79%)와 비교 — 같은 방향이면 노이즈 아님 |
| X API 가격 정책 변경 | 중 | 시작 전 가격 재확인, Apify로 fallback 가능 |

---

## 8. 외부 의존성

- **X API**: developer.x.com 가입 필요 (현재 미확보)
- **DW-NOMINATE 데이터**: https://voteview.com (무료)
- **Congressional Twitter accounts**: https://github.com/alexlitel/congresstweets-accounts (무료, 활발히 유지됨)
- **LLM** (bio 검증): GPT-4o-mini 또는 동급, 1500회 ≈ $0.15
- **참고 코드**: `sdmccabe/new-tweetscores` (Python, CA 구현)

---

## 9. 미결정 / 다음 의사결정 필요 사항

1. **X API key 확보**: 직접 가입 vs 기존 키 사용 vs 대안 서비스
2. **Stage 1 실행 후 결정**: Top 10 로펌 변호사 디렉토리 스크래핑 가능성 (어떤 로펌은 차단 가능)
3. **Elite referent set 큐레이션**: 119th Congress만 vs 미디어/SCOTUS 추가 (정확도 vs 작업량)
4. **LLM bio 검증 모델 선택**: GPT-4o-mini / Claude Haiku / 로컬 모델

---

## 10. 참고 URL

**API 공식 문서**
- X API v2 Following: https://docs.x.com/x-api/users/follows/introduction
- X API Rate Limits: https://docs.x.com/x-api/fundamentals/rate-limits
- X API Pricing: https://docs.x.com/x-api/getting-started/pricing

**핵심 논문**
- Barberá (2015) Political Analysis: http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf
- Vendeville et al. (2025): https://hal.science/hal-05222448/file/Vendeville%20et%20al%202025%20preprint.pdf
- Hanley et al. (2025): https://www.hanshanley.com/files/CSCW_Twits.pdf

**코드 & 데이터**
- new-tweetscores (Python 베이스): https://github.com/sdmccabe/new-tweetscores
- Hanley 구현체: https://github.com/hanshanley/twits
- Congress accounts: https://github.com/alexlitel/congresstweets-accounts
- DW-NOMINATE: https://voteview.com
