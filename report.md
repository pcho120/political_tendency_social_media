# Attorney Political Ideology Estimation via Twitter/X Follower Analysis

## 1. Project Overview

This project implements a pipeline to estimate the political ideology of attorneys at major law firms. It uses public social media following patterns to place individuals on a latent ideological scale. The methodology relies on the work of Barberá (2015), which demonstrates that social networks on platforms like Twitter/X reflect political preferences. We use a set of elite political accounts with known positions to anchor the scores for the broader population of legal professionals.

## 2. Methodology

### 2.1 Barberá (2015) Follower-Based Ideal Point Estimation

The core estimation technique uses a Bayesian spatial model. It assumes that users follow political elites who share their ideological leanings. By analyzing which accounts an attorney follows, we can estimate their position relative to those elites. This approach uses Correspondence Analysis (CA) to reduce the dimensionality of the follower matrix. It produces "ideal points" that correlate strongly with traditional measures like DW-NOMINATE scores for politicians.

### 2.2 Pipeline Stages

The pipeline consists of several distinct phases. First, we preprocess the attorney list by splitting names and identifying law firms. Second, we search for X handles using external search APIs. Third, we verify these handles via the official X API. Fourth, we define a set of elite accounts with known ideology. Fifth, we collect following lists for the matched attorneys. Finally, we calculate ideology scores and aggregate them at the law firm level.

## 3. Data

### 3.1 Attorney Dataset
- Source: AmLaw 200 law firm websites
- Total attorneys loaded: 53467 (after name splitting and deduplication)
- Law firms represented: 86

### 3.2 Elite Referent Set
- Total elite accounts: 614
- Democrats: 302 (49.2%)
- Republicans: 309 (50.3%)
- DW-NOMINATE range: -0.81 to 0.97
- Sources: congress-legislators (GitHub/unitedstates), Voteview DW-NOMINATE, hardcoded supplement

### 3.3 Handle Matching (Pending API Keys)
- Serper Google Search API: `"First Last" "Firm" (site:x.com OR site:twitter.com)`
- Attorneys searched: N/A (awaiting SERPER_API_KEY configuration)
- Handle hit rate: N/A (pending)
- Status: Pipeline scripts ready; execution blocked pending API key setup

## 4. Results

### 4.1 Handle Matching
(Populate after running: `python3 x_test.py --sample 2000 --seed 42`)
The hit rate for handle matching will be calculated once the search API keys are configured and the matching script runs.

### 4.2 Ideology Scores
(Populate after running: `python3 score_attorneys.py`)
No ideology scores are currently available as the handle matching stage is pending.

### 4.3 Firm-Level Summary
(Populate after running: `python3 aggregate_firms.py`)
Firm-level statistics will be generated once individual attorney scores are computed.

## 5. Limitations

1. **Twitter account coverage**: We only include attorneys with public X accounts. Legal professionals generally have a lower social media presence than the general public.
2. **Handle matching accuracy**: Google Search matching might return false positives for common names. It could also miss profiles that aren't indexed. We use confidence filtering to reduce these errors.
3. **Following-based ideology**: The Barberá method assumes that following an account implies an endorsement or shared view. Attorneys might follow certain accounts just to monitor them.
4. **Elite set composition**: DW-NOMINATE scores work well for legislators. Scores for media figures or executives in the elite set are just approximations.
5. **Ideology threshold sensitivity**: Cutoffs for categories like Liberal or Conservative are somewhat arbitrary. Results can shift if these thresholds change.
6. **Sample bias**: A 2,000-person sample might not fully represent the diversity across all 53,467 attorneys or all 86 firms.

## 6. Reproduction

### Prerequisites
```bash
# 1. Configure API keys
cp api_keys.py.example api_keys.py
# Edit api_keys.py with real SERPER_API_KEY, TWITTER_BEARER_TOKEN

# 2. Run environment check
python3 check_env.py
```

### Pipeline Execution Order
```bash
python3 split_names.py                          # Stage 1: preprocessing (already done)
python3 x_test.py --sample 2000 --seed 42      # Stage 2: handle matching (~17 min, ~$0 Serper)
python3 rescore_handles.py                      # Stage 2b: rescore
python3 verify_handles.py                       # Stage 3: X API verification
python3 elite_accounts.py                       # Stage 4: elite set (already done)
python3 collect_followings.py                   # Stage 5: following data (~60s/attorney)
python3 score_attorneys.py                      # Stage 6: ideology estimation
python3 aggregate_firms.py                      # Stage 7: firm aggregation
```

## 7. References

- Barberá, P. (2015). Birds of the Same Feather Tweet Together: Bayesian Ideal Point Estimation Using Twitter Data. *Political Analysis*, 23(1), 76–91. http://pablobarbera.com/static/barbera_twitter_ideal_points.pdf
- Lewis, J. B., Keith Poole, Howard Rosenthal, Adam Boche, Aaron Rudkin, and Luke Sonnet (2024). Voteview: Congressional Roll-Call Votes Database. https://voteview.com/
- unitedstates/congress-legislators. GitHub. https://github.com/unitedstates/congress-legislators
- sdmccabe/new-tweetscores. GitHub. https://github.com/sdmccabe/new-tweetscores
