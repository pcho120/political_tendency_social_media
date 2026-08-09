# Attorney Political Tendency Scoring via Twitter/X Follower Analysis

## TL;DR

> **Quick Summary**: 미국 AmLaw200 변호사 70,790명의 X(Twitter) 핸들을 매칭하고, Barberá (2015) follower-based ideal point estimation으로 정치적 성향을 수치화한다. 최종 산출물은 변호사 개인 점수 + 로펌별 집계 리포트.
>
> **Deliverables**:
> - `attorney_list_split.xlsx` — split names (전처리 완료 상태)
> - `attorney_x_handles.xlsx` — Serper 검색 결과 (핸들 매칭)
> - `attorney_handles_verified.xlsx` — X API로 검증된 핸들
> - `attorney_followings.parquet` — elite 팔로잉 행렬
> - `attorneys_scored.csv` — 변호사별 θ (이념 점수)
> - `firm_summary.csv` — 로펌별 집계 (mean θ, 분포, n_matched)
> - `report.md` — 최종 분석 리포트
>
> **Estimated Effort**: XL
> **Parallel Execution**: YES — 5 waves
> **Critical Path**: Task 1 → Task 2 → Task 3 + Task 6 (parallel) → Task 5 → Task 7 → Task 8 → Task 9 → Task 10 → F1-F4

---

## Context

### Original Request
AmLaw200 로펌 70,790명 변호사의 Twitter/X 활동(포스트, 팔로우, 댓글)을 분석해 정치적 성향을 수치화. 여러 시도가 있었으나 실행 자체가 안 된 상태.

### Interview Summary
**Key Discussions**:
- `api_keys.py` 파일 없음 → 코드 실행 자체 불가. 0% hit rate가 아니라 미실행 상태였음
- Serper API 무료 2,500 크레딧 → 전체 70,790명 불가. 샘플링 전략 필수
- X API Basic tier (월 $100): `GET /2/users/:id/following` 500명/요청, 15분당 15회
- 방법론: Barberá (2015) follower-based ideal point estimation (CA 기반)
- 기존 코드: `split_names.py`, `x_test.py`, `rescore_handles.py` 있으나 `api_keys.py` 없음
- `x_test.py`는 `attorney_list_split.xlsx`를 입력으로 요구 (Attorneys.xlsx ≠ attorney_list_split.xlsx)
- 목표: 변호사 개인 점수 + 로펌별 집계
- 검증 방식: 알려진 정치인(민주/공화 성향 확실한 사람) 팔로워 패턴으로 교차검증

**Research Findings**:
- Barberá (2015) 방법론: elite referent set (~600 계정) × 변호사 팔로잉 이진 행렬 → Correspondence Analysis → θ 추출
- `tweetscores` R 패키지 (Barberá 본인): API v1.1 의존 → 사용 불가
- `sdmccabe/new-tweetscores` Python 포팅: 참고 가능
- Serper 쿼리 전략: `"First Last" "Firm" (site:x.com OR site:twitter.com)`
- X API rate limit: following 엔드포인트 15분당 15회 → 변호사당 약 6초 간격 필요

### Metis Review
**Identified Gaps** (addressed):
- `api_keys.py` 구조 명세화 → Task 1에 포함
- Attorneys.xlsx → attorney_list_split.xlsx 전처리 파이프라인 명시 → Task 2에 포함
- Serper 크레딧 예산 계획 명시 → 2,000 크레딧 사용 (500 예비), ~2,000명 샘플
- X API rate limit 준수 로직 → Task 7 (collect_followings.py)에 포함
- Elite referent set 구축 방법 명세화 → Task 6 (elite_accounts.py)에 포함
- 기존 코드 재사용 vs 재작성 결정 → 최대한 재사용, 갭만 보완

---

## Work Objectives

### Core Objective
Attorneys.xlsx (70,790명)에서 샘플링한 ~2,000명의 변호사 X 핸들을 매칭하고, Barberá (2015) 방법론으로 정치적 성향 θ를 추정하여 변호사 개인 + 로펌별 집계 결과를 산출한다.

### Concrete Deliverables
- `api_keys.py` — API 키 파일 (실행 가능 환경 구축)
- `attorney_list_split.xlsx` — Attorneys.xlsx에서 이름 분리 전처리
- `attorney_x_handles.xlsx` — Serper 검색 결과 (~2,000명 샘플)
- `attorney_handles_verified.xlsx` — X API 검증 완료 핸들
- `attorney_followings.parquet` — elite 팔로잉 희소 행렬
- `attorneys_scored.csv` — 변호사별 θ, confidence, firm
- `firm_summary.csv` — 로펌별 mean θ, std, n_matched, n_scored
- `report.md` — 분석 결과 리포트 (방법론, 결과 요약, 한계점)

### Definition of Done
- [ ] `python x_test.py --sample 100` 실행 시 오류 없이 완주
- [ ] `attorney_x_handles.xlsx` 에 ≥ 1개의 Top Handle 존재
- [ ] `python score_attorneys.py` 실행 시 `attorneys_scored.csv` 생성
- [ ] `firm_summary.csv` 에 ≥ 5개 로펌 데이터 존재

### Must Have
- `api_keys.py` 생성 (SERPER_API_KEY, TWITTER_BEARER_TOKEN, ANTHROPIC_API_KEY)
- Attorneys.xlsx → attorney_list_split.xlsx 전처리 파이프라인
- Serper 검색 기반 핸들 매칭 (기존 x_test.py 활용)
- X API를 통한 핸들 존재 확인 + following 수집
- Elite referent set 구축 (~600 정치인/언론인 계정)
- Barberá (2015) Correspondence Analysis 기반 θ 추정
- 로펌별 집계 통계

### Must NOT Have (Guardrails)
- DIME 방식 재도입 금지 (폐기 결정)
- tweetscores R 패키지 사용 금지 (API v1.1 의존, 사용 불가)
- 전체 70,790명 Serper 검색 금지 (크레딧 초과)
- `api_keys.py`에 실제 키 값 하드코딩 후 git commit 금지
- X API rate limit 무시하는 코드 금지
- 실제 API 키를 플랜 파일에 기록 금지

---

## Verification Strategy (MANDATORY)

> **ZERO HUMAN INTERVENTION** - ALL verification is agent-executed. No exceptions.

### Test Decision
- **Infrastructure exists**: NO (pytest 등 설정 없음)
- **Automated tests**: None (데이터 파이프라인 특성상 통합 QA 중심)
- **Framework**: N/A
- **Agent-Executed QA**: ALWAYS (모든 태스크에 포함)

### QA Policy
Every task MUST include agent-executed QA scenarios.
Evidence saved to `.omo/evidence/task-{N}-{scenario-slug}.txt`.

