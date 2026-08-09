# 변호사 정치 성향 분석 파이프라인 프로세스

## 개요
AmLaw200 변호사들의 X(Twitter) 팔로잉 패턴을 분석해 정치 성향(θ)을 추정한다.
방법론: Barberá (2015) follower-based ideal point estimation (Correspondence Analysis).

---

## 전체 파이프라인 흐름

```
[원본 데이터]
Attorneys.xlsx (70,790명, 86개 로펌)
    ↓ split_names.py
attorney_list_split.xlsx (이름 분리, 전처리 완료)

[STEP 1] 핸들 검색 — x_test.py (Serper API)
    입력: attorney_list_split.xlsx
    출력: attorney_x_handles.xlsx
    방식: "First Last Firm attorney twitter" 구글 검색 (Serper)
    비용: 1크레딧/명 (무료 2,500 크레딧/월)
    현재: 500명 테스트 → 최종 전체 ~2,000명 목표
    결과: 39.8% hit rate (500명 중 199명 핸들 발견)

[STEP 2] X API 핸들 검증 — verify_handles.py (X API v2)
    입력: attorney_x_handles.xlsx
    출력: attorney_handles_verified.xlsx
    방식: GET /2/users/by?usernames=... (100명 배치)
    비용: X API Basic tier (실질적 무료 수준)
    결과: 발견된 핸들 전부 X에 실존 확인

[STEP 3] False Positive 필터링 (수동/자동)
    기준: X 표시 이름(X_name) vs 변호사 이름 비교
    - both_match: 이름+성 모두 포함 → 유지
    - last_only: 성만 포함 → 유지
    - first_only: 이름만 포함 → 제거 (동명이인 가능성 높음)
    - no_match: 둘 다 없음 → 제거
    결과: 199명 → 179명 (20명 제거)
    최종 신뢰 가능: 35.8% (500명 중 179명)

[STEP 4] Elite Referent Set 구축 — elite_accounts.py
    출력: elite_accounts.csv (614개 계정)
    소스: congress-legislators YAML + Voteview DW-NOMINATE + 하드코딩 보강
    구성: 의원(D/R 균형), 주지사, 미디어, 정치단체
    이미 완료 (API 키 불필요)

[STEP 5] Following 수집 — collect_followings.py (X API v2)
    입력: attorney_handles_verified.xlsx (Verified=True)
          elite_accounts.csv (user_id 컬럼 필요 ← 현재 없음, 해결 필요)
    출력: attorney_followings.parquet
    방식: GET /2/users/:id/following (변호사별 전체 팔로잉 목록 수집)
          → elite_accounts.csv의 user_id와 교집합만 저장
    rate limit: 15회/15분 → 61초/명 sleep 필수
    비용: X API Basic tier PAYG — 변호사당 ~$2 (주의!)
    예상 시간: 179명 × 61초 = 약 3시간

[STEP 6] 이념 점수 추정 — score_attorneys.py
    입력: attorney_followings.parquet
          elite_accounts.csv (dw_nominate 컬럼)
    출력: attorneys_scored.csv
    방식: Barberá CA (Correspondence Analysis)
          - 변호사×elite 이진 행렬 → SVD → θ 추출
          - elite DW-NOMINATE로 방향/스케일 보정
    레이블: θ < -0.33 → Liberal, -0.33~0.33 → Moderate, >0.33 → Conservative

[STEP 7] 로펌별 집계 — aggregate_firms.py
    입력: attorneys_scored.csv
    출력: firm_summary.csv
    결과: 로펌별 mean_θ, std_θ, n_scored, pct_liberal/moderate/conservative
```

---

## 컬럼 용어 정리

### attorney_x_handles.xlsx
| 컬럼 | 설명 |
|------|------|
| `Top Handle` | Serper에서 찾은 최적 X 핸들 후보 |
| `Match Reason` | 핸들 선택 근거: `last-match`(성 포함) / `first-match`(이름만) / `none` |
| `All Candidates` | Serper 결과에서 나온 모든 X 핸들 후보 목록 |
| `Status` | Serper API 호출 결과: `ok` / `blocked` |

### attorney_handles_verified.xlsx
| 컬럼 | 설명 |
|------|------|
| `Verified` | X API로 실존 확인 여부 (True/False) |
| `Verify_reason` | 검증 세부 이유 |
| → `name_match` | X API 찾음 + X 표시 이름에 변호사 성 포함 |
| → `no_name_match` | X API 찾음 + 이름 불일치 (동명이인 의심) |
| → `not_found` | X API에 해당 핸들 없음 |
| → `name_mismatch_filtered` | 수동 false positive 제거 |
| `X_name` | X 계정의 실제 표시 이름 |
| `X_followers_count` | X 팔로워 수 |

---

## 현재 진행 상태 (테스트 500명 기준)

- [x] STEP 1: 500명 Serper 검색 완료 → 199명 핸들 발견
- [x] STEP 2: 199명 X API 검증 완료 → 전부 실존
- [x] STEP 3: False positive 20개 제거 → 179명 신뢰 가능
- [x] STEP 4: Elite set 완료 (614개, API 키 불필요)
- [ ] STEP 5: Following 수집 진행 중 (179명, ~3시간)
- [ ] STEP 6: 이념 점수 추정 (STEP 5 완료 후)
- [ ] STEP 7: 로펌별 집계 (STEP 6 완료 후)

---

## 전체 규모 확대 시 계획

| 항목 | 테스트 (현재) | 전체 |
|------|-------------|------|
| Serper 검색 | 500명 (500크레딧) | ~2,000명 (2,000크레딧) |
| 예상 핸들 발견 | ~179명 | ~720명 |
| Following 수집 시간 | ~3시간 | ~12시간 |
| X API 비용 | ~$358 | ~$1,440 |

> ⚠️ X API PAYG 비용 주의: following 엔드포인트가 레코드당 과금.
> 전체 확대 전 500명 테스트 결과 비용 확인 필수.

---

## 알려진 이슈 / 주의사항

1. **elite_accounts.csv에 user_id 없음**: collect_followings.py가 elite user_id와 교집합을 계산하는데, 현재 elite_accounts.csv에 user_id 컬럼이 없어 following 수집이 의미없게 됨. → X API로 elite 핸들→user_id 매핑 필요.
2. **쿼리 전략 변경 이력**: 원래 `"이름" "로펌" site:x.com` 방식 → organic 0개 문제 → `이름 로펌 attorney twitter` 방식으로 변경.
3. **False positive 패턴**: 성만 같은 동명이인이 많음 (예: Saxon, Cohn, Johnson). `last-match`도 30~40%는 동명이인.
4. **ANTHROPIC_API_KEY**: 파이프라인에서 실제로 사용하지 않음. check_env.py 경고 무시해도 됨.
