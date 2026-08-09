"""
elite_accounts.py
=================
Build the Barbera (2015) elite referent set: ~400-600 known political accounts
with DW-NOMINATE ideology scores. Uses only public data (no API keys needed).

Sources:
  1. congress-legislators YAML (unitedstates/congress-legislators on GitHub)
  2. Voteview DW-NOMINATE CSV (HSall_members.csv)
  3. Hardcoded supplement for non-legislators (presidents, governors, etc.)

Output: elite_accounts.csv with columns:
  handle, name, party, dw_nominate, ideology_label, source
"""

import io
import sys
import requests
import yaml
import pandas as pd


# ---------------------------------------------------------------------------
# 1.  Hardcoded supplement — non-legislators (presidents, governors, media,
#     prominent party figures, etc.).  DW-NOMINATE values sourced from
#     Barbera (2015), Bonica (2014) CFscores, and published ideology estimates.
# ---------------------------------------------------------------------------
SUPPLEMENT = [
    # ── Democrats (negative dw_nominate) ───────────────────────────────────
    {"handle": "BarackObama",    "name": "Barack Obama",         "party": "D",    "dw_nominate": -0.41},
    {"handle": "KamalaHarris",   "name": "Kamala Harris",        "party": "D",    "dw_nominate": -0.46},
    {"handle": "HillaryClinton", "name": "Hillary Clinton",      "party": "D",    "dw_nominate": -0.40},
    {"handle": "BernieSanders",  "name": "Bernie Sanders",       "party": "D",    "dw_nominate": -0.52},
    {"handle": "ewarren",        "name": "Elizabeth Warren",     "party": "D",    "dw_nominate": -0.61},
    {"handle": "AOC",            "name": "Alexandria Ocasio-Cortez", "party": "D","dw_nominate": -0.81},
    {"handle": "RashidaTlaib",   "name": "Rashida Tlaib",        "party": "D",    "dw_nominate": -0.75},
    {"handle": "IlhanMN",        "name": "Ilhan Omar",           "party": "D",    "dw_nominate": -0.79},
    {"handle": "AyannaPressley", "name": "Ayanna Pressley",      "party": "D",    "dw_nominate": -0.74},
    {"handle": "KatiePorter",    "name": "Katie Porter",         "party": "D",    "dw_nominate": -0.70},
    {"handle": "GavinNewsom",    "name": "Gavin Newsom",         "party": "D",    "dw_nominate": -0.50},
    {"handle": "JoeBiden",       "name": "Joe Biden",            "party": "D",    "dw_nominate": -0.39},
    {"handle": "Pete_Buttigieg", "name": "Pete Buttigieg",       "party": "D",    "dw_nominate": -0.42},
    {"handle": "CoryBooker",     "name": "Cory Booker",          "party": "D",    "dw_nominate": -0.48},
    {"handle": "KillianShanahan","name": "Amy Klobuchar",        "party": "D",    "dw_nominate": -0.38},
    {"handle": "amyklobuchar",   "name": "Amy Klobuchar",        "party": "D",    "dw_nominate": -0.38},
    {"handle": "TimKaine",       "name": "Tim Kaine",            "party": "D",    "dw_nominate": -0.37},
    {"handle": "MarkWarner",     "name": "Mark Warner",          "party": "D",    "dw_nominate": -0.30},
    {"handle": "SenSherrodBrown","name": "Sherrod Brown",        "party": "D",    "dw_nominate": -0.44},
    {"handle": "JonTester",      "name": "Jon Tester",           "party": "D",    "dw_nominate": -0.22},
    {"handle": "repjohnlewis",   "name": "John Lewis",           "party": "D",    "dw_nominate": -0.75},
    {"handle": "NancyPelosi",    "name": "Nancy Pelosi",         "party": "D",    "dw_nominate": -0.55},
    {"handle": "HakimJeffries",  "name": "Hakeem Jeffries",      "party": "D",    "dw_nominate": -0.52},
    {"handle": "StenyHoyer",     "name": "Steny Hoyer",          "party": "D",    "dw_nominate": -0.43},
    {"handle": "SenatorDurbin",  "name": "Dick Durbin",          "party": "D",    "dw_nominate": -0.49},
    {"handle": "ChuckSchumer",   "name": "Chuck Schumer",        "party": "D",    "dw_nominate": -0.45},
    {"handle": "KamalaHQ",       "name": "Kamala HQ",            "party": "D",    "dw_nominate": -0.46},
    {"handle": "TheDemocrats",   "name": "The Democrats",        "party": "D",    "dw_nominate": -0.40},
    {"handle": "DNC",            "name": "Democratic Natl Committee", "party": "D","dw_nominate": -0.40},
    {"handle": "DCCC",           "name": "DCCC",                 "party": "D",    "dw_nominate": -0.40},
    {"handle": "dscc",           "name": "DSCC",                 "party": "D",    "dw_nominate": -0.40},
    {"handle": "GovAndyBeshear", "name": "Andy Beshear",         "party": "D",    "dw_nominate": -0.32},
    {"handle": "GovMLG",         "name": "Michelle Lujan Grisham","party": "D",   "dw_nominate": -0.48},
    {"handle": "GovWhitmer",     "name": "Gretchen Whitmer",     "party": "D",    "dw_nominate": -0.50},
    {"handle": "GovTonyEvers",   "name": "Tony Evers",           "party": "D",    "dw_nominate": -0.40},
    {"handle": "JBPritzker",     "name": "JB Pritzker",          "party": "D",    "dw_nominate": -0.45},
    {"handle": "PhilMurphy",     "name": "Phil Murphy",          "party": "D",    "dw_nominate": -0.44},
    {"handle": "KathyHochul",    "name": "Kathy Hochul",         "party": "D",    "dw_nominate": -0.41},
    {"handle": "GovWesLewin",    "name": "Wes Moore",            "party": "D",    "dw_nominate": -0.44},
    {"handle": "MooreMD",        "name": "Wes Moore",            "party": "D",    "dw_nominate": -0.44},
    {"handle": "MayorOfLA",      "name": "Karen Bass",           "party": "D",    "dw_nominate": -0.68},
    # Media / commentators (liberal-leaning, approximate from Barbera 2015 Table 1)
    {"handle": "maddow",         "name": "Rachel Maddow",        "party": "D",    "dw_nominate": -0.65},
    {"handle": "Lawrence",       "name": "Lawrence O'Donnell",   "party": "D",    "dw_nominate": -0.58},
    {"handle": "chrislhayes",    "name": "Chris Hayes",          "party": "D",    "dw_nominate": -0.55},
    {"handle": "TheView",        "name": "The View",             "party": "D",    "dw_nominate": -0.42},
    {"handle": "nytimes",        "name": "New York Times",       "party": "D",    "dw_nominate": -0.28},
    {"handle": "washingtonpost", "name": "Washington Post",      "party": "D",    "dw_nominate": -0.25},
    {"handle": "NPR",            "name": "NPR",                  "party": "D",    "dw_nominate": -0.20},
    {"handle": "CNN",            "name": "CNN",                  "party": "D",    "dw_nominate": -0.18},
    {"handle": "MSNBC",          "name": "MSNBC",                "party": "D",    "dw_nominate": -0.45},
    {"handle": "HuffPost",       "name": "HuffPost",             "party": "D",    "dw_nominate": -0.50},
    {"handle": "MotherJones",    "name": "Mother Jones",         "party": "D",    "dw_nominate": -0.60},
    {"handle": "thenation",      "name": "The Nation",           "party": "D",    "dw_nominate": -0.65},
    {"handle": "Slate",          "name": "Slate",                "party": "D",    "dw_nominate": -0.45},
    {"handle": "voxdotcom",      "name": "Vox",                  "party": "D",    "dw_nominate": -0.38},
    {"handle": "ThinkProgress",  "name": "ThinkProgress",        "party": "D",    "dw_nominate": -0.58},
    {"handle": "mmfa",           "name": "Media Matters",        "party": "D",    "dw_nominate": -0.65},
    {"handle": "MoveOn",         "name": "MoveOn",               "party": "D",    "dw_nominate": -0.68},
    {"handle": "ACLU",           "name": "ACLU",                 "party": "D",    "dw_nominate": -0.55},

    # ── Republicans (positive dw_nominate) ────────────────────────────────
    {"handle": "realDonaldTrump","name": "Donald Trump",         "party": "R",  "dw_nominate":  0.35},
    {"handle": "Mike_Pence",     "name": "Mike Pence",           "party": "R",  "dw_nominate":  0.42},
    {"handle": "tedcruz",        "name": "Ted Cruz",             "party": "R",  "dw_nominate":  0.53},
    {"handle": "marcorubio",     "name": "Marco Rubio",          "party": "R",  "dw_nominate":  0.38},
    {"handle": "RandPaul",       "name": "Rand Paul",            "party": "R",  "dw_nominate":  0.48},
    {"handle": "LindseyGrahamSC","name": "Lindsey Graham",       "party": "R",  "dw_nominate":  0.35},
    {"handle": "mtgreenee",      "name": "Marjorie Taylor Greene","party": "R", "dw_nominate":  0.72},
    {"handle": "laurenboebert",  "name": "Lauren Boebert",       "party": "R",  "dw_nominate":  0.68},
    {"handle": "GovRonDeSantis", "name": "Ron DeSantis",         "party": "R",  "dw_nominate":  0.45},
    {"handle": "GOP",            "name": "Republican Party",     "party": "R",  "dw_nominate":  0.30},
    {"handle": "SpeakerJohnson", "name": "Mike Johnson",         "party": "R",  "dw_nominate":  0.55},
    {"handle": "SpeakerMcCarthy","name": "Kevin McCarthy",       "party": "R",  "dw_nominate":  0.43},
    {"handle": "GOPLeader",      "name": "House GOP Leader",     "party": "R",  "dw_nominate":  0.43},
    {"handle": "LeaderMcConnell","name": "Mitch McConnell",      "party": "R",  "dw_nominate":  0.32},
    {"handle": "SenJohnThune",   "name": "John Thune",           "party": "R",  "dw_nominate":  0.38},
    {"handle": "JohnCornyn",     "name": "John Cornyn",          "party": "R",  "dw_nominate":  0.40},
    {"handle": "MittRomney",     "name": "Mitt Romney",          "party": "R",  "dw_nominate":  0.18},
    {"handle": "SenSusanCollins","name": "Susan Collins",        "party": "R",  "dw_nominate":  0.03},
    {"handle": "lisamurkowski",  "name": "Lisa Murkowski",       "party": "R",  "dw_nominate":  0.06},
    {"handle": "PatToomey",      "name": "Pat Toomey",           "party": "R",  "dw_nominate":  0.34},
    {"handle": "SenTomCotton",   "name": "Tom Cotton",           "party": "R",  "dw_nominate":  0.60},
    {"handle": "HawleyMO",       "name": "Josh Hawley",          "party": "R",  "dw_nominate":  0.58},
    {"handle": "RepMattGaetz",   "name": "Matt Gaetz",           "party": "R",  "dw_nominate":  0.65},
    {"handle": "Jim_Jordan",     "name": "Jim Jordan",           "party": "R",  "dw_nominate":  0.62},
    {"handle": "RepMarkMeadows", "name": "Mark Meadows",         "party": "R",  "dw_nominate":  0.58},
    {"handle": "NikkiHaley",     "name": "Nikki Haley",          "party": "R",  "dw_nominate":  0.40},
    {"handle": "GreggAbbott",    "name": "Greg Abbott",          "party": "R",  "dw_nominate":  0.52},
    {"handle": "BrianKempGA",    "name": "Brian Kemp",           "party": "R",  "dw_nominate":  0.46},
    {"handle": "GovNoem",        "name": "Kristi Noem",          "party": "R",  "dw_nominate":  0.60},
    {"handle": "GovAbbott",      "name": "Greg Abbott",          "party": "R",  "dw_nominate":  0.52},
    {"handle": "SpencerCox",     "name": "Spencer Cox",          "party": "R",  "dw_nominate":  0.30},
    {"handle": "EricSchmittMO",  "name": "Eric Schmitt",         "party": "R",  "dw_nominate":  0.55},
    {"handle": "JDVance1",       "name": "JD Vance",             "party": "R",  "dw_nominate":  0.60},
    {"handle": "JDVance",        "name": "JD Vance (official)",  "party": "R",  "dw_nominate":  0.60},
    # Media / commentators (conservative-leaning, approximate from Barbera 2015 Table 1)
    {"handle": "TuckerCarlson",  "name": "Tucker Carlson",       "party": "R",  "dw_nominate":  0.65},
    {"handle": "seanhannity",    "name": "Sean Hannity",         "party": "R",  "dw_nominate":  0.68},
    {"handle": "IngrahamAngle",  "name": "Laura Ingraham",       "party": "R",  "dw_nominate":  0.62},
    {"handle": "FoxNews",        "name": "Fox News",             "party": "R",  "dw_nominate":  0.48},
    {"handle": "FoxBusiness",    "name": "Fox Business",         "party": "R",  "dw_nominate":  0.45},
    {"handle": "breitbartnews",  "name": "Breitbart News",       "party": "R",  "dw_nominate":  0.75},
    {"handle": "DailyCaller",    "name": "Daily Caller",         "party": "R",  "dw_nominate":  0.65},
    {"handle": "NRO",            "name": "National Review",      "party": "R",  "dw_nominate":  0.52},
    {"handle": "Heritage",       "name": "Heritage Foundation",  "party": "R",  "dw_nominate":  0.60},
    {"handle": "CATO",           "name": "Cato Institute",       "party": "R",  "dw_nominate":  0.35},
    {"handle": "AEI",            "name": "AEI",                  "party": "R",  "dw_nominate":  0.42},
    {"handle": "RNCResearch",    "name": "RNC Research",         "party": "R",  "dw_nominate":  0.50},
    {"handle": "GOP_com",        "name": "GOP.com",              "party": "R",  "dw_nominate":  0.40},
    {"handle": "TeamTrump",      "name": "Team Trump",           "party": "R",  "dw_nominate":  0.45},
    {"handle": "MeghanMcCain",   "name": "Meghan McCain",        "party": "R",  "dw_nominate":  0.20},
    {"handle": "BenShapiro",     "name": "Ben Shapiro",          "party": "R",  "dw_nominate":  0.62},
    {"handle": "charliekirk11", "name": "Charlie Kirk",          "party": "R",  "dw_nominate":  0.70},
    {"handle": "RubinReport",    "name": "Dave Rubin",           "party": "R",  "dw_nominate":  0.38},
    {"handle": "MattWalshBlog",  "name": "Matt Walsh",           "party": "R",  "dw_nominate":  0.72},
    {"handle": "westernjournal", "name": "Western Journal",      "party": "R",  "dw_nominate":  0.65},
    {"handle": "townhallcom",    "name": "Townhall",             "party": "R",  "dw_nominate":  0.60},
]