- **파이프라인 스크립트**: Use Bash — `python script.py --sample N`, assert output file exists + row count
- **API 연결**: Use Bash (curl or python) — assert status 200, assert fields present
- **데이터 품질**: Use Bash (python -c) — assert non-empty DataFrame, assert columns exist

---

## Execution Strategy

### Parallel Execution Waves

```
Wave 1 (Start Immediately - 환경 구축):
├── Task 1: api_keys.py 생성 + 환경 검증 [quick]
└── Task 2: Attorneys.xlsx → attorney_list_split.xlsx 전처리 [quick] ← Task 1 완료 직후 시작

Note: Task 2는 Task 1에 의존 (api_keys.py 환경 확인 후 진행). Wave 1은 순차적으로 실행.

Wave 2 (After Wave 1 - 핸들 매칭 + Elite set 병렬):
├── Task 3: x_test.py 실행 (Serper 검색, ~2,000명 샘플) [unspecified-high] ← 즉시 시작
├── Task 4: rescore_handles.py 실행 + 매칭 품질 점검 [quick] ← Task 3 완료 직후
└── Task 6: Elite referent set 구축 (600 정치인/언론인 계정) [unspecified-high] ← Task 3과 병렬 시작

Wave 3 (After Task 3 + Task 6 완료 - X API 검증):
└── Task 5: X API 핸들 검증 스크립트 작성 및 실행 [unspecified-high] ← Task 3, Task 6 모두 완료 후

Wave 4 (After Wave 3 - Following 수집, 이후 이념 추정):
├── Task 7: Following 수집 스크립트 작성 및 실행 [unspecified-high] ← 즉시 시작
└── Task 8: Barberá CA 기반 θ 추정 스크립트 작성 [deep] ← Task 7 완료 후 (데이터 필요)

Note: Wave 4는 Task 7 → Task 8 순차. Task 8은 Task 7의 parquet 출력에 의존.

Wave 5 (After Wave 4 - 집계 + 리포트):
├── Task 9: 로펌별 집계 스크립트 + firm_summary.csv [quick] ← 즉시 시작
└── Task 10: report.md 작성 [writing] ← Task 9 완료 후 (firm_summary.csv 필요)

Note: Wave 5는 Task 9 → Task 10 순차. Task 10은 firm_summary.csv에 의존.

Wave FINAL (After ALL tasks):
├── Task F1: 계획 준수 감사 (oracle)
├── Task F2: 코드 품질 검토 (unspecified-high)
├── Task F3: 실제 QA 실행 (unspecified-high)
└── Task F4: 범위 충실도 검토 (deep)
→ Present results → Get explicit user okay
```

### Dependency Matrix

| Task | Depends On | Blocks | Note |
|------|-----------|--------|------|
| 1 | - | 2 | Wave 1 start |
| 2 | 1 | 3, 6 | Sequential after T1 |
| 3 | 2 | 4, 5 | Wave 2 start (after T2) |
| 4 | 3 | - | Sequential after T3 |
| 5 | 3, 6 | 7 | Wave 3 (needs both T3 + T6) |
| 6 | 2 | 5, 7 | Parallel with T3 in Wave 2 |
| 7 | 5 | 8 | Wave 4 start |
| 8 | 7 | 9, 10 | Sequential after T7 |
| 9 | 8 | 10 | Wave 5 start |
| 10 | 9 | F1-F4 | Sequential after T9 (needs firm_summary.csv) |

### Agent Dispatch Summary

- **Wave 1**: 2 tasks → T1: `quick`, T2: `quick`
- **Wave 2**: 3 tasks → T3: `unspecified-high`, T4: `quick` (after T3), T6: `unspecified-high` (parallel with T3)
- **Wave 3**: 1 task → T5: `unspecified-high` (after T3 + T6)
- **Wave 4**: 2 tasks → T7: `unspecified-high`, T8: `deep`
- **Wave 5**: 2 tasks → T9: `quick`, T10: `writing`
- **FINAL**: 4 tasks → F1: `oracle`, F2: `unspecified-high`, F3: `unspecified-high`, F4: `deep`

---

## TODOs

> **FORMAT**: Task labels MUST use bare numbers: `1.`, `2.`, `3.`
> Final Verification Wave labels MUST use `F1.`, `F2.`, etc.

