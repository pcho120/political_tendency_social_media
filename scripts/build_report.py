from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent.parent
PARTNERS = ROOT / "data" / "top50_partners.csv"
MATCHES = ROOT / "output" / "matches.csv"
OUT_CSV = ROOT / "output" / "attorneys_scored.csv"
OUT_JSON = ROOT / "output" / "report.json"
OUT_MD = ROOT / "output" / "report.md"

LEAN_LEFT = -0.3
LEAN_RIGHT = 0.3


def lean(score: float) -> str:
    if score <= LEAN_LEFT:
        return "left"
    if score >= LEAN_RIGHT:
        return "right"
    return "center"


def bucket(confidence: str, n_contribs: int) -> str:
    if confidence == "high" and n_contribs >= 3:
        return "high"
    if confidence == "high":
        return "medium"
    if confidence == "medium" and n_contribs >= 3:
        return "medium"
    return "low"


def load_partners() -> list[dict]:
    with PARTNERS.open() as f:
        return list(csv.DictReader(f))


def load_matches() -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    with MATCHES.open() as f:
        for row in csv.DictReader(f):
            key = (row["attorney"].strip().lower(), row["firm"].strip().lower())
            out[key] = row
    return out


def summarize(scores: list[float]) -> dict:
    if not scores:
        return {"n": 0}
    leans = [lean(s) for s in scores]
    return {
        "n": len(scores),
        "mean_cfscore": round(mean(scores), 3),
        "median_cfscore": round(median(scores), 3),
        "min_cfscore": round(min(scores), 3),
        "max_cfscore": round(max(scores), 3),
        "pct_left": round(100 * leans.count("left") / len(scores), 1),
        "pct_center": round(100 * leans.count("center") / len(scores), 1),
        "pct_right": round(100 * leans.count("right") / len(scores), 1),
    }


