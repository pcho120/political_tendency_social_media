from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


INPUT_FOLLOWINGS = Path("attorney_followings.parquet")
INPUT_ELITE = Path("elite_accounts.csv")
INPUT_VERIFIED = Path("attorney_handles_verified.xlsx")
OUTPUT_PATH = Path("attorneys_scored.csv")

OUTPUT_COLUMNS = [
    "attorney_user_id",
    "Firm",
    "First Name",
    "Last Name",
    "theta",
    "n_elite_followed",
    "confidence",
    "ideology_label",
]


def write_empty_output() -> None:
    df = pd.DataFrame(columns=OUTPUT_COLUMNS)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"No data available — wrote empty {OUTPUT_PATH}")


def _normalize_id(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def _load_elite_scores(elite: pd.DataFrame) -> dict[str, float]:
    required = {"user_id", "dw_nominate"}
    if not required.issubset(elite.columns):
        missing = sorted(required.difference(elite.columns))
        print(f"[WARN] elite_accounts.csv missing column(s): {missing}")
        return {}

    lookup = elite[["user_id", "dw_nominate"]].copy()
    lookup["user_id"] = _normalize_id(lookup["user_id"])
    lookup["dw_nominate"] = pd.to_numeric(lookup["dw_nominate"], errors="coerce")
    lookup = lookup.dropna(subset=["user_id", "dw_nominate"])
    lookup = lookup[lookup["user_id"] != ""]
    return dict(zip(lookup["user_id"], lookup["dw_nominate"]))


def score_ca(followings: pd.DataFrame, elite_scores: dict[str, float]) -> pd.DataFrame:
    import scipy.sparse as sp
    from sklearn.utils.extmath import randomized_svd

    attorneys = sorted(followings["attorney_user_id"].unique())
    elites = sorted(followings["elite_user_id"].unique())
    atty_idx = {attorney_id: i for i, attorney_id in enumerate(attorneys)}
    elite_idx = {elite_id: i for i, elite_id in enumerate(elites)}

    rows = [atty_idx[attorney_id] for attorney_id in followings["attorney_user_id"]]
    cols = [elite_idx[elite_id] for elite_id in followings["elite_user_id"]]
    X = sp.csr_matrix(
        (np.ones(len(rows)), (rows, cols)),
        shape=(len(attorneys), len(elites)),
        dtype=float,
    )

    grand_total = float(X.sum())
    if grand_total <= 0 or X.shape[0] < 2 or X.shape[1] < 2:
        return score_weighted_avg(followings)

    row_masses = np.asarray(X.sum(axis=1)).ravel() / grand_total
    col_masses = np.asarray(X.sum(axis=0)).ravel() / grand_total
    row_masses = np.maximum(row_masses, 1e-10)
    col_masses = np.maximum(col_masses, 1e-10)

    P = X.toarray() / grand_total
    expected = np.outer(row_masses, col_masses)
    S = (
        sp.diags(1.0 / np.sqrt(row_masses))
        @ (P - expected)
        @ sp.diags(1.0 / np.sqrt(col_masses))
    )

    U, _, Vt = randomized_svd(S, n_components=1, random_state=42)
    theta_raw = U[:, 0]
    elite_component = Vt[0]
    elite_dw = np.array([elite_scores.get(elite_id, np.nan) for elite_id in elites], dtype=float)

    valid = np.isfinite(elite_component) & np.isfinite(elite_dw)
    if valid.sum() < 2 or np.nanstd(elite_component[valid]) == 0 or np.nanstd(elite_dw[valid]) == 0:
        return score_weighted_avg(followings)

    corr = np.corrcoef(elite_component[valid], elite_dw[valid])[0, 1]
    if np.isfinite(corr) and corr < 0:
        theta_raw = -theta_raw
        elite_component = -elite_component

    coef = np.polyfit(elite_component[valid], elite_dw[valid], 1)
    theta_scaled = np.polyval(coef, theta_raw)

    n_elite = followings.groupby("attorney_user_id").size().reindex(attorneys, fill_value=0)
    return pd.DataFrame(
        {
            "attorney_user_id": attorneys,
            "theta": theta_scaled,
            "n_elite_followed": n_elite.values,
        }
    )


def score_weighted_avg(followings: pd.DataFrame) -> pd.DataFrame:
    return (
        followings.groupby("attorney_user_id")
        .agg(theta=("dw_nominate", "mean"), n_elite_followed=("dw_nominate", "count"))
        .reset_index()
    )


def load_attorney_metadata() -> pd.DataFrame:
    if not INPUT_VERIFIED.exists():
        return pd.DataFrame(columns=["attorney_user_id", "Firm", "First Name", "Last Name"])

    try:
        verified = pd.read_excel(INPUT_VERIFIED)
    except Exception as exc:
        print(f"[WARN] Could not read {INPUT_VERIFIED}: {exc}")
        return pd.DataFrame(columns=["attorney_user_id", "Firm", "First Name", "Last Name"])

    uid_col = None
    for candidate in ("attorney_user_id", "user_id", "twitter_id", "id"):
        if candidate in verified.columns:
            uid_col = candidate
            break

    if uid_col is None:
        print(f"[WARN] No attorney user ID column found in {INPUT_VERIFIED}")
        return pd.DataFrame(columns=["attorney_user_id", "Firm", "First Name", "Last Name"])

    metadata = verified.copy()
    metadata["attorney_user_id"] = _normalize_id(metadata[uid_col])
    for col in ("Firm", "First Name", "Last Name"):
        if col not in metadata.columns:
            metadata[col] = pd.NA

    metadata = metadata[["attorney_user_id", "Firm", "First Name", "Last Name"]]
    metadata = metadata.dropna(subset=["attorney_user_id"])
    metadata = metadata[metadata["attorney_user_id"] != ""]
    return metadata.drop_duplicates(subset=["attorney_user_id"])


def ideology_label(theta: float) -> str:
    if pd.isna(theta):
        return ""
    if theta < -0.33:
        return "Liberal"
    if theta > 0.33:
        return "Conservative"
    return "Moderate"


def confidence_label(n_elite_followed: int) -> str:
    if n_elite_followed >= 10:
        return "high"
    if n_elite_followed >= 5:
        return "medium"
    return "low"


def finalize_scores(scores: pd.DataFrame) -> pd.DataFrame:
    metadata = load_attorney_metadata()
    output = scores.copy()
    output["attorney_user_id"] = _normalize_id(output["attorney_user_id"])
    output = output.merge(metadata, on="attorney_user_id", how="left")

    for col in ("Firm", "First Name", "Last Name"):
        output[col] = output[col].fillna("")

    output["n_elite_followed"] = output["n_elite_followed"].fillna(0).astype(int)
    output["confidence"] = output["n_elite_followed"].map(confidence_label)
    output["ideology_label"] = output["theta"].map(ideology_label)
    output = output[OUTPUT_COLUMNS]
    return output.sort_values("attorney_user_id").reset_index(drop=True)


def main() -> None:
    if not INPUT_FOLLOWINGS.exists() or not INPUT_ELITE.exists():
        write_empty_output()
        return

    followings = pd.read_parquet(INPUT_FOLLOWINGS)
    if len(followings) == 0:
        write_empty_output()
        return

    required_following_cols = {"attorney_user_id", "elite_user_id"}
    if not required_following_cols.issubset(followings.columns):
        missing = sorted(required_following_cols.difference(followings.columns))
        print(f"[WARN] attorney_followings.parquet missing column(s): {missing}")
        write_empty_output()
        return

    elite = pd.read_csv(INPUT_ELITE)
    elite_scores = _load_elite_scores(elite)
    if not elite_scores:
        write_empty_output()
        return

    followings = followings[["attorney_user_id", "elite_user_id"]].copy()
    followings["attorney_user_id"] = _normalize_id(followings["attorney_user_id"])
    followings["elite_user_id"] = _normalize_id(followings["elite_user_id"])
    followings = followings.dropna(subset=["attorney_user_id", "elite_user_id"])
    followings = followings[(followings["attorney_user_id"] != "") & (followings["elite_user_id"] != "")]
    followings = followings.drop_duplicates(subset=["attorney_user_id", "elite_user_id"])

    followings["dw_nominate"] = followings["elite_user_id"].map(elite_scores)
    followings = followings.dropna(subset=["dw_nominate"])
    if len(followings) == 0:
        write_empty_output()
        return

    n_attorneys = followings["attorney_user_id"].nunique()
    median_elite = followings.groupby("attorney_user_id").size().median()

    if n_attorneys >= 10 and median_elite >= 5:
        print(f"[INFO] Scoring {n_attorneys} attorneys with correspondence analysis.")
        scores = score_ca(followings, elite_scores)
    else:
        print(f"[INFO] Scoring {n_attorneys} attorneys with weighted average fallback.")
        scores = score_weighted_avg(followings)

    output = finalize_scores(scores)
    output.to_csv(OUTPUT_PATH, index=False)
    print(f"Wrote {len(output)} scored attorneys to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
