"""Build firm-name alias map for fuzzy matching against DIME 'employer' field.

xlsx uses short names (e.g., 'Latham', 'Kirkland'). DIME employer field uses
formal names entered by donors (e.g., 'latham & watkins', 'kirkland & ellis llp').
We need a list of normalized substrings to match.
"""
import json
import re

# Manual map: short xlsx name -> list of normalized substrings to look for in DIME employer field.
# All values are lowercase, punctuation-free; matching uses substring containment after normalization.
FIRM_ALIASES = {
    "Kirkland":               ["kirkland ellis", "kirkland and ellis"],
    "Latham":                 ["latham watkins", "latham and watkins"],
    "DLA Piper (verein)":     ["dla piper"],
    "Skadden":                ["skadden arps", "skadden slate"],
    "Gibson Dunn":            ["gibson dunn", "gibson dunn crutcher"],
    "Sidley":                 ["sidley austin"],
    "Ropes & Gray":           ["ropes gray", "ropes and gray"],
    "Baker McKenzie (verein)":["baker mckenzie", "baker and mckenzie"],
    "White & Case":           ["white case", "white and case"],
    "Morgan Lewis":           ["morgan lewis"],
    "Jones Day":              ["jones day"],
    "Greenberg Traurig":      ["greenberg traurig"],
    "Hogan Lovells":          ["hogan lovells", "hogan and hartson"],
    "Morrison Foerster":      ["morrison foerster", "morrison and foerster"],
    "Paul Weiss":             ["paul weiss", "paul, weiss, rifkind"],
    "Mayer Brown":            ["mayer brown"],
    "WilmerHale":             ["wilmer hale", "wilmerhale", "wilmer cutler"],
    "Akin Gump":              ["akin gump"],
    "Quinn Emanuel":          ["quinn emanuel"],
    "Norton Rose Fulbright":  ["norton rose fulbright", "norton rose"],
    "Cleary Gottlieb":        ["cleary gottlieb"],
    "Davis Polk":             ["davis polk"],
    "Sullivan Cromwell":      ["sullivan cromwell", "sullivan and cromwell"],
    "Cravath":                ["cravath swaine", "cravath, swaine"],
    "Simpson Thacher":        ["simpson thacher"],
    "Weil":                   ["weil gotshal", "weil, gotshal"],
    "Cleary":                 ["cleary gottlieb"],
    "Wachtell":               ["wachtell lipton"],
    "Sullivan & Cromwell":    ["sullivan cromwell", "sullivan and cromwell"],
    "Debevoise":              ["debevoise plimpton", "debevoise and plimpton"],
    "Gibson, Dunn & Crutcher":["gibson dunn"],
    "Cooley":                 ["cooley llp", "cooley godward"],
    "Wilson Sonsini":         ["wilson sonsini"],
    "Fenwick":                ["fenwick west"],
    "Goodwin":                ["goodwin procter"],
    "Proskauer":              ["proskauer rose"],
    "King & Spalding":        ["king spalding", "king and spalding"],
    "Reed Smith":             ["reed smith"],
    "K&L Gates":              ["k&l gates", "kirkpatrick lockhart"],
    "Holland & Knight":       ["holland knight", "holland and knight"],
    "Perkins Coie":           ["perkins coie"],
    "Eversheds Sutherland":   ["eversheds sutherland", "sutherland asbill"],
    "Squire Patton Boggs":    ["squire patton boggs", "squire sanders", "patton boggs"],
    "Winston & Strawn":       ["winston strawn", "winston and strawn"],
    "Kasowitz":               ["kasowitz benson"],
    "Dechert":                ["dechert llp"],
    "Linklaters":             ["linklaters"],
    "Allen & Overy":          ["allen overy", "allen and overy"],
    "Freshfields":            ["freshfields"],
    "Clifford Chance":        ["clifford chance"],
    "Arnold & Porter":        ["arnold porter", "arnold and porter"],
    "Troutman Pepper":        ["troutman pepper", "troutman sanders", "pepper hamilton"],
    "Fried Frank":            ["fried frank", "fried, frank"],
    "McGuireWoods":           ["mcguirewoods", "mcguire woods"],
    "O'Melveny":              ["omelveny myers", "o'melveny", "o melveny"],
    "Faegre Drinker":         ["faegre drinker", "faegre baker", "drinker biddle"],
    "Baker & Hostetler":      ["baker hostetler", "baker and hostetler"],
    "Vinson & Elkins":        ["vinson elkins", "vinson and elkins"],
    "Polsinelli":             ["polsinelli"],
    "Nelson Mullins":         ["nelson mullins"],
}


def normalize_employer(s):
    """Lowercase, strip punctuation, collapse whitespace."""
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


if __name__ == "__main__":
    with open("data/firm_aliases.json", "w") as f:
        json.dump(FIRM_ALIASES, f, indent=2)
    print(f"Wrote {len(FIRM_ALIASES)} firm alias entries.")
    inv = {}
    for short, aliases in FIRM_ALIASES.items():
        for a in aliases:
            inv.setdefault(a, []).append(short)
    with open("data/firm_aliases_inverted.json", "w") as f:
        json.dump(inv, f, indent=2)
    print(f"Wrote {len(inv)} alias variants.")
