"""Re-score Top Handle / Match Reason in attorney_x_handles.xlsx without
re-querying. Uses the cached raw candidates in the 'Handles' or 'All
Candidates' column. Safe to run repeatedly — overwrites only the derived
columns.
"""

from __future__ import annotations

import pandas as pd

from x_test import OUTPUT_PATH, pick_best_handle


def main() -> None:
    df = pd.read_excel(OUTPUT_PATH)

    raw_col = "All Candidates" if "All Candidates" in df.columns else "Handles"
    df[raw_col] = df[raw_col].fillna("")
    df["First Name"] = df["First Name"].fillna("")
    df["Last Name"] = df["Last Name"].fillna("")
    df["Firm"] = df["Firm"].fillna("")

    tops, reasons = [], []
    for _, row in df.iterrows():
        cands = [h.strip() for h in row[raw_col].split(",") if h.strip()]
        top, reason = pick_best_handle(cands, row["First Name"],
                                       row["Last Name"], row["Firm"])
        tops.append(top)
        reasons.append(reason)

    df["Top Handle"] = tops
    df["Match Reason"] = reasons
    if raw_col == "Handles":
        df = df.rename(columns={"Handles": "All Candidates"})

    cols = ["Firm", "First Name", "Last Name", "Top Handle",
            "Match Reason", "All Candidates", "Status"]
    df = df[[c for c in cols if c in df.columns]]
    df.to_excel(OUTPUT_PATH, index=False)

    personal = (df["Top Handle"] != "").sum()
    print(f"Total rows: {len(df)}")
    print(f"Personal handles found: {personal}")
    print()
    print("Match reason breakdown:")
    print(df["Match Reason"].value_counts().to_string())
    print()
    print("All personal hits:")
    hits = df[df["Top Handle"] != ""]
    print(hits[["First Name", "Last Name", "Firm", "Top Handle",
                "Match Reason"]].to_string(index=False))


if __name__ == "__main__":
    main()