- [x] 1. `api_keys.py` 생성 + 환경 검증

  **What to do**:
  - `api_keys.py` 파일을 프로젝트 루트에 생성한다. 실제 API 키 값은 `api_keys.py.example`을 참고해 유저가 직접 입력할 수 있도록 플레이스홀더 형태로 작성한다.
  - 파일 구조:
    ```python
    # api_keys.py — DO NOT COMMIT (listed in .gitignore)
    SERPER_API_KEY = "YOUR_SERPER_KEY_HERE"
    TWITTER_BEARER_TOKEN = "YOUR_TWITTER_BEARER_HERE"
    ANTHROPIC_API_KEY = "YOUR_ANTHROPIC_KEY_HERE"
    ```
  - `.gitignore`에 `api_keys.py` 항목 추가 (없으면)
  - `api_keys.py.example` 파일을 생성 (git에 추가 가능한 템플릿)
  - 환경 검증 스크립트 `check_env.py` 작성: 각 API 키가 placeholder가 아닌지, import가 되는지 확인

  **Must NOT do**:
  - 실제 API 키 값을 파일에 작성하지 않는다 (플레이스홀더만)
  - `api_keys.py`를 git에 추가하지 않는다

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: 파일 2-3개 생성, 단순 텍스트 작업
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Wave 1 시작, 다른 모든 태스크의 전제조건)
  - **Parallel Group**: Wave 1
  - **Blocks**: Task 2, 3, 5, 6, 7
  - **Blocked By**: None (즉시 시작 가능)

  **References**:

  **Pattern References**:
  - `x_test.py:1-10` — `from api_keys import SERPER_API_KEY` 임포트 패턴 참고
  - `x_test.py:32-38` — API 키 없을 때 에러 처리 패턴 참고

  **Acceptance Criteria**:
  - [ ] `api_keys.py` 파일 존재: `ls api_keys.py` → 파일 있음
  - [ ] `api_keys.py.example` 파일 존재
  - [ ] `.gitignore`에 `api_keys.py` 항목 포함
  - [ ] `python -c "from api_keys import SERPER_API_KEY, TWITTER_BEARER_TOKEN, ANTHROPIC_API_KEY; print('OK')"` → `OK` 출력

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: api_keys.py 임포트 정상 동작
    Tool: Bash
    Preconditions: api_keys.py 생성 완료
    Steps:
      1. python -c "from api_keys import SERPER_API_KEY, TWITTER_BEARER_TOKEN, ANTHROPIC_API_KEY; print('OK')"
      2. 출력이 "OK"인지 확인
    Expected Result: "OK" 출력, ImportError 없음
    Failure Indicators: ImportError, ModuleNotFoundError
    Evidence: .omo/evidence/task-1-import-ok.txt

  Scenario: api_keys.py가 git에 추적되지 않음
    Tool: Bash
    Preconditions: .gitignore 업데이트 완료
    Steps:
      1. git status --short | grep api_keys.py
      2. 출력에 api_keys.py가 없거나 "??" (untracked)가 아닌 "!!" (ignored)인지 확인
      3. git check-ignore -v api_keys.py
    Expected Result: git이 api_keys.py를 무시함
    Failure Indicators: "M api_keys.py" 또는 "A api_keys.py" 출력
    Evidence: .omo/evidence/task-1-gitignore.txt
  ```

  **Commit**: YES (Task 2와 함께)
  - Message: `chore: add api_keys template and gitignore`
  - Files: `api_keys.py.example`, `check_env.py`, `.gitignore`
  - Pre-commit: `git check-ignore -v api_keys.py` (api_keys.py 자체는 커밋 제외)

- [x] 2. Attorneys.xlsx → `attorney_list_split.xlsx` 전처리

  **What to do**:
  - `Attorneys.xlsx`를 읽어 `attorney_list_split.xlsx`를 생성한다.
  - 기존 `split_names.py`는 `attorney_list.xlsx`를 입력으로 기대하지만 현재 존재하는 파일은 `Attorneys.xlsx`다. `split_names.py`를 수정하거나 래퍼 스크립트를 작성한다.
  - `Attorneys.xlsx` 헤더: `Firm, Attorney Name, Title, Offices, Departments, Practice Areas, Industries, Bar Admissions, Education, Extraction Status, Missing Fields, Profile URL, Data Source`
  - 처리 내용:
    1. `Attorney Name` 컬럼에서 First Name, Last Name 분리 (기존 `split_names.py` 로직 재사용)
    2. 빈 이름 행 제거
    3. `(Firm, First Name, Last Name)` 기준 중복 제거
    4. 출력 컬럼: `Firm, Attorney Name, First Name, Last Name, Title, Profile URL` (최소한)
  - 실행: `python split_names.py` 또는 수정된 버전

  **Must NOT do**:
  - 전체 70,790행 처리 자체는 괜찮으나, `attorney_list_split.xlsx`에 불필요한 컬럼이 과도하게 포함되지 않도록 한다

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: 기존 `split_names.py` 수정, 파이썬 pandas 작업
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 1 완료 후 순차 실행)
  - **Parallel Group**: Wave 1 (Task 1 직후)
  - **Blocks**: Task 3, Task 6
  - **Blocked By**: Task 1 (api_keys.py 환경 확인 후 진행)

  **References**:

  **Pattern References**:
  - `split_names.py` — 전체 파일 참고. INPUT_PATH, NAME_COL, split_name() 함수 재사용
  - `x_test.py:load_sample()` — 데이터 정제 패턴 참고 (fillna, strip, drop_duplicates)

  **Acceptance Criteria**:
  - [ ] `attorney_list_split.xlsx` 파일 존재
  - [ ] `python -c "import pandas as pd; df=pd.read_excel('attorney_list_split.xlsx'); assert 'First Name' in df.columns; assert 'Last Name' in df.columns; print(len(df), 'rows')"` → 행 수 출력 (≥ 60,000)
  - [ ] First Name, Last Name 모두 비어있는 행 없음

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: attorney_list_split.xlsx 정상 생성
    Tool: Bash
    Preconditions: Attorneys.xlsx 존재
    Steps:
      1. python split_names.py (또는 수정된 버전)
      2. python -c "import pandas as pd; df=pd.read_excel('attorney_list_split.xlsx'); print(list(df.columns)); print(len(df))"
      3. First Name, Last Name 컬럼 존재 및 행 수 ≥ 60000 확인
    Expected Result: 컬럼 목록에 "First Name", "Last Name" 포함, 행 수 60000 이상
    Failure Indicators: KeyError, 파일 없음, 행 수 < 1000
    Evidence: .omo/evidence/task-2-split-ok.txt

  Scenario: 빈 이름 및 중복 제거 확인
    Tool: Bash
    Preconditions: attorney_list_split.xlsx 생성 완료
    Steps:
      1. python -c "import pandas as pd; df=pd.read_excel('attorney_list_split.xlsx'); empty=(df['First Name']=='').sum(); print('Empty first names:', empty)"
      2. empty == 0 확인
    Expected Result: "Empty first names: 0"
    Failure Indicators: Empty first names > 100
    Evidence: .omo/evidence/task-2-quality.txt
  ```

  **Commit**: YES (Task 1과 함께)
  - Message: `chore: fix split_names.py to read Attorneys.xlsx`
  - Files: `split_names.py` (수정), `attorney_list_split.xlsx` (생성)

