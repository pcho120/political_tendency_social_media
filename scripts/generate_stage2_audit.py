from pathlib import Path
import sys
import json
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def main(input_path: str = "attorney_profiles_matched.xlsx", sample: int = 200):
    p = Path(input_path)
    if not p.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    df = pd.read_excel(p).head(sample)

    rows = []
    for _, r in df.iterrows():
        attorney = r.get("Attorney Name") or f"{r.get('First Name','')} {r.get('Last Name','')}".strip()
        handle = r.get("top_handle") or ""
        x_name = r.get("x_name") or ""
        bio = r.get("x_bio") or ""
        location = r.get("x_location") or ""
        firm = r.get("Firm") or ""
        firm_keyword = mp.get_firm_keyword(str(firm))

        scored_raw = r.get("_stage1_scored_details") or "[]"
        try:
            scored = json.loads(scored_raw)
        except Exception:
            scored = []

        matched_firm = r.get("s2_matched_firm") or ""
        matched_practice = r.get("s2_matched_practice") or ""
        emp_score = r.get("s2_employment_score") or 0
        att_score = r.get("s2_attorney_score") or 0
        prac_score = r.get("s2_practice_score") or 0
        loc_score = r.get("s2_location_score") or 0
        final_score = r.get("confidence_score") or 0
        decision = r.get("s2_decision") or ("PASS" if r.get("match_status") == "accepted" else ("REVIEW" if r.get("match_status") == "review" else "FAIL"))
        reason = r.get("match_reason") or ""
        website = ""

        rows.append({
            "Attorney": attorney,
            "Candidate Handle": handle,
            "Display Name": x_name,
            "Bio": bio,
            "Website": website,
            "Location": location,
            "Matched Firm": matched_firm,
            "Matched Office": "",
            "Matched Practice": matched_practice,
            "Attorney Score": att_score,
            "Employment Score": emp_score,
            "Location Score": loc_score,
            "Final Score": final_score,
            "Decision": decision,
            "Reason": reason,
        })

    out = pd.DataFrame(rows, columns=[
        "Attorney", "Candidate Handle", "Display Name", "Bio", "Website", "Location",
        "Matched Firm", "Matched Office", "Matched Practice",
        "Attorney Score", "Employment Score", "Location Score",
        "Final Score", "Decision", "Reason",
    ])
    out.to_excel("stage2_validation_audit.xlsx", index=False)
    print(f"Wrote stage2_validation_audit.xlsx with {len(out)} rows")
    print(f"PASS: {(out['Decision']=='PASS').sum()}  REVIEW: {(out['Decision']=='REVIEW').sum()}  FAIL: {(out['Decision']=='FAIL').sum()}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="attorney_profiles_matched.xlsx")
    parser.add_argument("--sample", type=int, default=200)
    args = parser.parse_args()
    main(input_path=args.input, sample=args.sample)