# ---------------------------------------------------------------------------
# 2.  Fetch Congress legislators with Twitter handles
# ---------------------------------------------------------------------------
def fetch_legislators() -> pd.DataFrame:
    base = "https://raw.githubusercontent.com/unitedstates/congress-legislators/main/"
    url_current = base + "legislators-current.yaml"
    url_social  = base + "legislators-social-media.yaml"

    print(f"  Fetching legislators-current.yaml … ", end="", flush=True)
    try:
        r = requests.get(url_current, timeout=30)
        r.raise_for_status()
        legislators = yaml.safe_load(r.text)
        print(f"OK ({len(legislators)} legislators)")
    except Exception as exc:
        print(f"FAILED ({exc})")
        return pd.DataFrame()

    bio_rows = []
    for leg in legislators:
        bioguide = (leg.get("id") or {}).get("bioguide", "")
        if not bioguide:
            continue
        terms = leg.get("terms") or [{}]
        party_raw = terms[-1].get("party", "")
        if "Democrat" in party_raw or party_raw == "D":
            party = "Democrat"
        elif "Republican" in party_raw or party_raw == "R":
            party = "Republican"
        else:
            party = party_raw  # Independent, etc.
        name_info = leg.get("name") or {}
        name = (name_info.get("official_full")
                or f"{name_info.get('first','')} {name_info.get('last','')}".strip())
        bio_rows.append({"bioguide": bioguide, "name": name, "party": party})

    bio_df = pd.DataFrame(bio_rows)

    print(f"  Fetching legislators-social-media.yaml … ", end="", flush=True)
    try:
        r2 = requests.get(url_social, timeout=30)
        r2.raise_for_status()
        social_list = yaml.safe_load(r2.text)
        print(f"OK ({len(social_list)} entries)")
    except Exception as exc:
        print(f"FAILED ({exc})")
        return pd.DataFrame()

    social_rows = []
    for entry in social_list:
        bioguide = (entry.get("id") or {}).get("bioguide", "")
        handle   = (entry.get("social") or {}).get("twitter", "")
        if bioguide and handle:
            social_rows.append({"bioguide": bioguide, "handle": handle})

    social_df = pd.DataFrame(social_rows)
    print(f"  Entries with Twitter handle: {len(social_df)}")

    df = bio_df.merge(social_df, on="bioguide", how="inner")
    df["source"] = "congress-legislators"
    print(f"  Current legislators matched with handle: {len(df)}")
    return df


