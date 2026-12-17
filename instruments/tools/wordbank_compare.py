"""Compare a package's vocabulary with Wordbank, word by word (pipeline step 3).

    tools/wordbank_compare.py Turkish_WG [Turkish_WS ...]

Downloads the Wordbank items for the package's language and form with R
(wordbankr), caches them in instruments/.cache/wordbank/, and writes
packages/<Pkg>/qa/wordbank_compare.csv, one row per word on either side:

    exact               same word, same category
    disambiguation      same word once Wordbank's "(...)" note is dropped,
                        e.g. "At (animal)"
    category_differs    same word, different category
    package_only        in items.csv, not in Wordbank
    wordbank_only       in Wordbank, not in items.csv

Wordbank's item_id, english_gloss and uni_lemma are copied into each matched
row so the reviewer can fill the gloss and uni_lemma columns from them. Nothing
in items.csv is changed.

Downloading needs a Redivis API token in REDIVIS_API_TOKEN: in ~/.Renviron,
or exported in the shell. R doesn't read the repo's .env.
"""
import csv
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "wordbank"

R_FETCH = """
args <- commandArgs(trailingOnly = TRUE)
d <- wordbankr::get_item_data(language = args[1], form = args[2])
write.csv(d, args[3], row.names = FALSE, fileEncoding = "UTF-8")
"""


def fetch(language, form):
    out = CACHE / f"{language}_{form}.csv"
    if not out.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["Rscript", "-e", R_FETCH, language, form, str(out)],
                           capture_output=True, text=True)
        if r.returncode or not out.exists():
            raise SystemExit(f"Wordbank download failed for {language} {form}:\n{r.stderr[-800:]}")
    with open(out, encoding="utf8") as f:
        return [row for row in csv.DictReader(f) if row["item_kind"] == "word"]


def fold(s, language):
    s = unicodedata.normalize("NFKC", s).strip()
    s = re.sub(r"[“”\"']", "", s)
    if language == "Turkish":  # dotted/dotless I casing
        s = s.replace("I", "ı").replace("İ", "i")
    return re.sub(r"\s+", " ", s.casefold())


def strip_note(s):
    return re.sub(r"\s*\([^)]*\)\s*$", "", s).strip()


def compare(pkg):
    pdir = ROOT / "packages" / pkg
    ins = yaml.safe_load(open(pdir / "manifest.yaml", encoding="utf8"))["instrument"]
    lang, form = ins["language"], ins["form"]
    wb = fetch(lang, form)
    with open(pdir / "items.csv", encoding="utf8") as f:
        ours = [r for r in csv.DictReader(f) if r["item_type"] == "word"]

    by_exact, by_note = {}, {}
    for w in wb:
        by_exact.setdefault(fold(w["item_definition"], lang), []).append(w)
        by_note.setdefault(fold(strip_note(w["item_definition"]), lang), []).append(w)

    used, rows = set(), []

    def take(cands, cat):
        free = [w for w in cands if w["item_id"] not in used]
        same = [w for w in free if w["category"] == cat]
        return (same or free or [None])[0]

    for r in ours:
        key = fold(r["definition"], lang)
        w = take(by_exact.get(key, []), r["category"])
        status = "exact"
        if w is None:
            w = take(by_note.get(fold(strip_note(r["definition"]), lang), []), r["category"])
            status = "disambiguation"
        if w is None:
            rows.append(dict(status="package_only", itemID=r["itemID"], definition=r["definition"],
                             category=r["category"]))
            continue
        used.add(w["item_id"])
        if w["category"] != r["category"]:
            status = "category_differs"
        rows.append(dict(status=status, itemID=r["itemID"], definition=r["definition"],
                         category=r["category"], wordbank_item_id=w["item_id"],
                         wordbank_definition=w["item_definition"], wordbank_category=w["category"],
                         english_gloss=w["english_gloss"], uni_lemma=w["uni_lemma"]))
    for w in wb:
        if w["item_id"] not in used:
            rows.append(dict(status="wordbank_only", wordbank_item_id=w["item_id"],
                             wordbank_definition=w["item_definition"], wordbank_category=w["category"],
                             english_gloss=w["english_gloss"], uni_lemma=w["uni_lemma"]))

    cols = ["status", "itemID", "definition", "category", "wordbank_item_id", "wordbank_definition",
            "wordbank_category", "english_gloss", "uni_lemma"]
    (pdir / "qa").mkdir(exist_ok=True)
    with open(pdir / "qa" / "wordbank_compare.csv", "w", encoding="utf8", newline="") as f:
        wr = csv.DictWriter(f, cols)
        wr.writeheader()
        wr.writerows(rows)
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(f"{pkg}: {len(ours)} words here, {len(wb)} in Wordbank ({lang} {form}): {counts}")


if __name__ == "__main__":
    for p in sys.argv[1:] or sys.exit(__doc__):
        compare(p)