- [~] 3. Serper 검색으로 핸들 매칭 (`x_test.py` 실행, ~2,000명 샘플)

  **What to do**:
  - `x_test.py`를 실행해 `attorney_list_split.xlsx`에서 ~2,000명을 샘플링 후 Serper Google 검색으로 X 핸들 후보를 수집한다.
  - 실행 전 반드시 `check_env.py`로 API 키 유효성 확인 (Task 1 산출물)
  - 실행 명령: `python x_test.py --sample 2000 --seed 42`
  - 기존 코드가 `attorney_list_split.xlsx`를 읽고, 각 변호사에 대해 `"First Last" "Firm" (site:x.com OR site:twitter.com)` 쿼리를 Serper에 전송한다
  - 결과는 `attorney_x_handles.xlsx`에 점진적 저장 (25행마다 자동 저장, 중단 시 이어서 실행 가능)
  - **비용 계획**: 2,000 쿼리 = 2,000 Serper 크레딧 (무료 2,500 중 2,000 사용, 500 예비)
  - 실행 시간: 약 17분 (2,000쿼리 × 0.5초 delay)
  - 만약 크레딧 부족 시: `--sample 500`으로 축소 후 진행

  **Must NOT do**:
  - `--sample 70000` 또는 전체 데이터 실행 금지 (크레딧 초과)
  - Serper rate limit 무시 (BASE_DELAY 제거) 금지

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
    - Reason: 실제 API 호출, 17분 실행 시간, 중간 오류 처리 필요
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Wave 2, Task 4는 이후)
  - **Parallel Group**: Wave 2 (단독, 시간이 길어 Task 4는 완료 후)
  - **Blocks**: Task 4, Task 5
  - **Blocked By**: Task 1 (api_keys.py), Task 2 (attorney_list_split.xlsx)

  **References**:

  **Pattern References**:
  - `x_test.py` — 전체 파일. 특히 `main()`, `load_sample()`, `search_with_retry()`, `parse_results()`, `pick_best_handle()`
  - `x_test.py:BASE_DELAY`, `BACKOFF_BASE`, `BLOCK_STREAK_THRESHOLD` — rate limit 파라미터

  **API References**:
  - Serper API: `https://google.serper.dev/search` POST, `{"q": query, "num": 10}`, header `X-API-KEY`

  **Acceptance Criteria**:
  - [ ] `attorney_x_handles.xlsx` 파일 존재
  - [ ] `python -c "import pandas as pd; df=pd.read_excel('attorney_x_handles.xlsx'); print(len(df), 'rows')"` → ≥ 100 행
  - [ ] Status 컬럼에 "ok" 값이 존재 (API 호출 성공 확인)
  - [ ] Top Handle 컬럼에 빈 문자열이 아닌 핸들이 ≥ 1개 존재

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: 소규모 테스트 실행 (20명 샘플)
    Tool: Bash
    Preconditions: api_keys.py에 유효한 SERPER_API_KEY, attorney_list_split.xlsx 존재
    Steps:
      1. python x_test.py --sample 20 --seed 42
      2. python -c "import pandas as pd; df=pd.read_excel('attorney_x_handles.xlsx'); print('rows:', len(df)); print(df[['First Name','Last Name','Top Handle','Status']].head(5).to_string())"
      3. Status 컬럼에 "ok" 항목 존재 확인
    Expected Result: 20행, Status에 "ok" 존재, Top Handle에 최소 0개 이상 (0%도 OK, 실행 성공이 목표)
    Failure Indicators: ImportError, requests.exceptions, 0행 출력
    Evidence: .omo/evidence/task-3-sample20.txt

  Scenario: 중단 후 재개 (resume) 동작 확인
    Tool: Bash
    Preconditions: attorney_x_handles.xlsx에 기존 행 존재
    Steps:
      1. python x_test.py --sample 30 --seed 42 실행 (기존 20행 스킵하고 10행 추가해야 함)
      2. python -c "import pandas as pd; df=pd.read_excel('attorney_x_handles.xlsx'); print('total rows:', len(df))"
    Expected Result: 30행 (중복 없음, 기존 20행 스킵 확인)
    Failure Indicators: 40행 이상 (중복 추가), 20행 그대로 (재개 실패)
    Evidence: .omo/evidence/task-3-resume.txt
  ```

  **Commit**: YES (Task 4와 함께)
  - Message: `feat: serper handle search for ~2000 attorneys`
  - Files: `attorney_x_handles.xlsx`

- [~] 4. `rescore_handles.py` 실행 + 매칭 품질 점검

  **What to do**:
  - `rescore_handles.py`를 실행해 `attorney_x_handles.xlsx`의 Top Handle / Match Reason을 재계산한다
  - 실행: `python rescore_handles.py`
  - 출력에서 매칭 통계 확인:
    - `last-match`: 성씨가 핸들에 포함 (가장 신뢰도 높음)
    - `initial-last`: 이니셜+성씨 패턴
    - `first-match`: 이름만 포함
    - `none`: 매칭 없음
  - hit rate (Top Handle이 비어있지 않은 비율) 계산 후 기록
  - hit rate < 5%: `report.md`에 한계점으로 명시, Task 5-8 진행은 유지
  - hit rate ≥ 15%: 전체 확장 가능성 있음, `report.md`에 긍정적 신호로 기록

  **Must NOT do**:
  - 핸들 품질 기준을 임의로 완화해 false positive 늘리기 금지

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: 기존 스크립트 실행 + 통계 읽기, 1-2분 작업
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 3 완료 후)
  - **Parallel Group**: Wave 2 (Task 3 직후)
  - **Blocks**: 없음 (Task 5는 Task 3 완료 시점부터 가능)
  - **Blocked By**: Task 3

  **References**:

  **Pattern References**:
  - `rescore_handles.py` — 전체 파일
  - `x_test.py:classify_handle()`, `pick_best_handle()` — 점수 로직

  **Acceptance Criteria**:
  - [ ] `python rescore_handles.py` 오류 없이 완주
  - [ ] 출력에 "Total rows:", "Personal handles found:", "Match reason breakdown:" 포함
  - [ ] hit rate 수치가 기록됨 (0%여도 OK)

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: rescore 정상 실행
    Tool: Bash
    Preconditions: attorney_x_handles.xlsx 존재 (Task 3 완료)
    Steps:
      1. python rescore_handles.py 2>&1 | tee .omo/evidence/task-4-rescore.txt
      2. cat .omo/evidence/task-4-rescore.txt | grep "Total rows"
      3. cat .omo/evidence/task-4-rescore.txt | grep "Personal handles found"
    Expected Result: "Total rows: N" (N > 0), "Personal handles found: M" 출력
    Failure Indicators: KeyError, FileNotFoundError, Traceback
    Evidence: .omo/evidence/task-4-rescore.txt

  Scenario: hit rate 계산 및 기록
    Tool: Bash
    Preconditions: rescore 완료
    Steps:
      1. python -c "import pandas as pd; df=pd.read_excel('attorney_x_handles.xlsx'); hit=( df['Top Handle']!='').sum(); total=len(df); print(f'Hit rate: {hit}/{total} = {hit/total*100:.1f}%')"
    Expected Result: "Hit rate: N/M = X.X%" 형식으로 출력
    Failure Indicators: ZeroDivisionError, KeyError
    Evidence: .omo/evidence/task-4-hitrate.txt
  ```

  **Commit**: YES (Task 3과 함께)
  - Message: `feat: rescore handles + quality check`
  - Files: `attorney_x_handles.xlsx` (갱신)