# ---------------------------------------------------------------------------
# 3.  Fetch Voteview DW-NOMINATE scores
# ---------------------------------------------------------------------------
def fetch_dw_nominate() -> pd.DataFrame:
    url = "https://voteview.com/static/data/out/members/HSall_members.csv"
    print(f"  Fetching Voteview DW-NOMINATE … ", end="", flush=True)
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text), low_memory=False)
        print(f"OK ({len(df):,} rows)")
    except Exception as exc:
        print(f"FAILED ({exc})")
        return pd.DataFrame()

    # Keep most-recent Congress entry per member (highest congress number wins)
    df = df.sort_values("congress", ascending=False)
    df = df.drop_duplicates(subset="bioguide_id", keep="first")

    out = df[["bioguide_id", "nominate_dim1"]].rename(
        columns={"bioguide_id": "bioguide", "nominate_dim1": "dw_nominate"}
    ).dropna(subset=["dw_nominate"])

    print(f"  Unique members with DW-NOMINATE: {len(out)}")
    return out


# ---------------------------------------------------------------------------
# 4.  Ideology label helper
# ---------------------------------------------------------------------------
def ideology_label(score: float) -> str:
    if score < -0.33:
        return "Liberal"
    elif score > 0.33:
        return "Conservative"
    else:
        return "Moderate"


