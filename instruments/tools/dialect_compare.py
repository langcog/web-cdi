"""Compare two dialect packages of the same form item by item.

The Serbian forms come in an Ekavian and an Ijekavian version with the same structure.
extract_serbian.py already requires the two to have the same item types and categories
in the same order; this lines them up by position and classifies each pair:

  identical   same text
  reflex      differs only by the yat reflex: an Ijekavian "ije"/"je" (or "io" in dio)
              where Ekavian has "e" (mleko/mlijeko, dete/dijete, gde/gdje)
  lexical     anything else: a different word (šargarepa/mrkva), an added or dropped
              variant, punctuation or wording

Lexical pairs are what a reviewer reads. The paper (Anđelković et al. 2017) counts 23
items that differ in CDI I and 35 in CDI II at that level. An unexplained lexical pair
can also mean an extraction error in one of the two packages.

Writes qa/dialect_compare.csv in the second package.

Usage: python dialect_compare.py Serbian_Ekavian_WG Serbian_Ijekavian_WG
"""

import csv
import itertools
import re
import sys
import unicodedata

import sources

TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def tokens(text):
    return TOKEN.findall(unicodedata.normalize("NFC", text))


def ekavian_forms(word):
    """Every spelling reachable by turning some yat reflexes of an Ijekavian word into "e"."""
    spots = [(m.start(), m.end()) for m in re.finditer(r"ije|je|io(?=$)", word, re.IGNORECASE)]
    out = {word}
    for n in range(1, len(spots) + 1):
        for chosen in itertools.combinations(spots, n):
            s, last = "", 0
            for a, b in chosen:
                rep = "eo" if word[a:b].lower() == "io" else "e"
                if word[a].isupper():
                    rep = rep.capitalize()
                s += word[last:a] + rep
                last = b
            out.add(s + word[last:])
    return out


def classify(ek, ij):
    if ek == ij:
        return "identical", ""
    a, b = tokens(ek), tokens(ij)
    if len(a) == len(b) and all(x == y or x in ekavian_forms(y) for x, y in zip(a, b)):
        return "reflex", " ".join(f"{x}/{y}" for x, y in zip(a, b) if x != y)
    return "lexical", ""


def read(package):
    with open(sources.PACKAGES / package / "items.csv", encoding="utf8") as f:
        return list(csv.DictReader(f))


def main(first, second):
    a, b = read(first), read(second)
    if len(a) != len(b):
        sys.exit(f"{first} has {len(a)} items, {second} has {len(b)}")
    out, counts = [], {}
    for x, y in zip(a, b):
        if (x["item_type"], x["category"]) != (y["item_type"], y["category"]):
            sys.exit(f"{x['itemID']}: {x['category']} vs {y['category']}: packages are not aligned")
        cls, detail = classify(x["definition"], y["definition"])
        counts[(cls, x["item_type"] == "word")] = counts.get((cls, x["item_type"] == "word"), 0) + 1
        out.append({"itemID": x["itemID"], "item": x["item"], "item_type": x["item_type"],
                    "category": x["category"], "class": cls,
                    first: x["definition"], second: y["definition"], "reflex_pairs": detail,
                    f"source_ref_{first}": x["source_ref"], f"source_ref_{second}": y["source_ref"]})
    qa = sources.PACKAGES / second / "qa"
    qa.mkdir(exist_ok=True)
    with open(qa / "dialect_compare.csv", "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"{first} vs {second}: {len(out)} items -> {qa / 'dialect_compare.csv'}")
    for cls in ("identical", "reflex", "lexical"):
        print(f"   {cls:10s} words {counts.get((cls, True), 0):4d}   other items {counts.get((cls, False), 0):4d}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
