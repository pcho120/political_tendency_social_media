"""Split 'Attorney Name' column into 'First Name' and 'Last Name'.

Reads attorney_list.xlsx, adds two new columns positioned right after
'Attorney Name', and writes attorney_list_split.xlsx.

Splitting rule: whitespace-split. First token -> First Name, last token ->
Last Name. Middle names/initials are dropped.
"""

from __future__ import annotations

import pandas as pd

INPUT_PATH = "attorney_list.xlsx"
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
    df = pd.read_excel(INPUT_PATH)

    if NAME_COL not in df.columns:
        raise SystemExit(f"Column '{NAME_COL}' not found. Columns: {list(df.columns)}")

    split = df[NAME_COL].map(split_name)
    df["First Name"] = [s[0] for s in split]
    df["Last Name"] = [s[1] for s in split]

    cols = list(df.columns)
    cols.remove("First Name")
    cols.remove("Last Name")
    insert_at = cols.index(NAME_COL) + 1
    cols = cols[:insert_at] + ["First Name", "Last Name"] + cols[insert_at:]
    df = df[cols]

    df.to_excel(OUTPUT_PATH, index=False)

    total = len(df)
    empty = (df["First Name"] == "").sum()
    print(f"Rows: {total}")
    print(f"Empty names: {empty}")
    print(f"Wrote: {OUTPUT_PATH}")
    print(df[[NAME_COL, "First Name", "Last Name"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