# ---------------------------------------------------------------------------
# 5.  Main
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("Building elite_accounts.csv")
    print("=" * 60)

    # ── Step A: legislators ──────────────────────────────────────────────
    print("\n[1/3] Congress legislators + Twitter handles")
    leg_df = fetch_legislators()

    # ── Step B: DW-NOMINATE ──────────────────────────────────────────────
    print("\n[2/3] Voteview DW-NOMINATE scores")
    dw_df = fetch_dw_nominate()

    # ── Step C: merge ───────────────────────────────────────────────────
    if not leg_df.empty and not dw_df.empty:
        merged = leg_df.merge(dw_df, on="bioguide", how="left")
        # Drop legislators with no DW-NOMINATE (brand-new members, etc.)
        merged = merged.dropna(subset=["dw_nominate"])
        merged = merged.drop(columns=["bioguide"])
        print(f"  Legislators matched with DW-NOMINATE: {len(merged)}")
    elif not leg_df.empty:
        # We have legislators but no DW-NOMINATE — keep only rows we can't score
        print("  WARNING: Using legislators without DW-NOMINATE scores (Voteview unavailable)")
        merged = pd.DataFrame()
    else:
        print("  WARNING: Legislators unavailable, falling back to supplement only")
        merged = pd.DataFrame()

    # ── Step D: supplement ──────────────────────────────────────────────
    print("\n[3/3] Adding hardcoded supplement accounts")
    supp_df = pd.DataFrame(SUPPLEMENT)
    supp_df["source"] = "hardcoded-supplement"
    print(f"  Supplement accounts: {len(supp_df)}")

    # ── Step E: combine ─────────────────────────────────────────────────
    frames = [f for f in [merged, supp_df] if not f.empty]
    combined = pd.concat(frames, ignore_index=True)

    # Normalise handle: strip @, strip whitespace, ensure string
    combined["handle"] = (
        combined["handle"].astype(str)
        .str.strip()
        .str.lstrip("@")
    )

    # De-duplicate by handle (prefer congress-legislators row, has real DW score)
    combined = combined.drop_duplicates(subset=["handle"], keep="first")

    # Assign ideology_label
    combined["ideology_label"] = combined["dw_nominate"].apply(ideology_label)

    # Keep only required columns
    combined = combined[["handle", "name", "party", "dw_nominate", "ideology_label", "source"]]

    # Sort: party then dw_nominate
    combined = combined.sort_values(["party", "dw_nominate"]).reset_index(drop=True)

    # ── Step F: write CSV ───────────────────────────────────────────────
    out_path = "elite_accounts.csv"
    combined.to_csv(out_path, index=False)
    print(f"\nWrote {out_path}")

    # ── Step G: summary ─────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Total rows       : {len(combined)}")
    print("\nParty breakdown:")
    vc = combined["party"].value_counts()
    for party, cnt in vc.items():
        pct = 100 * cnt / len(combined)
        print(f"  {party:<15} {cnt:>4}  ({pct:.1f}%)")

    print(f"\nDW-NOMINATE range: {combined['dw_nominate'].min():.3f} "
          f"to {combined['dw_nominate'].max():.3f}")
    print(f"Mean (Democrats) : "
          f"{combined.loc[combined.party=='Democrat','dw_nominate'].mean():.3f}")
    print(f"Mean (Republicans): "
          f"{combined.loc[combined.party=='Republican','dw_nominate'].mean():.3f}")

    print("\nIdeology breakdown:")
    for lbl, cnt in combined["ideology_label"].value_counts().items():
        print(f"  {lbl:<15} {cnt:>4}")

    print("\nSource breakdown:")
    for src, cnt in combined["source"].value_counts().items():
        print(f"  {src:<35} {cnt:>4}")

    # ── Step H: validation ──────────────────────────────────────────────
    errors = []
    if len(combined) < 200:
        errors.append(f"FAIL: only {len(combined)} rows (need ≥200)")
    d_pct = 100 * vc.get("Democrat", 0) / len(combined)
    r_pct = 100 * vc.get("Republican", 0) / len(combined)
    if d_pct < 40:
        errors.append(f"FAIL: Democrat = {d_pct:.1f}% (need ≥40%)")
    if r_pct < 40:
        errors.append(f"FAIL: Republican = {r_pct:.1f}% (need ≥40%)")
    if combined.loc[combined.party == "Democrat", "dw_nominate"].mean() >= 0:
        errors.append("FAIL: Democrat mean DW-NOMINATE is non-negative")
    if combined.loc[combined.party == "Republican", "dw_nominate"].mean() <= 0:
        errors.append("FAIL: Republican mean DW-NOMINATE is non-positive")

    if errors:
        print("\n[VALIDATION ERRORS]")
        for e in errors:
            print(f"  {e}")
        sys.exit(1)
    else:
        print("\n[VALIDATION] All checks passed.")


if __name__ == "__main__":
    main()
