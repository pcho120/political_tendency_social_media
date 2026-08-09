"""Split 'Attorney Name' column into 'First Name' and 'Last Name'.

Reads attorney_list.xlsx, adds two new columns positioned right after
'Attorney Name', and writes attorney_list_split.xlsx.

Splitting rule: whitespace-split. First token -> First Name, last token ->
Last Name. Middle names/initials are dropped.
"""

from __future__ import annotations

import pandas as pd

INPUT_PATH = "Attorneys.xlsx"
OUTPUT_PATH = "attorney_list_split.xlsx"
NAME_COL = "Attorney Name"


def split_name(full: object) -> tuple[str, str]:
    if not isinstance(full, str):
        return "", ""
    tokens = full.split()
    if not tokens:
        return "", ""
    if len(tokens) == 1:
        return tokens[0], ""
    return tokens[0], tokens[-1]


def main() -> None:
    # Read the 'Attorneys' sheet explicitly (the file contains multiple sheets)
    df = pd.read_excel(INPUT_PATH, sheet_name="Attorneys")

    if NAME_COL not in df.columns:
        raise SystemExit(f"Column '{NAME_COL}' not found. Columns: {list(df.columns)}")

    # Compute split names using existing logic
    split = df[NAME_COL].map(split_name)
    df["First Name"] = [s[0] for s in split]
    df["Last Name"] = [s[1] for s in split]

    # Ensure required columns exist; if missing, create as empty strings
    required_input_cols = ["Firm", NAME_COL, "Title", "Profile URL"]
    for col in required_input_cols:
        if col not in df.columns:
            df[col] = ""

    # Keep only the six specified columns in this order
    keep_cols = ["Firm", NAME_COL, "First Name", "Last Name", "Title", "Profile URL"]
    df = df[keep_cols]

    # Drop rows where both First Name and Last Name are empty
    df = df[~((df["First Name"] == "") & (df["Last Name"] == ""))]

    # Drop duplicates based on (Firm, First Name, Last Name)
    df = df.drop_duplicates(subset=["Firm", "First Name", "Last Name"])

    df.to_excel(OUTPUT_PATH, index=False)

    total = len(df)
    empty = ((df["First Name"] == "") & (df["Last Name"] != "")).sum()
    empty_first = (df["First Name"] == "").sum()
    print(f"Rows: {total}")
    print(f"Empty first names: {empty_first}")
    print(f"Wrote: {OUTPUT_PATH}")
    print(df[[NAME_COL, "First Name", "Last Name"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