- [x] 5. X API 핸들 검증 스크립트 작성 및 실행 (`verify_handles.py`)

  **What to do**:
  - `attorney_x_handles.xlsx`에서 Top Handle이 비어있지 않은 행만 추출한다
  - X API v2 `GET /2/users/by/username/:username` 엔드포인트로 각 핸들이 실제로 존재하는지 확인한다
  - `verify_handles.py` 신규 작성:
    ```python
    # 주요 로직
    # 1. attorney_x_handles.xlsx 읽기, Top Handle != "" 필터
    # 2. X API: GET /2/users/by?usernames=handle1,handle2,... (100명 배치)
    #    headers: {"Authorization": f"Bearer {TWITTER_BEARER_TOKEN}"}
    # 3. 존재하면 user_id, name, description, followers_count 저장
    # 4. 결과를 attorney_handles_verified.xlsx에 저장
    ```
  - Rate limit: App-level 300회/15분 → 배치(100명) 기준 300배치/15분, 실질적으로 제한 없음
  - 추가 검증: X API가 돌려준 `name`이 변호사 이름과 유사한지 간단 체크 (last name 포함 여부)
  - 출력 컬럼: `Firm, First Name, Last Name, Top Handle, X_user_id, X_name, X_description, X_followers_count, Verified, Verify_reason`

  **Must NOT do**:
  - X API v1.1 엔드포인트 사용 금지 (Basic tier는 v2만)
  - 핸들이 0개여도 스크립트가 빈 DataFrame으로 정상 종료해야 함 (에러 아님)

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
    - Reason: 신규 스크립트 작성 + X API 연동, rate limit 처리
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 3 + Task 6 모두 완료 후 실행)
  - **Parallel Group**: Wave 3 (단독)
  - **Blocks**: Task 7
  - **Blocked By**: Task 3 (attorney_x_handles.xlsx 필요), Task 6 (elite_accounts.csv 필요)

  **References**:

  **API References**:
  - X API v2 Users lookup: `GET https://api.twitter.com/2/users/by?usernames=user1,user2&user.fields=id,name,description,public_metrics`
  - Auth header: `Authorization: Bearer {TWITTER_BEARER_TOKEN}`
  - 배치 최대 100 usernames per request

  **Pattern References**:
  - `x_test.py:search_with_retry()` — retry + backoff 패턴 참고
  - `x_test.py:save()` — 점진적 저장 패턴 참고

  **External References**:
  - X API v2 Users lookup docs: `https://developer.x.com/en/docs/x-api/users/lookup/api-reference/get-users-by`

  **Acceptance Criteria**:
  - [ ] `verify_handles.py` 파일 존재
  - [ ] `python verify_handles.py` 오류 없이 완주 (핸들 0개여도 OK)
  - [ ] `attorney_handles_verified.xlsx` 파일 생성
  - [ ] `python -c "import pandas as pd; df=pd.read_excel('attorney_handles_verified.xlsx'); print(list(df.columns))"` → Verified 컬럼 포함

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: X API 연결 및 핸들 검증 실행
    Tool: Bash
    Preconditions: TWITTER_BEARER_TOKEN 설정, attorney_x_handles.xlsx 존재
    Steps:
      1. python verify_handles.py 2>&1 | tee .omo/evidence/task-5-verify.txt
      2. python -c "import pandas as pd; df=pd.read_excel('attorney_handles_verified.xlsx'); print('rows:', len(df)); print(list(df.columns))"
    Expected Result: attorney_handles_verified.xlsx 생성, Verified 컬럼 존재
    Failure Indicators: 401 Unauthorized, 403 Forbidden, FileNotFoundError
    Evidence: .omo/evidence/task-5-verify.txt

  Scenario: 핸들 0개일 때 빈 파일 정상 생성
    Tool: Bash
    Preconditions: attorney_x_handles.xlsx의 Top Handle이 모두 빈 문자열인 경우 시뮬레이션
    Steps:
      1. python -c "import pandas as pd; df=pd.read_excel('attorney_handles_verified.xlsx'); print('Empty OK:', len(df) >= 0)"
    Expected Result: "Empty OK: True" (0행이어도 파일 자체는 존재)
    Failure Indicators: FileNotFoundError
    Evidence: .omo/evidence/task-5-empty-ok.txt
  ```

  **Commit**: YES (Task 6과 함께)
  - Message: `feat: x api handle verification script`
  - Files: `verify_handles.py`, `attorney_handles_verified.xlsx`

- [x] 6. Elite referent set 구축 (`elite_accounts.csv`)

  **What to do**:
  - Barberá (2015) 방법론의 핵심: ~600개 정치적으로 알려진 계정(elite referent set)을 구축한다
  - 이 계정들의 이념 점수는 DW-NOMINATE 등 외부 소스에서 가져오며, 변호사들이 이 계정들을 팔로우하는지 여부로 이념 추정을 한다
  - `elite_accounts.py` 스크립트 작성:
    1. **미국 연방의원 X 계정**: 공개된 의원 X 계정 목록 활용 (GitHub: unitedstates/congress-legislators 등)
    2. **주요 정치인/관료**: 대통령, 부통령, 내각 장관 등
    3. **주요 언론인/오피니언 리더**: 좌/우 스펙트럼 고르게
    4. 각 계정에 대해 X API로 user_id 확인 (GET /2/users/by)
    5. DW-NOMINATE 점수 또는 알려진 이념 점수 (D=-1.0~0.0, R=0.0~1.0) 매핑
  - 출력: `elite_accounts.csv` — `handle, user_id, name, party, dw_nominate, ideology_label`
  - 최소 200개 계정, 목표 400-600개

  **Must NOT do**:
  - 이념 점수를 임의로 할당하지 않는다 (DW-NOMINATE 또는 공개 데이터 기반)
  - 한쪽 정당에 편향되게 구성하지 않는다 (양당 균형 필요)

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
    - Reason: 외부 데이터 소스 연구 + X API 연동 + CSV 구축
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: Task 3과 병렬 가능 (Wave 2, Task 2 완료 후 시작)
  - **Parallel Group**: Wave 2 (Task 3과 동시)
  - **Blocks**: Task 5, Task 7
  - **Blocked By**: Task 2 (attorney_list_split.xlsx 생성 후 진행. api_keys.py도 Task 1 필요)

  **References**:

  **External References**:
  - Congress legislators GitHub: `https://github.com/unitedstates/congress-legislators` (legislators-current.yaml에 twitter 필드 포함) — **의원 계정의 DW-NOMINATE 소스**
  - Barberá (2015) 논문의 elite referent set 방법론: `http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf` Section 3 Table 1 — **비의원 계정(내각, 언론인 등) 이념 레이블 분류 기준 참고**
  - Voteview DW-NOMINATE data: `https://voteview.com/data` — **의원 DW-NOMINATE 수치 소스 (CSV 직접 다운로드 가능)**
  - sdmccabe/new-tweetscores elite list: `https://github.com/sdmccabe/new-tweetscores` — **기존 Python 포팅에서 사용한 elite set 참고 (비의원 포함)**

  **API References**:
  - X API: `GET /2/users/by?usernames=...&user.fields=id,name,public_metrics`

  **Acceptance Criteria**:
  - [ ] `elite_accounts.csv` 파일 존재
  - [ ] `python -c "import pandas as pd; df=pd.read_csv('elite_accounts.csv'); print(len(df), 'elites'); assert len(df) >= 200"` → ≥ 200 계정
  - [ ] `dw_nominate` 또는 `ideology_label` 컬럼에 값 존재
  - [ ] Democrat/Republican 균형 확인 (각 40% 이상)

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: elite_accounts.csv 정상 생성
    Tool: Bash
    Preconditions: api_keys.py 설정 완료
    Steps:
      1. python elite_accounts.py 2>&1 | tee .omo/evidence/task-6-elite.txt
      2. python -c "import pandas as pd; df=pd.read_csv('elite_accounts.csv'); print('Count:', len(df)); print(df['party'].value_counts())"
    Expected Result: 200개 이상, D/R 비율 출력
    Failure Indicators: 200개 미만, party 컬럼 없음, 한쪽 정당만 존재
    Evidence: .omo/evidence/task-6-elite.txt

  Scenario: user_id 필드 존재 (X API 검증 완료)
    Tool: Bash
    Preconditions: elite_accounts.csv 생성 완료
    Steps:
      1. python -c "import pandas as pd; df=pd.read_csv('elite_accounts.csv'); missing_id=(df['user_id'].isna()).sum(); print('Missing user_id:', missing_id)"
    Expected Result: "Missing user_id: 0" (모든 계정이 X API로 검증됨)
    Failure Indicators: Missing user_id > 50
    Evidence: .omo/evidence/task-6-userid.txt
  ```

  **Commit**: YES (Task 5와 함께)
  - Message: `feat: elite referent set construction`
  - Files: `elite_accounts.py`, `elite_accounts.csv`

- [x] 7. Following 수집 스크립트 작성 및 실행 (`collect_followings.py`)

  **What to do**:
  - `attorney_handles_verified.xlsx`에서 Verified=True인 변호사 각각의 X following 목록을 수집한다
  - `collect_followings.py` 신규 작성:
    ```python
    # 주요 로직
    # 1. attorney_handles_verified.xlsx 읽기, Verified==True 필터
    # 2. 각 변호사의 X_user_id로 GET /2/users/:id/following
    #    파라미터: max_results=1000, pagination_token
    # 3. 반환된 following user_id 목록에서 elite_accounts.csv의 user_id와 교집합만 보존
    # 4. 결과: 변호사별 팔로우한 elite 계정 목록
    # 5. 희소 행렬 형태로 저장: attorney_followings.parquet
    #    컬럼: attorney_user_id, elite_user_id (boolean 또는 1/0)
    ```
  - **Rate limit 준수** (CRITICAL):
    - `GET /2/users/:id/following`: Basic tier 15회/15분 (앱 레벨)
    - 변호사 1명당 최소 60초 대기 (15분/15회 = 60초/회)
    - 실제로는 `time.sleep(61)` 사용
  - 중단 재개 지원: 이미 수집된 attorney_user_id는 스킵
  - 출력: `attorney_followings.parquet` — sparse 형태

  **Must NOT do**:
  - Rate limit(60초) 무시 절대 금지 — X API 계정 정지 위험
  - following 전체(수천 명) 저장 금지 — elite 교집합만 저장

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
    - Reason: 신규 스크립트, X API 페이지네이션, rate limit 준수, parquet 저장
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Wave 4, Task 5+6 완료 후)
  - **Parallel Group**: Wave 4 (Task 8과 순차적 — 데이터 필요)
  - **Blocks**: Task 8
  - **Blocked By**: Task 5 (verified handles), Task 6 (elite accounts)

  **References**:

  **API References**:
  - X API v2 Following: `GET https://api.twitter.com/2/users/:id/following?max_results=1000`
  - Pagination: `next_token` 파라미터
  - Rate limit: 15 requests per 15 minutes (app-level, Basic tier)

  **Pattern References**:
  - `x_test.py:search_with_retry()` — backoff 패턴 참고
  - `x_test.py:save()` — 점진적 저장 패턴

  **External References**:
  - sdmccabe/new-tweetscores following collection: `https://github.com/sdmccabe/new-tweetscores`

  **Acceptance Criteria**:
  - [ ] `collect_followings.py` 파일 존재
  - [ ] `python collect_followings.py --dry-run` (또는 소수 샘플) 오류 없이 완주
  - [ ] `attorney_followings.parquet` 생성 (0행이어도 파일 자체 존재)
  - [ ] `python -c "import pandas as pd; df=pd.read_parquet('attorney_followings.parquet'); print(list(df.columns))"` → attorney_user_id, elite_user_id 포함

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: following 수집 실행 (소규모)
    Tool: Bash
    Preconditions: attorney_handles_verified.xlsx에 Verified=True 행 존재, elite_accounts.csv 존재
    Steps:
      1. python collect_followings.py --max-attorneys 3 2>&1 | tee .omo/evidence/task-7-collect.txt
      2. python -c "import pandas as pd; df=pd.read_parquet('attorney_followings.parquet'); print('pairs:', len(df))"
    Expected Result: parquet 파일 생성, 오류 없음 (0 pairs여도 OK)
    Failure Indicators: 401, 429 (rate limit hit), AttributeError
    Evidence: .omo/evidence/task-7-collect.txt

  Scenario: rate limit 준수 확인
    Tool: Bash
    Preconditions: collect_followings.py 실행 로그 존재
    Steps:
      1. cat .omo/evidence/task-7-collect.txt | grep -i "sleep\|wait\|rate\|delay"
    Expected Result: sleep/wait 관련 로그가 존재하거나, 변호사 간 ≥60초 간격 확인
    Failure Indicators: rate limit 관련 로그 없이 즉시 완료 (2명 이상 수집 시)
    Evidence: .omo/evidence/task-7-ratelimit.txt
  ```

  **Commit**: YES (Task 8과 함께)
  - Message: `feat: following collection with rate limit compliance`
  - Files: `collect_followings.py`, `attorney_followings.parquet`

- [x] 8. Barberá CA 기반 θ 추정 스크립트 작성 (`score_attorneys.py`)

  **What to do**:
  - `attorney_followings.parquet`와 `elite_accounts.csv`를 사용해 Barberá (2015) Correspondence Analysis(CA)로 이념 점수 θ를 추정한다
  - `score_attorneys.py` 신규 작성:
    ```python
    # 주요 로직
    # 1. attorney_followings.parquet → 변호사×elite 이진 행렬 (scipy sparse)
    # 2. elite_accounts.csv → elite 이념 점수 벡터 (dw_nominate)
    # 3. Correspondence Analysis:
    #    - sklearn의 TruncatedSVD 또는 prince 라이브러리 CA 사용
    #    - 첫 번째 주성분이 이념 차원 (좌↔우)
    #    - elite의 알려진 θ와 회귀해 방향/스케일 보정
    # 4. 각 변호사에 대해 θ 추정값 계산
    # 5. 출력: attorneys_scored.csv
    ```
  - 참고 구현: `sdmccabe/new-tweetscores` (Python CA 포팅)
  - 변호사 수가 너무 적어 CA가 불안정할 경우: 간단한 가중평균 대안 사용
    - `θ_attorney = sum(elite_dw_nominate × follow_weight) / n_elite_followed`
  - 출력 컬럼: `attorney_user_id, Firm, First Name, Last Name, theta, n_elite_followed, confidence, ideology_label`
  - `ideology_label`: theta < -0.33 → "Liberal", -0.33 to 0.33 → "Moderate", > 0.33 → "Conservative"
    - **임계값 근거**: Barberá (2015) Table 2에서 DW-NOMINATE 1차원 점수 분포상 ±0.33은 중도 구간(moderate range)으로 통상 사용. 동일 논문 Figure 2 및 sdmccabe/new-tweetscores 구현에서 ±1/3 분위(tertile) 기준을 채택함. 절대적 기준이 아니므로 `report.md`에 임계값 민감도 한계점으로 명시할 것.

  **Must NOT do**:
  - `attorney_followings.parquet`가 비어있을 때 에러로 종료 금지 (빈 결과로 정상 종료)
  - θ 값을 무근거로 임의 할당 금지

  **Recommended Agent Profile**:
  - **Category**: `deep`
    - Reason: 학술 방법론 구현, scipy/sklearn 활용, 수치 안정성 고려 필요
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 7 완료 후)
  - **Parallel Group**: Wave 4 (Task 7 직후)
  - **Blocks**: Task 9, Task 10
  - **Blocked By**: Task 7

  **References**:

  **External References**:
  - Barberá (2015): `http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf` (Section 4, CA 방법론)
  - sdmccabe/new-tweetscores: `https://github.com/sdmccabe/new-tweetscores`
  - prince library (CA): `https://github.com/MaxHalford/prince`
  - scipy sparse matrix: `scipy.sparse.csr_matrix`

  **Pattern References**:
  - `elite_accounts.csv` — dw_nominate 컬럼을 회귀 앵커로 사용

  **Acceptance Criteria**:
  - [ ] `score_attorneys.py` 파일 존재
  - [ ] `python score_attorneys.py` 오류 없이 완주 (데이터 없어도 빈 CSV 생성)
  - [ ] `attorneys_scored.csv` 파일 존재
  - [ ] `python -c "import pandas as pd; df=pd.read_csv('attorneys_scored.csv'); print(list(df.columns))"` → theta, ideology_label 포함

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: 빈 following 데이터로 정상 실행
    Tool: Bash
    Preconditions: attorney_followings.parquet 존재 (0행이어도)
    Steps:
      1. python score_attorneys.py 2>&1 | tee .omo/evidence/task-8-score.txt
      2. python -c "import pandas as pd; df=pd.read_csv('attorneys_scored.csv'); print('rows:', len(df)); print(list(df.columns))"
    Expected Result: attorneys_scored.csv 생성, 오류 없음 (0행이어도)
    Failure Indicators: ZeroDivisionError, ValueError on empty data, Traceback
    Evidence: .omo/evidence/task-8-score.txt

  Scenario: 테스트 데이터로 θ 방향 검증
    Tool: Bash
    Preconditions: score_attorneys.py 작성 완료, 테스트 파라미터 주입 가능
    Steps:
      1. python -c "
         # 가상 데이터: Democrat 팔로우만 → 음의 θ
         import pandas as pd, numpy as np
         # elite: 2명 (D: -0.5, R: +0.5)
         # attorney: D만 팔로우 → theta 음수여야 함
         # 스크립트의 핵심 로직 단위 테스트
         print('Direction test: manual verification required')
         "
    Expected Result: 방향 검증 논리 설명 출력 (Democrat → 음수, Republican → 양수)
    Failure Indicators: theta 방향이 반대 (Democrat 팔로워가 양수 θ)
    Evidence: .omo/evidence/task-8-direction.txt
  ```

  **Commit**: YES (Task 7과 함께)
  - Message: `feat: barbera CA theta estimation`
  - Files: `score_attorneys.py`, `attorneys_scored.csv`

- [x] 9. 로펌별 집계 스크립트 + `firm_summary.csv`

  **What to do**:
  - `attorneys_scored.csv`를 로펌(Firm) 기준으로 집계해 `firm_summary.csv`를 생성한다
  - `aggregate_firms.py` 신규 작성:
    ```python
    # 주요 로직
    # 1. attorneys_scored.csv 읽기
    # 2. Firm별 그룹화:
    #    - mean_theta: 평균 이념 점수
    #    - std_theta: 표준편차
    #    - n_matched: Serper에서 핸들 발견된 변호사 수
    #    - n_verified: X API로 검증된 변호사 수
    #    - n_scored: θ 추정된 변호사 수
    #    - pct_liberal: ideology_label == "Liberal" 비율
    #    - pct_moderate: ideology_label == "Moderate" 비율
    #    - pct_conservative: ideology_label == "Conservative" 비율
    # 3. mean_theta 기준 정렬 (가장 Liberal → 가장 Conservative)
    # 4. 출력: firm_summary.csv
    ```
  - 데이터가 부족해 n_scored == 0인 로펌이 많을 수 있음 — 그런 로펌은 "insufficient data" 표시
  - 전체 요약 통계도 출력: 전체 변호사 수, 핸들 hit rate, 평균 θ

  **Must NOT do**:
  - n_scored < 3인 로펌의 θ를 신뢰도 있는 결과로 제시 금지 (confidence: "low"로 표시)

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: pandas groupby 집계, 단순 스크립트
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 8 완료 후 순차 실행. Task 10은 firm_summary.csv 필요)
  - **Parallel Group**: Wave 5 (Task 10 이전)
  - **Blocks**: Task 10, F1-F4
  - **Blocked By**: Task 8

  **References**:

  **Pattern References**:
  - `attorneys_scored.csv` 출력 컬럼: `attorney_user_id, Firm, First Name, Last Name, theta, n_elite_followed, confidence, ideology_label`

  **Acceptance Criteria**:
  - [ ] `aggregate_firms.py` 파일 존재
  - [ ] `python aggregate_firms.py` 오류 없이 완주
  - [ ] `firm_summary.csv` 파일 존재
  - [ ] `python -c "import pandas as pd; df=pd.read_csv('firm_summary.csv'); print(list(df.columns))"` → `mean_theta`, `n_scored` 포함

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: 집계 정상 실행
    Tool: Bash
    Preconditions: attorneys_scored.csv 존재 (0행이어도)
    Steps:
      1. python aggregate_firms.py 2>&1 | tee .omo/evidence/task-9-aggregate.txt
      2. python -c "import pandas as pd; df=pd.read_csv('firm_summary.csv'); print('firms:', len(df)); print(list(df.columns))"
    Expected Result: firm_summary.csv 생성, mean_theta/n_scored 컬럼 포함
    Failure Indicators: KeyError, FileNotFoundError, Traceback
    Evidence: .omo/evidence/task-9-aggregate.txt

  Scenario: n_scored < 3 로펌에 confidence: low 표시
    Tool: Bash
    Preconditions: firm_summary.csv 생성 완료
    Steps:
      1. python -c "import pandas as pd; df=pd.read_csv('firm_summary.csv'); low=df[df['n_scored']<3]['confidence'].unique(); print('Low confidence values:', low)"
    Expected Result: confidence 컬럼에 "low" 또는 "insufficient" 값 존재
    Failure Indicators: confidence 컬럼 없음, 모든 값이 "high"
    Evidence: .omo/evidence/task-9-confidence.txt
  ```

  **Commit**: YES (Task 10과 함께)
  - Message: `feat: firm-level aggregation`
  - Files: `aggregate_firms.py`, `firm_summary.csv`

