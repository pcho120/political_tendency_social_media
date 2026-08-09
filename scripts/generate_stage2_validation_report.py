from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import match_profiles as mp


def build_mock_profile(row) -> dict:
    followers = row.get("X_followers_count")
    return {
        "name": str(row.get("X_name") or ""),
        "description": str(row.get("X_description") or ""),
        "location": "",
        "verified": bool(row.get("Verified", False)),
        "protected": False,
        "profile_image_url": "",
        "public_metrics": {
            "followers_count": 0 if (followers is None or (isinstance(followers, float) and pd.isna(followers))) else int(followers),
            "tweet_count": 0,
            "following_count": 0,
        },
        "entities": {},
    }


def classify_entry(row) -> str:
    handle = row.get("Top Handle")
    if not handle or (isinstance(handle, float) and pd.isna(handle)):
        return "No Profile"
    bio = str(row.get("X_description") or "")
    name = str(row.get("X_name") or "")
    if not bio.strip() and not name.strip():
        return "No Bio"
    return "Stage2"


def main(sample: int | None = None):
    df = pd.read_excel("attorney_handles_verified.xlsx")
    if sample:
        df = df.head(sample)

    total = len(df)
    summary = {
        "Total Attorneys": total,
        "Stage1 Pass (has handle)": 0,
        "Stage2 Entered": 0,
        "PASS": 0,
        "REVIEW": 0,
        "FAIL": 0,
        "No Profile": 0,
        "No Bio": 0,
    }

    score_rows = []
    profile_rows = []
    pass_rows = []
    review_rows = []
    fail_rows = []

    for _, row in df.iterrows():
        firm = str(row.get("Firm") or "")
        first = str(row.get("First Name") or "")
        last = str(row.get("Last Name") or "")
        handle = row.get("Top Handle")
        attorney = f"{first} {last}".strip()
        firm_keyword = mp.get_firm_keyword(firm)

        entry_type = classify_entry(row)
        has_handle = not (not handle or (isinstance(handle, float) and pd.isna(handle)))
        if has_handle:
            summary["Stage1 Pass (has handle)"] += 1

        if entry_type == "No Profile":
            summary["No Profile"] += 1
            profile_rows.append({
                "Attorney": attorney, "Firm": firm,
                "Handle": str(handle) if has_handle else "",
                "Bio Empty": True, "Location Empty": True,
                "Website Empty": True, "Followers": None,
                "Following": None, "Joined Date": None,
                "Verified": False, "Protected": False,
                "Profile Image URL": "",
                "Retrieval Reason": str(row.get("Verify_reason") or row.get("Match Reason") or "no_handle"),
            })
            continue

        if entry_type == "No Bio":
            summary["No Bio"] += 1
            profile_rows.append({
                "Attorney": attorney, "Firm": firm,
                "Handle": str(handle),
                "Bio Empty": True, "Location Empty": True,
                "Website Empty": True, "Followers": None,
                "Following": None, "Joined Date": None,
                "Verified": bool(row.get("Verified", False)),
                "Protected": False,
                "Profile Image URL": "",
                "Retrieval Reason": "profile_found_no_bio",
            })

        summary["Stage2 Entered"] += 1
        profile = build_mock_profile(row)
        s2 = mp.stage2_score_profile(profile, first, last, firm_keyword, attorney_office="")

        x_name = profile["name"]
        nm = mp.name_match(first, last, x_name)
        emp = s2.get("employment_score", 0)
        att = s2.get("attorney_score", 0)
        prac = s2.get("practice_score", 0)
        loc = s2.get("location_score", 0)
        is_contradiction = bool(s2.get("name_contradiction"))
        penalty = -50 if is_contradiction else 0
        total_add = s2.get("total_add", 0)
        base_s1 = 60
        final_score = base_s1 + total_add
        score_detail = f"base={base_s1} emp={emp} att={att} prac={prac} loc={loc} penalty={penalty} => {final_score}"

        firm_in_bio = bool(s2.get("matched_firm"))
        if nm >= 90 and firm_in_bio and final_score >= 80:
            decision = "PASS"
        elif nm >= 75 and (emp > 0 or att > 0) and final_score >= 60:
            decision = "REVIEW"
        elif nm >= 75 and final_score >= 60:
            decision = "REVIEW"
        elif nm >= 40 or att > 0:
            decision = "REVIEW"
        else:
            decision = "FAIL"

        summary[decision] += 1

        bio_val = str(row.get("X_description") or "")
        followers_val = row.get("X_followers_count")
        verified_val = bool(row.get("Verified", False))

        score_row = {
            "Attorney": attorney, "Firm": firm, "Handle": str(handle),
            "Display Name": x_name,
            "Employment Score": emp, "Attorney Score": att,
            "Practice Score": prac, "Location Score": loc,
            "Name Match Score": nm, "Penalty Score": penalty,
            "Final Score": final_score, "Score Detail": score_detail,
            "Name Contradiction": is_contradiction,
            "Matched Firm": s2.get("matched_firm", ""),
            "Matched Practice": s2.get("matched_practice", ""),
            "Decision": decision,
            "Reason": s2.get("decision_reason", ""),
        }
        score_rows.append(score_row)

        bio_empty = not bio_val.strip()
        profile_rows.append({
            "Attorney": attorney, "Firm": firm,
            "Handle": str(handle),
            "Bio Empty": bio_empty,
            "Location Empty": True,
            "Website Empty": True,
            "Followers": int(followers_val) if followers_val and not pd.isna(followers_val) else None,
            "Following": None,
            "Joined Date": None,
            "Verified": verified_val,
            "Protected": False,
            "Profile Image URL": "",
            "Retrieval Reason": "ok" if not bio_empty else "profile_found_no_bio",
        })

        if decision == "PASS":
            pass_rows.append(score_row)
        elif decision == "REVIEW":
            review_rows.append(score_row)
        else:
            fail_rows.append(score_row)

    print(f"\n{'='*58}")
    print(f"  Stage2 Validation Report")
    print(f"{'='*58}")
    print(f"  Total Attorneys          {summary['Total Attorneys']:>8,}")
    print(f"  Stage1 Pass (has handle) {summary['Stage1 Pass (has handle)']:>8,}")
    print(f"  Stage2 Entered           {summary['Stage2 Entered']:>8,}")
    print(f"  PASS                     {summary['PASS']:>8,}")
    print(f"  REVIEW                   {summary['REVIEW']:>8,}")
    print(f"  FAIL                     {summary['FAIL']:>8,}")
    print(f"  No Profile               {summary['No Profile']:>8,}")
    print(f"  No Bio                   {summary['No Bio']:>8,}")
    print(f"{'='*58}")

    prof_df = pd.DataFrame(profile_rows)
    has_profile = prof_df[prof_df["Retrieval Reason"] != "no_handle"]
    profile_summary = {
        "Profile Collected": len(has_profile),
        "Bio Missing": int(has_profile["Bio Empty"].sum()) if len(has_profile) else 0,
        "Website Missing": int(has_profile["Website Empty"].sum()) if len(has_profile) else 0,
        "Location Missing": int(has_profile["Location Empty"].sum()) if len(has_profile) else 0,
        "Joined Date Missing": len(has_profile),
        "Followers Missing": int(has_profile["Followers"].isna().sum()) if len(has_profile) else 0,
        "Following Missing": int(has_profile["Following"].isna().sum()) if len(has_profile) else 0,
        "Verified Accounts": int(has_profile["Verified"].sum()) if len(has_profile) else 0,
        "Protected Accounts": int(has_profile["Protected"].sum()) if len(has_profile) else 0,
    }
    print(f"\n  Profile Collection Summary")
    for k, v in profile_summary.items():
        print(f"    {k:<28} {v:>8,}")
    print()

    score_cols = [
        "Attorney", "Firm", "Handle", "Display Name",
        "Name Match Score", "Employment Score", "Attorney Score",
        "Practice Score", "Location Score", "Penalty Score",
        "Final Score", "Score Detail", "Name Contradiction",
        "Matched Firm", "Matched Practice",
        "Decision", "Reason",
    ]
    profile_cols = [
        "Attorney", "Firm", "Handle",
        "Bio Empty", "Location Empty", "Website Empty",
        "Followers", "Following", "Joined Date",
        "Verified", "Protected", "Profile Image URL",
        "Retrieval Reason",
    ]

    score_df   = pd.DataFrame(score_rows, columns=score_cols)
    prof_out   = pd.DataFrame(profile_rows, columns=profile_cols)
    pass_df    = pd.DataFrame(pass_rows[:20], columns=score_cols)
    review_df  = pd.DataFrame(review_rows[:20], columns=score_cols)
    fail_df    = pd.DataFrame(fail_rows[:20], columns=score_cols)
    summary_df = pd.DataFrame([summary])
    prof_sum_df = pd.DataFrame([profile_summary])

    out_path = Path("stage2_validation_report.xlsx")
    with pd.ExcelWriter(out_path) as writer:
        summary_df.to_excel(writer, index=False, sheet_name="1_Summary")
        score_df.to_excel(writer, index=False, sheet_name="2_Score_Breakdown")
        prof_sum_df.to_excel(writer, index=False, sheet_name="3_Profile_Collection_Summary")
        prof_out.to_excel(writer, index=False, sheet_name="4_Profile_Details")
        pass_df.to_excel(writer, index=False, sheet_name="5_PASS_Sample")
        review_df.to_excel(writer, index=False, sheet_name="6_REVIEW_Sample")
        fail_df.to_excel(writer, index=False, sheet_name="7_FAIL_Sample")

    print(f"  Wrote {out_path}")
    print(f"    Score Breakdown: {len(score_df):,} rows")
    print(f"    Profile Details: {len(prof_out):,} rows")
    print(f"    PASS sample: {len(pass_df)} | REVIEW sample: {len(review_df)} | FAIL sample: {len(fail_df)}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=None)
    args = parser.parse_args()
    main(sample=args.sample)