def main() -> None:
    partners = load_partners()
    matches = load_matches()

    rows_out: list[dict] = []
    by_bucket: dict[str, list[float]] = defaultdict(list)
    by_firm: dict[str, list[float]] = defaultdict(list)
    by_firm_bucket: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    firm_totals: dict[str, int] = defaultdict(int)

    for p in partners:
        name = p.get("attorney_name") or p.get("attorney") or ""
        firm = p.get("firm") or ""
        firm_totals[firm] += 1
        key = (name.strip().lower(), firm.strip().lower())
        m = matches.get(key)
        if m:
            score = float(m["cfscore"])
            n_contribs = int(float(m["num_distinct_contributions"]))
            b = bucket(m["confidence"], n_contribs)
            row = {
                "attorney": name,
                "firm": firm,
                "title": p.get("title") or "",
                "state": p.get("state") or "",
                "bucket": b,
                "cfscore": score,
                "lean": lean(score),
                "num_contributions": n_contribs,
                "total_amount": m.get("total_amount", ""),
                "first_cycle": m.get("first_cycle", ""),
                "last_cycle": m.get("last_cycle", ""),
                "match_method": m.get("match_method", ""),
                "dime_employer": m.get("dime_employer", ""),
            }
            by_bucket[b].append(score)
            by_firm[firm].append(score)
            by_firm_bucket[firm][b] += 1
        else:
            row = {
                "attorney": name,
                "firm": firm,
                "title": p.get("title") or "",
                "state": p.get("state") or "",
                "bucket": "unmatched",
                "cfscore": "",
                "lean": "",
                "num_contributions": "",
                "total_amount": "",
                "first_cycle": "",
                "last_cycle": "",
                "match_method": "",
                "dime_employer": "",
            }
            by_firm_bucket[firm]["unmatched"] += 1
        rows_out.append(row)

    with OUT_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    n_total = len(rows_out)
    n_matched = sum(len(v) for v in by_bucket.values())
    overall_scores = [s for v in by_bucket.values() for s in v]

    report = {
        "input_partners": n_total,
        "matched": n_matched,
        "unmatched": n_total - n_matched,
        "match_rate_pct": round(100 * n_matched / n_total, 1),
        "by_bucket": {
            b: {**summarize(scores), "share_of_input_pct": round(100 * len(scores) / n_total, 1)}
            for b, scores in by_bucket.items()
        },
        "overall_matched": summarize(overall_scores),
        "by_firm": {
            firm: {
                "input_count": firm_totals[firm],
                "matched": len(scores),
                "match_rate_pct": round(100 * len(scores) / firm_totals[firm], 1)
                if firm_totals[firm]
                else 0,
                "buckets": dict(by_firm_bucket[firm]),
                **summarize(scores),
            }
            for firm, scores in sorted(by_firm.items())
        },
    }

    with OUT_JSON.open("w") as f:
        json.dump(report, f, indent=2)

    lines: list[str] = []
    lines.append("# Political Tendency Report - AmLaw Top 50 Partners")
    lines.append("")
    lines.append(f"- Input partners: **{n_total:,}**")
    lines.append(f"- Matched in DIME: **{n_matched:,}** ({report['match_rate_pct']}%)")
    lines.append(f"- Unmatched: **{n_total - n_matched:,}**")
    lines.append("")
    lines.append("## CFscore interpretation")
    lines.append(f"- left:   cfscore <= {LEAN_LEFT}")
    lines.append(f"- center: {LEAN_LEFT} < cfscore < {LEAN_RIGHT}")
    lines.append(f"- right:  cfscore >= {LEAN_RIGHT}")
    lines.append("")
    lines.append("## By confidence bucket")
    lines.append("")
    lines.append("| Bucket | N | % of input | Mean | Median | %Left | %Center | %Right |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for b in ("high", "medium", "low"):
        s = report["by_bucket"].get(b)
        if not s or s["n"] == 0:
            lines.append(f"| {b} | 0 | 0 | - | - | - | - | - |")
            continue
        lines.append(
            f"| {b} | {s['n']} | {s['share_of_input_pct']}% | "
            f"{s['mean_cfscore']} | {s['median_cfscore']} | "
            f"{s['pct_left']}% | {s['pct_center']}% | {s['pct_right']}% |"
        )
    o = report["overall_matched"]
    lines.append(
        f"| **all matched** | {o['n']} | {round(100*o['n']/n_total,1)}% | "
        f"{o['mean_cfscore']} | {o['median_cfscore']} | "
        f"{o['pct_left']}% | {o['pct_center']}% | {o['pct_right']}% |"
    )
    lines.append("")
    lines.append("## By firm (matched only)")
    lines.append("")
    lines.append("| Firm | Input | Matched | Match% | Mean CFscore | %Left | %Right |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for firm, fr in sorted(
        report["by_firm"].items(), key=lambda kv: kv[1].get("mean_cfscore") or 0
    ):
        if fr["matched"] == 0:
            continue
        lines.append(
            f"| {firm} | {fr['input_count']} | {fr['matched']} | {fr['match_rate_pct']}% | "
            f"{fr.get('mean_cfscore','-')} | {fr.get('pct_left','-')}% | {fr.get('pct_right','-')}% |"
        )
    lines.append("")
    lines.append("## Notes")
    lines.append("- Source: Stanford DIME v4.0 contributor CFscores (1979-2024).")
    lines.append("- 'high' = name+firm+state strict match, >=3 distinct contributions.")
    lines.append("- 'medium' = strict match w/ <3 contribs, OR loose name+firm match w/ >=3 contribs.")
    lines.append("- 'low' = loose name+firm match with <3 contribs (higher false-positive risk).")
    lines.append("- Unmatched partners have no donation footprint in DIME (no political signal).")
    lines.append("- CFscore is donor-derived ideology; interpret as 'donation-revealed lean', not stated belief.")

    OUT_MD.write_text("\n".join(lines))
    print(f"Wrote {OUT_CSV}")
    print(f"Wrote {OUT_JSON}")
    print(f"Wrote {OUT_MD}")
    print()
    print(f"Match rate: {report['match_rate_pct']}% ({n_matched}/{n_total})")
    for b, s in report["by_bucket"].items():
        print(f"  {b}: n={s['n']}, mean={s['mean_cfscore']}, "
              f"L/C/R = {s['pct_left']}/{s['pct_center']}/{s['pct_right']}")


if __name__ == "__main__":
    main()