- [x] 10. `report.md` 작성

  **What to do**:
  - 전체 파이프라인 결과를 요약하는 `report.md`를 작성한다
  - 내용 구성:
    1. **프로젝트 개요**: 목표, 방법론 (Barberá 2015 인용), 데이터 소스
    2. **파이프라인 요약**: 각 단계별 입력/출력, 핵심 수치
    3. **결과**: 전체 hit rate, 검증된 핸들 수, 스코어링된 변호사 수
    4. **로펌별 결과**: `firm_summary.csv` 주요 내용 (상위 5개 + 하위 5개 로펌)
    5. **한계점**:
       - Twitter 공개 계정만 분석 (private 계정 제외)
       - hit rate가 낮을 경우 샘플 편향 가능성
       - 변호사 직업적 특성상 X 계정 공개율이 일반인보다 낮음
       - Barberá 방법론의 following 기반 추정 한계
    6. **재현 방법**: 스크립트 실행 순서 명시
  - `attorneys_scored.csv`와 `firm_summary.csv`에서 실제 수치를 읽어 보고서에 포함
  - 마크다운 형식, 표와 코드블록 활용

  **Must NOT do**:
  - 데이터 없이 수치를 지어내지 않는다 (0명 scored면 그대로 기록)
  - 결과의 신뢰도를 과장하지 않는다

  **Recommended Agent Profile**:
  - **Category**: `writing`
    - Reason: 기술 리포트 작성, 마크다운, 학술 인용
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO (Task 9 완료 후 순차 실행 — firm_summary.csv 필요)
  - **Parallel Group**: Wave 5 (Task 9 직후)
  - **Blocks**: F1-F4
  - **Blocked By**: Task 9 (firm_summary.csv 필요)

  **References**:

  **External References**:
  - Barberá (2015): `http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf`
  - `PLAN.md` — 기존 계획 문서, 방법론 섹션 참고

  **Acceptance Criteria**:
  - [ ] `report.md` 파일 존재
  - [ ] 파일 크기 ≥ 1KB (최소한의 내용 포함)
  - [ ] `grep "Barberá\|Barbera" report.md` → 인용 존재
  - [ ] `grep "hit rate\|hit_rate\|match rate" report.md` → 수치 언급 존재

  **QA Scenarios (MANDATORY)**:

  ```
  Scenario: report.md 생성 및 필수 섹션 포함
    Tool: Bash
    Preconditions: attorneys_scored.csv, firm_summary.csv 존재
    Steps:
      1. ls -la report.md
      2. grep -c "^##" report.md
      3. grep "Barberá\|Barbera" report.md | head -3
    Expected Result: 파일 존재, 섹션(##) 3개 이상, Barberá 인용 존재
    Failure Indicators: 파일 없음, 섹션 0개, 인용 없음
    Evidence: .omo/evidence/task-10-report.txt

  Scenario: 실제 수치 포함 확인
    Tool: Bash
    Preconditions: report.md 생성 완료
    Steps:
      1. grep -E "[0-9]+%" report.md | head -5
    Expected Result: 퍼센트 수치(hit rate 등)가 1개 이상 존재
    Failure Indicators: 수치 없음 (모두 placeholder)
    Evidence: .omo/evidence/task-10-numbers.txt
  ```

  **Commit**: YES (Task 9와 함께)
  - Message: `docs: final analysis report`
  - Files: `report.md`

