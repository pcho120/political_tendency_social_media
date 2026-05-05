"""Stream-filter DIME contributors and match against AmLaw partner list.

One pass over dime_contributors_1979_2024.csv.gz (~36M rows).
For each row:
  1. Skip non-individuals (corp/PAC).
  2. Normalize employer field; check if any firm alias substring matches.
  3. If match, build (last_name, first_initial, state) lookup key.
  4. Cross-reference against partner list keyed the same way.

Output: data/matches.csv with attorney+cfscore+match_method+confidence.
"""
import csv
import gzip
import json
import re
import sys
from collections import defaultdict

PARTNERS_CSV = "data/top50_partners.csv"
DIME_CSV_GZ = "data/dime_contributors_1979_2024.csv.gz"
ALIASES_JSON = "data/firm_aliases_inverted.json"
OUT_CSV = "output/matches.csv"
OUT_REPORT = "output/match_report.json"


def normalize_employer(s):
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def normalize_name(s):
    if not s:
        return ""
    s = s.lower().strip()
    s = re.sub(r"[^a-z\s\-']", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_partner_name(name):
    """Return (first, middle_initial, last) from typical 'First M. Last' format."""
    norm = normalize_name(name)
    parts = norm.split()
    if len(parts) < 2:
        return None
    first = parts[0]
    last = parts[-1]
    middle_init = parts[1][0] if len(parts) >= 3 else ""
    return first, middle_init, last


def parse_dime_name(name):
    """DIME often stores 'last, first middle' format."""
    norm = normalize_name(name)
    if "," in name:
        last_part, _, rest = name.partition(",")
        last = normalize_name(last_part).split()[-1] if normalize_name(last_part) else ""
        rest_parts = normalize_name(rest).split()
        first = rest_parts[0] if rest_parts else ""
        middle = rest_parts[1][0] if len(rest_parts) >= 2 else ""
        return first, middle, last
    parts = norm.split()
    if len(parts) < 2:
        return None
    return parts[0], (parts[1][0] if len(parts) >= 3 else ""), parts[-1]


def load_partners():
    by_key = defaultdict(list)
    rows = []
    with open(PARTNERS_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            parsed = parse_partner_name(r["attorney_name"])
            if not parsed:
                continue
            first, middle, last = parsed
            r["_first"] = first
            r["_middle"] = middle
            r["_last"] = last
            rows.append(r)
            key_strict = (last, first, r["firm"], r["state"])
            key_loose = (last, first[0] if first else "", r["firm"])
            key_state = (last, first, r["state"])
            by_key[("strict", key_strict)].append(r)
            by_key[("loose", key_loose)].append(r)
            by_key[("state", key_state)].append(r)
    return rows, by_key


def load_alias_index():
    inv = json.load(open(ALIASES_JSON))
    aliases = sorted(inv.keys(), key=len, reverse=True)
    return inv, aliases


def find_firm(employer_norm, alias_index, aliases):
    if not employer_norm:
        return None
    for a in aliases:
        if a in employer_norm:
            return alias_index[a][0]
    return None


def main():
    print("Loading partners...", file=sys.stderr)
    partners, by_key = load_partners()
    print(f"  {len(partners)} partners loaded", file=sys.stderr)

    inv, aliases = load_alias_index()
    print(f"  {len(aliases)} firm aliases loaded", file=sys.stderr)

    matches = []
    counters = {
        "rows_total": 0,
        "rows_individual": 0,
        "rows_employer_matches_firm": 0,
        "rows_with_cfscore": 0,
        "matched_strict": 0,
        "matched_loose": 0,
        "matched_state_only": 0,
    }

    with gzip.open(DIME_CSV_GZ, "rt", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            counters["rows_total"] += 1
            if counters["rows_total"] % 1_000_000 == 0:
                print(
                    f"  processed {counters['rows_total']:,} rows, "
                    f"matched {len(matches):,}",
                    file=sys.stderr,
                )

            if row.get("contributor.type") != "I":
                continue
            counters["rows_individual"] += 1

            employer = row.get("most.recent.contributor.employer", "")
            employer_norm = normalize_employer(employer)
            firm = find_firm(employer_norm, inv, aliases)
            if not firm:
                continue
            counters["rows_employer_matches_firm"] += 1

            cfscore = row.get("contributor.cfscore")
            if not cfscore or cfscore in ("NA", ""):
                continue
            try:
                cfscore = float(cfscore)
            except ValueError:
                continue
            counters["rows_with_cfscore"] += 1

            parsed = parse_dime_name(row.get("most.recent.contributor.name", ""))
            if not parsed:
                continue
            d_first, d_middle, d_last = parsed
            d_state = (row.get("most.recent.contributor.state") or "").upper()

            hit_method = None
            hit_partner = None
            cands = by_key.get(("strict", (d_last, d_first, firm, d_state)))
            if cands:
                hit_method = "strict_name_firm_state"
                hit_partner = cands[0]
                counters["matched_strict"] += 1
            else:
                cands = by_key.get(("loose", (d_last, d_first[0] if d_first else "", firm)))
                if cands:
                    hit_method = "loose_lastname_initial_firm"
                    hit_partner = cands[0]
                    counters["matched_loose"] += 1

            if hit_partner:
                amounts = []
                for yr in range(1980, 2026, 2):
                    v = row.get(f"amount.{yr}")
                    try:
                        amounts.append(float(v) if v else 0.0)
                    except ValueError:
                        amounts.append(0.0)
                total_amount = sum(amounts)
                num_distinct = row.get("num.distinct", "0")

                confidence = "high" if hit_method == "strict_name_firm_state" else "medium"

                matches.append(
                    {
                        "attorney": hit_partner["attorney_name"],
                        "firm": hit_partner["firm"],
                        "title": hit_partner["title"],
                        "xlsx_state": hit_partner["state"],
                        "dime_name": row.get("most.recent.contributor.name"),
                        "dime_employer": employer,
                        "dime_state": d_state,
                        "dime_occupation": row.get("most.recent.contributor.occupation"),
                        "cfscore": cfscore,
                        "total_amount": total_amount,
                        "num_distinct_contributions": num_distinct,
                        "first_cycle": row.get("first_cycle_active"),
                        "last_cycle": row.get("last_cycle_active"),
                        "match_method": hit_method,
                        "confidence": confidence,
                        "bonica_cid": row.get("bonica.cid"),
                    }
                )

    print(f"\nFinal counters: {json.dumps(counters, indent=2)}", file=sys.stderr)
    print(f"Total matches: {len(matches)}", file=sys.stderr)

    seen = set()
    deduped = []
    for m in sorted(matches, key=lambda x: (x["confidence"] != "high", -x["total_amount"])):
        key = (m["attorney"], m["firm"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(m)
    print(f"Unique attorneys matched: {len(deduped)}", file=sys.stderr)

    if matches:
        with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(deduped[0].keys()))
            w.writeheader()
            w.writerows(deduped)

    with open(OUT_REPORT, "w") as f:
        json.dump({"counters": counters, "n_unique_matches": len(deduped)}, f, indent=2)


if __name__ == "__main__":
    main()
