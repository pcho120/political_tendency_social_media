"""Run a 1,000-row evaluation and produce detailed diagnostics.

Produces diagnostics_1000.json and prints a summary to stdout.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import List

from match_profiles import (
    load_input, run_stage1, batch_x_lookup, apply_stage2, name_match,
    SerperQuotaError, SerperRateLimitError,
)
import argparse
import random
import requests
import time


OUT = Path("diagnostics_1000.json")

EVAL_LABELS = Path("eval_labels.csv")
REPLAY_MODE = False


def run_evaluation(n: int = 1000):
    df = load_input(n)
    intermediates = []
    credits = [0]

    # Stage 1 (Serper)
    MAX_ATTEMPTS = 3
    for idx, row in enumerate(df.iterrows()):
        # row is (index, Series)
        row_series = row[1]
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            try:
                res = run_stage1(row_series, credits)
                # annotate attempts for later analysis
                if isinstance(res, dict):
                    res["serper_attempts"] = attempts + 1
                intermediates.append((row_series, res))
                break
            except SerperQuotaError as e:
                # mark this and remaining rows as quota exhausted and stop
                print("Serper quota exhausted during evaluation; marking remaining rows and stopping early", flush=True)
                # current row marked
                intermediates.append((row_series, {"match_status": "no_match", "match_reason": "serper_quota_exhausted", "serper_attempts": attempts + 1, "candidate_handles": "", "to_validate": []}))
                # mark remaining rows
                remaining = df.iloc[idx + 1:]
                for _, rem in remaining.iterrows():
                    intermediates.append((rem, {"match_status": "no_match", "match_reason": "serper_quota_exhausted", "serper_attempts": 0, "candidate_handles": "", "to_validate": []}))
                idx = len(df)  # force exit
                break
            except SerperRateLimitError:
                attempts += 1
                if attempts < MAX_ATTEMPTS:
                    backoff = 5 * (2 ** (attempts - 1))
                    print(f"Serper rate-limited on row {idx}; sleeping {backoff}s and retrying (attempt {attempts}/{MAX_ATTEMPTS})", flush=True)
                    time.sleep(backoff)
                    continue
                else:
                    intermediates.append((row_series, {"match_status": "no_match", "match_reason": "serper_rate_limited", "serper_attempts": attempts, "candidate_handles": "", "to_validate": []}))
                    break
            except requests.HTTPError as e:
                code = None
                try:
                    code = e.response.status_code
                except Exception:
                    code = "unknown"
                intermediates.append((row_series, {"match_status": "no_match", "match_reason": f"serper_http_error:{code}", "serper_attempts": attempts + 1, "candidate_handles": "", "to_validate": []}))
                break
            except Exception as e:
                intermediates.append((row_series, {"match_status": "no_match", "match_reason": f"other_error:{type(e).__name__}", "serper_attempts": attempts + 1, "candidate_handles": "", "to_validate": []}))
                break

    # Collect handles to validate
    all_to_validate = []
    seen = set()
    for _, res in intermediates:
        for h in res.get("to_validate", []):
            if h.lower() not in seen:
                seen.add(h.lower())
                all_to_validate.append(h)

    profile_map = {}
    if all_to_validate:
        profile_map = batch_x_lookup(all_to_validate)

    results = []
    for row_series, res in intermediates:
        final = apply_stage2(res, profile_map)
        # use original input row values for name/firm (res may contain placeholder error dicts)
        results.append({
            "input": {
                "firm": (row_series.get("firm") if hasattr(row_series, 'get') else None),
                "first": (row_series.get("first") if hasattr(row_series, 'get') else None),
                "last": (row_series.get("last") if hasattr(row_series, 'get') else None),
            },
            "intermediate": res,
            "final": final,
        })

    diagnostics = {
        "meta": {"rows": len(results), "serper_calls": credits[0]},
        "results": results,
        "profiles": {k: v for k, v in profile_map.items()},
    }

    OUT.write_text(json.dumps(diagnostics, default=str))
    print(f"Wrote diagnostics to {OUT} (rows={len(results)})")


def analyze():
    data = json.loads(OUT.read_text())
    results = data["results"]

    # Name match breakdown (based on top1 display_name)
    name_cat = Counter()
    fail_reasons = Counter()
    rejected_details = []
    serper_errors = Counter()
    serper_attempts = []

    for r in results:
        first = r["input"].get("first") or ""
        last = r["input"].get("last") or ""
        inter = r["intermediate"]
        final = r["final"]
        scored = inter.get("_scored", [])
        top = inter.get("_top1") or (scored[0] if scored else None)

        # determine display name used for name_match check
        disp = ""
        if isinstance(top, dict):
            disp = top.get("display_name") or top.get("title") or ""
        elif scored:
            disp = scored[0].get("display_name") or ""
        if disp is None:
            disp = ""

        nm = name_match(first, last, disp)
        if nm == 100:
            name_cat["Exact"] += 1
        elif nm == 90:
            name_cat["First+Last"] += 1
        elif nm == 75:
            name_cat["Initial+Last"] += 1
        elif nm == 40:
            name_cat["LastOnly"] += 1
        else:
            name_cat["Rejected"] += 1

        if final.get("match_status") == "no_match":
            # determine primary rejection reason
            reason = "unknown"
            mr = (inter.get("match_reason") or "").lower()
            # If Serper produced an explicit error for this row, prefer that reason
            if mr.startswith("serper_"):
                reason = mr
                serper_errors[mr] += 1
                serper_attempts.append(inter.get("serper_attempts") or 0)
            else:
                # name gate
                if inter.get("_top1") and inter["_top1"]["score"] == 0:
                    reason = "name_gate"
                else:
                    profile = final.get("profile")
                    if not profile and inter.get("to_validate"):
                        reason = "x_lookup_failure"
                    else:
                        # if profile present but firm not in bio
                        if profile:
                            bio = (profile.get("description") or "").lower()
                            firm_kw = inter.get("firm_keyword", "").lower()
                            if any(len(kw) > 3 and kw in bio for kw in firm_kw.split()):
                                reason = "low_score"
                            else:
                                reason = "firm_mismatch"
                        else:
                            reason = "low_score"

            fail_reasons[reason] += 1
            rejected_details.append({
                "name": f"{first} {last}",
                "candidates": inter.get("candidate_handles"),
                "top_score": inter.get("_top1", {}).get("score") if inter.get("_top1") else None,
                "final_score": final.get("confidence_score"),
                "reason": reason,
                "top_handle": final.get("top_handle"),
            })

    # Top 100 rejected
    top100 = sorted(rejected_details, key=lambda x: (x["final_score"] or -999))[:100]

    # Threshold sensitivity analysis: vary name gate thresholds on saved candidates
    thresholds = [60, 70, 80, 90]
    sensitivity = {}
    for T in thresholds:
        counts = Counter()
        for r in results:
            first = r["input"].get("first") or ""
            last = r["input"].get("last") or ""
            inter = r["intermediate"]
            scored = inter.get("_scored", [])
            # recompute top based on T
            new_scored = []
            for c in scored:
                nm = name_match(first, last, c.get("display_name") or "")
                if nm < T:
                    s = 0
                else:
                    # map to name points
                    name_points = {100:60, 90:50, 75:35}.get(nm, 0)
                    # approximate snippet-based additions using stage1_score logic
                    # reuse existing c["score"] if >0 to preserve other signals
                    s = max(c.get("score", 0), name_points)
                new_scored.append((c, s))

            if not new_scored:
                counts["no_candidates"] += 1
                continue
            new_scored.sort(key=lambda x: -x[1])
            top = new_scored[0]
            if top[1] == 0:
                counts["no_match"] += 1
            else:
                counts["candidate_pass"] += 1

        sensitivity[T] = dict(counts)

    # Nickname recovery analysis
    nick_map = {
        "robert": ["bob", "bobby"],
        "william": ["bill", "will"],
        "thomas": ["tom"],
        "michael": ["mike"],
        "richard": ["rick", "rich", "dick"],
        "james": ["jim", "jimmy"],
        "robert": ["bob"],
    }
    potential_recover = Counter()
    false_neg_examples = []
    for r in results:
        first = (r["input"].get("first") or "").lower()
        last = (r["input"].get("last") or "").lower()
        inter = r.get("intermediate") or {}
        final = r.get("final") or {}
        if final.get("match_status") != "no_match":
            continue
        # check display names of candidates for nickname matches
        for c in inter.get("_scored", []) or []:
            disp = (c.get("display_name") or "").lower()
            for formal, nicks in nick_map.items():
                if first == formal:
                    continue
                # split display into tokens to avoid substring overmatch
                disp_tokens = disp.replace('@', ' ').replace('.', ' ').split()
                if any(n in disp_tokens for n in nicks) and last in disp:
                    potential_recover[formal] += 1
                    false_neg_examples.append({"lawyer": f"{first} {last}", "display": disp})

    # Compose summary
    summary = {
        "name_category_breakdown": dict(name_cat),
        "failure_reasons": dict(fail_reasons),
        "serper_error_breakdown": dict(serper_errors),
        "serper_attempts_stats": {
            "count_sampled": len(serper_attempts),
            "min": min(serper_attempts) if serper_attempts else None,
            "max": max(serper_attempts) if serper_attempts else None,
            "avg": (sum(serper_attempts) / len(serper_attempts)) if serper_attempts else None,
        },
        "top_100_rejected": top100,
        "threshold_sensitivity": sensitivity,
        "nickname_recoverable_counts": potential_recover.most_common(20),
        "nickname_examples": false_neg_examples[:50],
    }

    # If labeled file provided, compute precision/recall
    try:
        labels_path = EVAL_LABELS
        if labels_path and labels_path.exists():
            import csv
            labels = {}
            with labels_path.open() as fh:
                reader = csv.DictReader(fh)
                for r in reader:
                    f = (r.get("first") or r.get("First") or "").strip().lower()
                    l = (r.get("last") or r.get("Last") or "").strip().lower()
                    key = f"{f}|{l}"
                    expected = (r.get("expected_handle") or r.get("Expected") or r.get("expected") or "").strip()
                    labels[key] = expected

            TP = FP = FN = 0
            for r in results:
                f = (r["input"].get("first") or "").strip().lower()
                l = (r["input"].get("last") or "").strip().lower()
                key = f"{f}|{l}"
                expected = labels.get(key)
                predicted = (r.get("final", {}).get("top_handle") or "").strip()
                if expected:
                    # expected a match
                    if predicted and predicted.lower() == expected.lower():
                        TP += 1
                    elif predicted:
                        FP += 1
                    else:
                        FN += 1
                else:
                    # expected no match
                    if predicted:
                        FP += 1

            precision = TP / (TP + FP) if (TP + FP) > 0 else None
            recall = TP / (TP + FN) if (TP + FN) > 0 else None
            summary["labeled_metrics"] = {"TP": TP, "FP": FP, "FN": FN, "precision": precision, "recall": recall}
    except Exception:
        pass

    Path("diagnostics_summary.json").write_text(json.dumps(summary, default=str, indent=2))
    print("Wrote diagnostics_summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Run a self-contained dry run using generated mock data (no external API calls)")
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--replay", action="store_true", help="Replay cached Serper responses and avoid live Serper calls if possible")
    parser.add_argument("--labels", type=str, default=None, help="CSV file with labeled expected handles for evaluation")
    args = parser.parse_args()

    if args.replay:
        # enable Serper replay mode
        import match_profiles
        match_profiles.SERPER_REPLAY = True
    if args.labels:
        EVAL_LABELS = Path(args.labels)

    if args.dry_run:
        mock_results = []
        first_names = ["Robert", "William", "Thomas", "Sarah", "Emily", "Michael", "James", "Linda"]
        last_names = ["Smith", "Johnson", "Brown", "Davis", "Miller", "Wilson", "Moore", "Taylor"]
        handles = ["@rob_smith", "@will_j", "@tomlaw", "@sarahd", "@emily_mills", "@mike_w", "@jim_leg", "@linda_t"]
        for i in range(min(args.rows, 100)):
            first = random.choice(first_names)
            last = random.choice(last_names)
            # create a few scored candidates
            scored = []
            for j in range(random.randint(0, 3)):
                disp = f"{random.choice([first, first[0]+'.', first.lower(), ''])} {last}"
                scored.append({"display_name": disp.strip(), "score": random.choice([0, 10, 30, 60])})
            top1 = scored[0] if scored else None
            inter = {"to_validate": [handles[i % len(handles)]], "_scored": scored, "_top1": top1, "candidate_handles": handles[i % len(handles)], "firm_keyword": "Law"}
            # final: randomly mark some as no_match
            final = {"match_status": random.choice(["matched", "no_match"]), "confidence_score": random.choice([None, 10, 30, 60]), "top_handle": handles[i % len(handles)], "profile": None}
            mock_results.append({"input": {"firm": "Acme LLP", "first": first, "last": last}, "intermediate": inter, "final": final})

        diagnostics = {"meta": {"rows": len(mock_results), "serper_calls": 0}, "results": mock_results, "profiles": {}}
        OUT.write_text(json.dumps(diagnostics, default=str))
        print(f"Wrote mock diagnostics to {OUT} (rows={len(mock_results)})")
        analyze()
    else:
        run_evaluation(args.rows)
        analyze()