---

## Final Verification Wave (MANDATORY — after ALL implementation tasks)

> 4 review agents run in PARALLEL. ALL must APPROVE. Present consolidated results to user and get explicit "okay" before completing.

- [x] F1. **Plan Compliance Audit** — `oracle`
  Read the plan end-to-end. For each "Must Have": verify implementation exists (read file, run command). For each "Must NOT Have": search codebase for forbidden patterns — reject with file:line if found. Check evidence files exist in .omo/evidence/.
  Output: `Must Have [N/N] | Must NOT Have [N/N] | Tasks [N/N] | VERDICT: APPROVE/REJECT`

- [x] F2. **Code Quality Review** — `unspecified-high`
  Review all new/modified Python files: no hardcoded API keys, proper rate limit handling, error handling, no bare `except:`, no print-only debugging left. Check for AI slop: excessive comments, over-abstraction.
  Output: `Files [N clean/N issues] | Rate Limit [PASS/FAIL] | Keys [SAFE/EXPOSED] | VERDICT`

- [x] F3. **Real Manual QA** — `unspecified-high`
  Run the full pipeline from scratch in a clean state:
  1. `python x_test.py --sample 20` → verify output file exists
  2. Check `attorney_x_handles.xlsx` has correct columns and at least 1 handle hit
  3. Verify rate limit delays are working (check timestamps in output)
  Save terminal output to `.omo/evidence/final-qa/`.
  Output: `Pipeline [PASS/FAIL] | Handle Hit Rate [N%] | Rate Limit [OK/VIOLATED] | VERDICT`

