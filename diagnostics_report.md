Evaluation diagnostics report
===========================

What I ran
- Performed a live 1,000-row evaluation using evaluate_1000.py (python3 evaluate_1000.py --rows 1000). Diagnostics written to diagnostics_1000.json and diagnostics_summary.json in repository root.
- Also added a --dry-run mode (python3 evaluate_1000.py --dry-run --rows N) and a GitHub Actions workflow (.github/workflows/evaluate-dryrun.yml) that runs unit tests and the dry-run to avoid consuming live Serper/X quota in CI.

Key findings
- The live 1,000-row run completed and produced diagnostics files, but the Serper search step failed repeatedly: the majority of intermediate rows carry match_reason values like "serper_http_error:400" or were rate-limited. As a result almost all rows ended up as no_match / low_score in the summary.
- Because Serper produced no usable candidate lists for most rows, threshold-sensitivity analysis is not meaningful on this run (all thresholds show no_candidates or no_candidates-like behavior).

Actions taken to make evaluation robust
- evaluate_1000.py: made robust to missing keys, added per-row serper_attempts annotation, retry/backoff logic around Serper in the evaluator loop (MAX_ATTEMPTS=3) and aggregated serper error breakdown in diagnostics_summary.json.
- match_profiles.py: made Serper error paths explicit (returning an _empty_result with match_reason like serper_rate_limited or serper_http_error:XXX), so failures are captured in diagnostics rather than throwing.
- match_profiles.py: added a small, curated NICKNAMES mapping and a nickname-handling branch inside name_match so common nicknames (Bob/Bill/Tom/Mike/...) map to First+Last matches. Unit tests added/updated at tests/test_name_match.py to cover nicknames.
- CI: added .github/workflows/evaluate-dryrun.yml to run unit tests and evaluate_1000.py --dry-run and upload diagnostics as artifacts.

Recommendations (next steps)
1. Fix Serper access before trusting threshold calculations: verify SERPER_API_KEY, check account/quota, or run behind a mocked Serper in CI/local to get reproducible candidate data. Diagnostics currently show Serper failures so we cannot compute precision/recall.
2. Keep the conservative name gate (nm >= 75) for now — that's already implemented and covered by unit tests. Once Serper returns real candidates, re-run evaluate_1000.py and compute precision/recall at thresholds [60,70,75,80,90] and pick the threshold that meets your desired precision target.
3. Expand nickname mapping to a curated external table (CSV) and include unit tests driven from that table; we already added a small mapping inline to start recovering common cases.
4. Merge the CI dry-run workflow; then add a separate CI job that runs evaluate_1000.py in a mocked Serper/X mode that returns canned Serper responses to exercise sensitivity analysis without consuming live quota.

Files produced/changed
- diagnostics_1000.json — full per-row diagnostics (repo root)
- diagnostics_summary.json — aggregated summary (repo root)
- evaluate_1000.py — robustness improvements, --dry-run, analyze enhancements
- match_profiles.py — Serper error handling and nickname support
- tests/test_name_match.py — added nickname test cases
- .github/workflows/evaluate-dryrun.yml — CI dry-run workflow

Bottom line
- The evaluation pipeline is working end-to-end, but external Serper failures mean the current 1,000-row diagnostics are dominated by API errors. Resolve Serper/X access (or use mocked responses) and re-run the evaluation; I’ll then produce the precise threshold tradeoff table and a recommended gate number with expected precision/recall.