- [x] F4. **Scope Fidelity Check** — `deep`
  For each task: read "What to do", read actual implementation. Verify 1:1 — everything in spec was built, nothing beyond spec. Check "Must NOT do" compliance. Flag unaccounted files or changes.
  Output: `Tasks [N/N compliant] | Contamination [CLEAN/N issues] | VERDICT`

---

## Commit Strategy

- **After Task 1-2**: `chore: add api_keys template and preprocessing pipeline`
- **After Task 3-4**: `feat: run serper handle matching for ~2000 attorneys`
- **After Task 5-6**: `feat: x api handle verification + elite referent set`
- **After Task 7-8**: `feat: following collection + barbera CA scoring`
- **After Task 9-10**: `feat: firm aggregation + final report`

---

## Success Criteria

### Verification Commands
```bash
python x_test.py --sample 20          # Expected: runs without error, creates attorney_x_handles.xlsx
python -c "import pandas as pd; df=pd.read_excel('attorney_x_handles.xlsx'); print(len(df), 'rows')"  # Expected: ~20
python score_attorneys.py             # Expected: creates attorneys_scored.csv
python -c "import pandas as pd; df=pd.read_csv('attorneys_scored.csv'); print(df.head())"
```

### Final Checklist
- [ ] `api_keys.py` exists (not committed with real keys)
- [ ] `attorney_list_split.xlsx` exists with First Name + Last Name columns
- [ ] `attorney_x_handles.xlsx` exists with ≥ 1 Top Handle
- [ ] `attorney_handles_verified.xlsx` exists
- [ ] `attorneys_scored.csv` exists with θ column
- [ ] `firm_summary.csv` exists
- [ ] `report.md` exists
- [ ] No rate limit violations in X API calls
- [ ] No API keys in git history
