"""Extract the Serbian CDI I (WG) and CDI II (WS) forms, Ekavian and Ijekavian, into packages.

Deterministic: every item comes from the PDF's text layer by fixed rules and keeps its
location (page, and column/row or question number) in items.csv's source_ref.

- The four PDFs have no printed per-category counts, and their answer boxes are drawn
  differently (rectangles in some, private-use font glyphs in others). Boxes of either kind
  are collected per region and clustered into answer columns; their x positions set the
  item columns, and their y positions anchor each entry. A wrapped line ("rezanci,
  makaroni,⏎špageti", or a verb's second line of forms) belongs to the box row nearest it.
- Every word in a region must land in an entry or be a known header/footnote line; anything
  left over stops the script.
- The two dialects share one section table (markers are regexes that match both spellings).
  Section and category sizes must be identical across dialects, and per-category vocabulary
  counts must equal Table 2/3 of Anđelković et al. (2017).
- Ijekavian items take the item name (export column header) of the Ekavian item in the same
  position, so data from both dialects line up. Names are the Ekavian word in ASCII.

Usage: python extract_serbian.py Serbian_Ekavian_WG Serbian_Ijekavian_WG
"""

import collections
import csv
import json
import re
import sys
import unicodedata

import pdfplumber
import yaml

import sources

COLUMNS = ["itemID", "item", "item_type", "category", "choices", "definition", "gloss",
           "uni_lemma", "scoring_category", "source_ref", "corrected_from", "note"]

RUNNING = re.compile(r"^(D\. An(dj|đ)elkovi(c|ć) i sar\.|Srpski CDI \d, Maj 2015\. \d+|\[Type text\].*)$")
NUMBERED = re.compile(r"^(\d{1,2})\.\s+(.*)$")
LETTERED = re.compile(r"^([A-G])\.\s+(.*)$")
VOCAB_HEAD = re.compile(r"^(\d{1,2})\.\s+([A-ZČĆŽŠĐ][A-ZČĆŽŠĐ ,()a-zčćžšđ]+)$")
LEGEND = re.compile(r"^\*R\s?=\s?Razumi?j?e")
COL_HEADER = re.compile(r"^(\*?R(iK)?|\*?RiK)(\s+\*?R(iK)?)*$")
# answer labels printed beside questions (and at the end of intro lines)
LABELS = re.compile(r"\s*\b(DA\s+NE|NE\s+PONEKAD\s+ČESTO|NIKADA\s+PONEKAD\s+ČESTO|JOŠ\s+NE\s*PONEKAD\s*ČESTO)\s*$")

NO_YES, NSO, NYSO = "no; yes", "never; sometimes; often", "not yet; sometimes; often"
NSO_NE = "no; sometimes; often"  # printed NE / PONEKAD / ČESTO (WG gestures); WS prints JOŠ NE

# vocabulary categories by their printed number (names differ between the dialects)
CATEGORIES = {
    "WG": {1: "sounds", 2: "animals", 3: "vehicles", 4: "toys", 5: "food_drink", 6: "clothing",
           7: "body_parts", 8: "furniture_rooms", 9: "household", 10: "outside", 11: "people",
           12: "games_routines", 13: "action_words", 14: "descriptive_words", 15: "locations",
           16: "time_words", 17: "quantifiers", 18: "pronouns", 19: "question_words",
           20: "prepositions"},
    "WS": {1: "sounds", 2: "animals", 3: "vehicles", 4: "toys", 5: "food_drink", 6: "clothing",
           7: "body_parts", 8: "household", 9: "furniture_rooms", 10: "outside", 11: "places",
           12: "people", 13: "games_routines", 14: "action_words", 15: "descriptive_words",
           16: "locations", 17: "time_words", 18: "quantifiers", 19: "question_words",
           20: "connecting_words"},
}

# Anđelković et al. (2017), Table 2 (CDI I) and Table 3 (CDI II); Table 2 row 18 splits as
# its footnote 5 says (locations 9, prepositions 12)
PAPER_COUNTS = {
    "WG": {"sounds": 14, "animals": 36, "vehicles": 9, "toys": 13, "food_drink": 49,
           "clothing": 21, "body_parts": 22, "furniture_rooms": 24, "household": 42,
           "outside": 32, "people": 20, "games_routines": 23, "action_words": 69,
           "time_words": 12, "descriptive_words": 45, "pronouns": 14, "question_words": 7,
           "locations": 9, "prepositions": 12, "quantifiers": 10},
    # Table 3; row 19 splits as its footnote 7 says (locations 13; the 23 prepositions are
    # in part II), and pronouns and helping verbs are also in part II (footnotes 6, 8)
    "WS": {"sounds": 14, "animals": 46, "vehicles": 16, "toys": 22, "food_drink": 82,
           "clothing": 31, "body_parts": 28, "household": 56, "furniture_rooms": 32,
           "outside": 37, "places": 26, "people": 34, "games_routines": 30, "action_words": 130,
           "descriptive_words": 73, "time_words": 22, "question_words": 12, "locations": 13,
           "quantifiers": 18, "connecting_words": 10},
}

# kind: questions (numbered, one answer per item), grid (phrases in box columns),
# vocabulary (categories in box columns), single (one question), textbox, skip
SECTIONS = {
    "WG": [
        (1, r"^PRVI DIO|^PRVI DEO", [
            dict(kind="questions", type="first_signs", cat="first_signs", choices=NO_YES,
                 pages=(2, 2), start=r"^A\. PRVI ZNACI", end=r"^B\. IZRAZI"),
            dict(kind="grid", type="phrases", cat="phrases", choices="understands", k=1,
                 pages=(2, 2), start=r"^B\. IZRAZI", end=r"^C\. RANI", widget="checkbox"),
            dict(kind="questions", type="starting_to_talk", cat="starting_to_talk", choices=NSO,
                 scoring=["imitation", "label"], pages=(2, 2), start=r"^C\. RANI", end=None),
            dict(kind="vocabulary", type="word", choices="understands; produces", k=2,
                 pages=(3, 10), start=r"^D\. D", widget="modified_checkbox",
                 # extra marker lines that open a region inside a category
                 subheads=r"^(KOMUNIKACIJSKI IZRAZI|IGRE|JOŠ GLAGOLA|PRIMJ?ER SITUACIJE|U dolj?e ponuđenoj)",
                 # instruction lines that end inside a box region (category 20's phrases)
                 intro_tail=r"\(\*R\) ili razumi?j?e i kaže \(\*RiK\) pr|^primj?erima[.?]$",
                 # headings above the grammar categories, kept as section text
                 group_heads=r"^GRAMATIČKE R(IJ)?EČI$"),
        ]),
        (2, r"^DRUGI DIO|^DRUGI DEO", [
            dict(kind="questions", type="gestures", cat="gestures_first", scoring="gestures_first",
                 choices=NSO_NE, pages=(11, 11), start=r"^A\. PRVI KOMUNIKACIJSKI", end=r"^B\. POJAVA"),
            dict(kind="questions", type="gestures", cat="gestures_word", scoring="gestures_word",
                 choices=NSO_NE, pages=(11, 11), start=r"^B\. POJAVA", end=r"^C\. IGRE"),
            dict(kind="questions", type="gestures", cat="gestures_games", scoring="gestures_games",
                 choices=NO_YES, pages=(11, 11), start=r"^C\. IGRE", end=None),
            dict(kind="questions", type="gestures", cat="gestures_objects", scoring="gestures_objects",
                 choices=NO_YES, pages=(12, 12), start=r"^D\. AKTIVNOSTI", end=r"^E\. PRAVI"),
            dict(kind="questions", type="gestures", cat="gestures_parent", scoring="gestures_parent",
                 choices=NO_YES, pages=(12, 12), start=r"^E\. PRAVI", end=r"^F\. IMITACIJA"),
            dict(kind="questions", type="gestures", cat="gestures_adult", scoring="gestures_adult",
                 choices=NO_YES, pages=(12, 13), start=r"^F\. IMITACIJA", end=r"^G\. ZAMI"),
            dict(kind="single", type="gestures", cat="gestures_substitution",
                 scoring="gestures_substitution", choices=NO_YES, pages=(13, 13),
                 start=r"^G\. ZAMI", end=r"^Ako ste na prethodno"),
            dict(kind="textbox", type="gestures_examples", cat="gestures_examples",
                 pages=(13, 13), start=r"^Ako ste na prethodno", end=r"^OSTALE NAPOMENE"),
            dict(kind="textbox", type="other_examples", cat="other_examples",
                 pages=(13, 13), start=r"^OSTALE NAPOMENE", end=None),
        ]),
    ],
    "WS": [
        (1, r"^PRVI D(E|I)O$", [
            dict(kind="vocabulary", type="word", choices="produces", k=1, pages=(2, 10),
                 start=r"^A\. D", widget="checkbox",
                 subheads=r"^(KOMUNIKACIJSKI IZRAZI|IGRE$|JOŠ GLAGOLA|PRIMJ?ER SITUACIJE)",
                 intro_tail=r"^\b$", group_heads=r"^\b$"),
            dict(kind="rows", type="usage", cat="how_use_words", choices=NYSO, k=3,
                 pages=(11, 11), start=r"^B\. KAKO", end=r"^DRUGI D"),
        ]),
        (2, r"^DRUGI D(E|I)O$", [
            dict(kind="rows", type="ending", cat="word_endings", choices=NYSO, k=3,
                 pages=(11, 11), start=r"^1\. KRAJEVI", end=r"^2\. MNOŽINA"),
            dict(kind="rows", type="plural", cat="plurals", choices=NYSO, k=3,
                 pages=(11, 11), start=r"^2\. MNOŽINA", end=r"^3\. Označite"),
            dict(kind="grid", type="plural_word", cat="plural_words", choices="produces", k=1,
                 pages=(11, 11), start=r"^3\. Označite", end=None, widget="checkbox"),
            dict(kind="choice", type="pronoun_usage", cat="pronoun_usage",
                 choices="(a); (b); (c); (d); (e); (f)", pages=(12, 12),
                 start=r"^3 ?\. ZAMJ?ENICE", end=r"^Da li Vaše d(ij)?ete koristi još ovakvih",
                 intro_end=r"koristi takve r(ij)?eči\?$"),
            dict(kind="grid", type="pronoun_word", cat="pronouns", choices="produces", k=1,
                 pages=(12, 12), start=r"^Da li Vaše d(ij)?ete koristi još ovakvih",
                 end=r"^Da li je Vaše d(ij)?ete počelo da koristi zamj?enice", widget="checkbox"),
            dict(kind="grid", type="pronoun_word", cat="pronoun_forms", choices="produces", k=1,
                 pages=(12, 12), start=r"^Da li je Vaše d(ij)?ete počelo da koristi zamj?enice",
                 end=r"^4\. PADEŽI", widget="checkbox"),
            dict(kind="rows", type="cases", cat="cases_unusual", choices=NYSO, k=3,
                 pages=(12, 12), start=r"^4\. PADEŽI", end=r"^Vremenom"),
            dict(kind="rows", type="cases", cat="cases", choices=NYSO, k=3,
                 pages=(12, 12), start=r"^Vremenom", end=None),
            dict(kind="rows", type="preposition_use", cat="preposition_use", choices=NYSO, k=3,
                 pages=(13, 13), start=r"^PR(IJ)?EDLOZI I OZNAKE", end=r"^JOŠ PR(IJ)?EDLOGA"),
            dict(kind="grid", type="preposition_word", cat="prepositions", choices="produces", k=1,
                 pages=(13, 13), start=r"^JOŠ PR(IJ)?EDLOGA", end=r"^5\. POMOĆNI", widget="checkbox"),
            dict(kind="grid", type="helping_verb", cat="helping_verbs", choices="produces", k=1,
                 pages=(13, 13), start=r"^5\. POMOĆNI", end=None, widget="checkbox",
                 split=r"^PRIMJ?ERI$"),
            dict(kind="rows", type="verb_form", cat="person", choices=NYSO, k=3,
                 pages=(14, 14), start=r"^6\. OSTALI", end=r"^6b\."),
            dict(kind="rows", type="verb_form", cat="past_future", choices=NYSO, k=3,
                 pages=(14, 14), start=r"^6b\.", end=r"^6c\."),
            dict(kind="rows", type="verb_form", cat="present", choices=NYSO, k=3,
                 pages=(14, 14), start=r"^6c\.", end=None),
            dict(kind="rows", type="overgeneralization", cat="overgeneralization", choices=NYSO, k=3,
                 pages=(15, 15), start=r"^7\. .*GREŠKOM", end=r"^Molimo Vas da se prisj?etite"),
            dict(kind="textbox", type="overgeneralization_examples", cat="overgeneralization_examples",
                 pages=(15, 15), start=r"^Molimo Vas da se prisj?etite", end=r"^8\. DUŽINA"),
            dict(kind="textbox", type="combination_examples", cat="combination_examples", n=3,
                 scoring=["combination_example1", "combination_example2", "combination_example3"],
                 pages=(15, 15), start=r"^8\. DUŽINA", end=None, titled=True),
            dict(kind="complexity", type="complexity", cat="complexity",
                 choices=lambda text: complexity_choices(text), pages=(16, 16),
                 start=r"^9\. SLOŽENOST", end=None),
            dict(kind="textbox", type="sentence_examples", cat="sentence_examples",
                 pages=(17, 17), start=r"^Ako možete", end=r"^OSTALE NAPOMENE"),
            dict(kind="textbox", type="other_examples", cat="other_examples",
                 pages=(17, 17), start=r"^OSTALE NAPOMENE", end=None),
        ]),
    ],
}

# pages that are deliberately not extracted (recorded in each manifest's decisions)
SKIPPED_PAGES = {"WG": {1: "cover", 14: "paper background questionnaire",
                        15: "pilot feedback questions", 16: "thank-you note"},
                 "WS": {1: "cover", 18: "paper background questionnaire",
                        19: "pilot feedback questions", 20: "thank-you note"}}


# ---------------------------------------------------------------- page geometry

def is_glyph(text):
    return all(0xF000 <= ord(ch) for ch in text)


def boxes(page):
    """Answer boxes as (x_center, y_center, x0, x1): private-use glyphs or small squares."""
    out = [((c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2, c["x0"], c["x1"])
           for c in page.chars if is_glyph(c["text"]) and c["text"] != ""]
    out += [((r["x0"] + r["x1"]) / 2, (r["top"] + r["bottom"]) / 2, r["x0"], r["x1"])
            for r in page.rects if 5 < r["width"] < 14 and 5 < r["height"] < 14]
    return out


def page_lines(page, pno):
    """Text lines (glyph boxes removed), each with its words, y centre and page."""
    # glyph boxes can touch the next word ("\uf06fmuu"): drop them before grouping words
    text_only = page.filter(lambda o: not (o.get("object_type") == "char" and is_glyph(o["text"])))
    words = text_only.extract_words(x_tolerance=2)
    rows = []
    for w in sorted(words, key=lambda w: ((w["top"] + w["bottom"]) / 2, w["x0"])):
        y = (w["top"] + w["bottom"]) / 2
        if rows and abs(rows[-1]["y"] - y) < 3:
            rows[-1]["w"].append(w)
        else:
            rows.append({"y": y, "w": [w], "page": pno})
    out = []
    for r in rows:
        r["w"].sort(key=lambda w: w["x0"])
        r["w"] = [dict(w, text=w["text"].replace("", "").strip()) for w in r["w"]]
        r["w"] = [w for w in r["w"] if w["text"]]
        r["text"] = " ".join(w["text"] for w in r["w"])
        if r["text"] and not RUNNING.match(r["text"]):
            out.append(r)
    return out


def box_columns(page, y0, y1, k):
    """Cluster the boxes between y0 and y1 into answer columns, grouped k per item column.

    Returns [(left, right, anchors)]: the item column's text spans left..right, and anchors
    are the y centres of its first answer column's boxes (one per entry row)."""
    bx = sorted(b for b in boxes(page) if y0 < b[1] < y1)
    xs = []
    for b in bx:
        if xs and b[0] - xs[-1][-1][0] <= 8:
            xs[-1].append(b)
        else:
            xs.append([b])
    # a lone box out of line with its column (WS Ijekavian p5 "šampon": drawn 40pt to the
    # right of the others) joins the column to its left
    big = [c for c in xs if len(c) >= 3]
    if big and len(big) < len(xs):
        for c in [c for c in xs if len(c) < 3]:
            left = [b for b in big if b[0][0] < c[0][0]]
            if left:
                print(f"   note: p{page.page_number}: box at x{c[0][0]:.0f} y{c[0][1]:.0f} "
                      f"joins the column at x{left[-1][0][0]:.0f}")
                left[-1].extend(c)
        xs = [c for c in xs if len(c) >= 3]
    if not xs or len(xs) % k:
        raise SystemExit(f"p{page.page_number} y{y0:.0f}-{y1:.0f}: {len(xs)} box columns, "
                         f"expected a multiple of {k}")
    cols, left = [], page.bbox[0]
    for i in range(0, len(xs), k):
        g = xs[i:i + k]
        # a row can carry both a drawn square and a glyph a few points apart: one anchor
        anchors = []
        for y in sorted(b[1] for b in g[0]):
            if not anchors or y - anchors[-1][-1] > 5:
                anchors.append([y])
            else:
                anchors[-1].append(y)
        cols.append((left, min(b[2] for b in g[0]), [round(sum(a) / len(a), 1) for a in anchors]))
        edges = sorted(b[3] for b in g[-1])
        left = edges[len(edges) // 2]  # median: a stray box does not move the next column
    return cols


def cells_of(page, y0, y1):
    """Filled table cells (and rules drawn as thin rects) between y0 and y1."""
    return [r for r in page.rects if r["width"] > 20 and r["bottom"] >= y0 - 2 and r["top"] <= y1 + 2]


def anchor_for(x, y, anchors, cells):
    """The entry row a text line belongs to.

    A box can sit on a cell's first line (WS) or midway down it (WG verbs), so the line
    goes to the box inside the tallest filled cell that contains it, else the nearest box."""
    around = [r for r in cells if r["x0"] - 1 <= x <= r["x1"] + 1 and r["top"] - 0.5 <= y <= r["bottom"] + 0.5]
    for r in sorted(around, key=lambda r: r["bottom"] - r["top"], reverse=True):
        inside = [a for a in anchors if r["top"] - 2 < a < r["bottom"] + 2]
        if len(inside) == 1:  # a table-wide background holds many boxes: skip it
            return inside[0]
    return min(anchors, key=lambda a: abs(a - y))


def read_grid(page, lines, y0, y1, k, ref_prefix, split_x=None, reach=18):
    """Entries in box columns between y0 and y1, read down each column.

    With split_x, an entry's words right of split_x (a second printed column, such as an
    example) follow the rest in brackets: "neću, nećeš, neće (npr. Neću!)"."""
    cols = box_columns(page, y0, y1, k)
    table = cells_of(page, y0, y1)
    cells, stray = collections.defaultdict(list), []
    for L in lines:
        if not (y0 < L["y"] < y1) or COL_HEADER.match(L["text"]):
            continue
        for w in L["w"]:
            ci = next((i for i, (l, r, _) in enumerate(cols) if l - 1 <= w["x0"] < r), None)
            if ci is None:
                stray.append(w["text"])
                continue
            a = anchor_for(w["x0"], L["y"], cols[ci][2], table)
            if abs(a - L["y"]) > reach:
                stray.append(w["text"])
                continue
            cells[(ci, a)].append((L["y"], w["x0"], w["text"]))
    items = []
    for ci in range(len(cols)):
        for r, a in enumerate(cols[ci][2], start=1):
            ws = sorted(cells.get((ci, a), []))
            if ws and split_x:
                a_ws = [w for w in ws if w[1] < split_x]
                b_ws = [w for w in ws if w[1] >= split_x]
                # "npr." (na primer / na primjer) marks the bracket as an example, not a gloss
                text = join_words(a_ws) + (f" (npr. {join_words(b_ws)})" if b_ws else "")
            elif ws:
                text = join_words(ws)
            if ws:
                items.append({"ref": f"{ref_prefix} c{ci + 1} r{r}", "text": text,
                              "col": ci, "y": a})
    return items, stray


def join_words(ws):
    text, prev_y = "", None
    for y, _, t in ws:
        if text and not (prev_y is not None and abs(y - prev_y) >= 3 and text.endswith(("-", "/"))):
            text += " "
        text += t
        prev_y = y
    return text


def clean(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+,", ",", text)
    text = re.sub(r",(?=\S)", ", ", text)
    return text


def join(texts):
    out = ""
    for t in texts:
        out += ("" if not out or out.endswith(("/", "-")) else " ") + t
    return clean(out)


# ---------------------------------------------------------------- line sections

def doc_lines(pdf, pages):
    return [L for p in range(pages[0], pages[1] + 1) for L in page_lines(pdf.pages[p - 1], p)]


def slice_lines(pdf, spec):
    """Lines from the start marker (inclusive) to the end marker (exclusive)."""
    lines = doc_lines(pdf, spec["pages"])
    s = next((i for i, L in enumerate(lines) if re.match(spec["start"], L["text"])), None)
    if s is None:
        raise SystemExit(f"start marker {spec['start']!r} not found on pages {spec['pages']}")
    e = len(lines)
    if spec.get("end"):
        e = next((i for i, L in enumerate(lines[s + 1:], s + 1) if re.match(spec["end"], L["text"])), None)
        if e is None:
            raise SystemExit(f"end marker {spec['end']!r} not found after {spec['start']!r}")
    return lines[s], lines[s + 1:e]


def strip_labels(text):
    return LABELS.sub("", text).strip()


def is_heading(text):
    """A printed section heading: "B. IZRAZI", "4. PADEŽI, …", "6b. PROŠLO …", "JOŠ PREDLOGA"."""
    words = re.sub(r"^\w{1,3} ?\.\s*", "", strip_labels(text))
    words = re.sub(r"\([^)]*\)", "", words)   # "(sa pravim predmetima …)" qualifiers are lowercase
    letters = [c for c in words if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.6


def title_of(head):
    return clean(strip_labels(head["text"]))


def parse_questions(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    intro, items, cur = [], [], None
    for L in lines:
        text = strip_labels(L["text"])
        m = NUMBERED.match(text)
        if m:
            cur = {"n": int(m.group(1)), "parts": [m.group(2)], "page": L["page"]}
            items.append(cur)
        elif not text:
            continue
        elif cur is None:
            intro.append(text)
        elif L["page"] != cur["page"]:
            continue  # the section's title and instructions repeated at the top of a new page
        else:
            cur["parts"].append(text)
    nums = [it["n"] for it in items]
    assert nums == list(range(1, len(nums) + 1)), f"{spec['start']}: numbering {nums}"
    letter = label_of(head)
    return head, join(intro), [(f"p{it['page']} {letter}.{it['n']}", join(it["parts"])) for it in items]


def label_of(head):
    """The section's printed label: "B", "4", "6b" (for source_ref)."""
    m = re.match(r"^(\w{1,3}) ?\.", head["text"])
    return m.group(1) if m else ""


ENUM = re.compile(r"^([ivx]+|[a-f]|\d{1,2})\.\s+")


def box_section(pdf, spec, rows):
    """Items marked in answer boxes, after the section's instructions.

    grid: a checklist or phrase list in box columns (k boxes per item: 1, or 2 for R/RiK).
    rows: questions answered in a row of k radio boxes, numbered or not; the printed
    number or letter is dropped (the web form numbers nothing)."""
    head, lines = slice_lines(pdf, spec)
    intro, items, label = [], [], label_of(head)
    for pno in sorted({L["page"] for L in lines} | {head["page"]}):
        page = pdf.pages[pno - 1]
        region = [L for L in lines if L["page"] == pno]
        if not region:
            continue
        top = head["y"] if pno == head["page"] else 0
        y1 = region[-1]["y"] + 8
        ys = [b[1] for b in boxes(page) if top < b[1] < y1]
        hdr = [L["y"] for L in region if COL_HEADER.match(L["text"])]
        if spec.get("intro_end"):
            hdr += [L["y"] for L in region if re.search(spec["intro_end"], L["text"])]
        if rows and ys and not hdr:
            # a question's first line can sit above its boxes: the instructions end at the
            # answer labels (often on the heading) or at a lead-in line ending in ":"
            lead = [L["y"] for L in [head] + region if L["page"] == pno and L["y"] < min(ys)
                    and (LABELS.search(L["text"]) or L["text"].rstrip().endswith(":"))]
            hdr = lead or [top]
        y0 = max(hdr) if hdr else (min(ys) - 7 if ys else y1)
        intro += [strip_labels(L["text"]) for L in region if L["y"] <= y0 and not COL_HEADER.match(L["text"])]
        if not ys:
            continue
        split_x = None
        if spec.get("split"):  # a second printed column, by its heading word
            split_x = next(w["x0"] for L in [head] + region for w in L["w"] if re.match(spec["split"], w["text"])) - 4
        # a question can run to three lines with its boxes beside any of them
        found, stray = read_grid(page, region, y0, y1, spec["k"], f"p{pno} {label}".rstrip(), split_x,
                                 reach=30 if rows else 18)
        if stray:
            raise SystemExit(f"{spec['start']}: unplaced words {stray}")
        items += found
    out = []
    for it in items:
        text = clean(strip_labels(it["text"]))
        if rows:
            text = ENUM.sub("", text)
        out.append((it["ref"], text))
    return head, join(i for i in intro if i), out


def parse_grid(pdf, spec):
    return box_section(pdf, spec, rows=False)


def parse_rows(pdf, spec):
    return box_section(pdf, spec, rows=True)


OPTION = re.compile(r"^([a-e])\.\s+(.*)$")


def options_item(question, options):
    """A question with printed answer sentences, in the form the app's complexity and
    pronoun_usage items read: "<b>question</b><br />answer\\answer"."""
    return f"<b>{join(question)}</b><br />" + "\\".join(clean(o) for o in options)


def parse_choice(pdf, spec):
    """Questions each followed by printed answers "a. …", "b. …" (one box each)."""
    head, lines = slice_lines(pdf, spec)
    intro, items, cur, in_opts = [], [], None, False
    started = False
    for L in lines:
        text = L["text"]
        if not started:
            intro.append(text)
            started = bool(re.search(spec["intro_end"], text))
            continue
        m = OPTION.match(text)
        if m:
            cur["opts"].append(m.group(2))
            in_opts = True
        elif cur is None or in_opts:
            cur = {"q": [text], "opts": [], "page": L["page"]}
            items.append(cur)
            in_opts = False
        else:
            cur["q"].append(text)
    label = label_of(head)
    for it in items:
        assert len(it["opts"]) >= 2, f"{spec['start']}: {it}"
    return head, join(intro), [(f"p{it['page']} {label}.{n}", options_item(it["q"], it["opts"]))
                               for n, it in enumerate(items, start=1)]


def parse_complexity(pdf, spec):
    """Numbered questions set two to a row (left and right halves of the page), each with
    printed answers "a. …" to "e. …", one box each."""
    head, lines = slice_lines(pdf, spec)
    page = pdf.pages[head["page"] - 1]
    first = next(i for i, L in enumerate(lines) if re.match(r"^1\.\s", L["text"]))
    intro = [L["text"] for L in lines[:first]]
    xs = sorted(b[0] for b in boxes(page) if lines[first]["y"] - 5 < b[1])
    split = xs[0] + 8  # the left half's boxes are its right edge
    items = {}
    for half in (0, 1):
        cur = None
        for L in lines[first:]:
            ws = [w for w in L["w"] if (w["x0"] < split) == (half == 0)]
            if not ws:
                continue
            text = " ".join(w["text"] for w in ws)
            m, o = NUMBERED.match(text), OPTION.match(text)
            if m:
                cur = items[int(m.group(1))] = {"q": [m.group(2)], "opts": [], "page": L["page"]}
            elif o:
                cur["opts"].append(o.group(2))
            elif cur is not None and cur["opts"]:
                cur["opts"][-1] += " " + text  # an answer wrapped onto a second line
            elif cur is not None:
                cur["q"].append(text)
    assert sorted(items) == list(range(1, len(items) + 1)), f"complexity numbering {sorted(items)}"
    return head, join(intro), [(f"p{it['page']} {label_of(head)}.{n}", options_item(it["q"], it["opts"]))
                               for n, it in sorted(items.items())]


def complexity_choices(text):
    """Choice set for one complexity item, so the download records the level chosen.

    The printed answers run from simplest (level 1) to most complex, then "Još ne ..."
    (doesn't say these yet): "1; 2; 3; not yet". Items 13-14 instead answer
    "Ne može ... / Može ..." (can't / can): "no; yes". The Complexity score counts
    every answer beyond the first (team decision 2026-12-17)."""
    answers = text.split("<br />", 1)[1].split("\\")
    if answers[-1].startswith("Još ne"):
        return "; ".join(str(n) for n in range(1, len(answers))) + "; not yet"
    assert len(answers) == 2 and answers[0].startswith("Ne može"), answers
    return "no; yes"


def parse_single(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    body = [strip_labels(L["text"]) for L in lines]
    return head, "", [(f"p{head['page']} {label_of(head)}", join(b for b in body if b))]


def parse_textbox(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    body = [L["text"] for L in lines if not re.fullmatch(r"\d\.\s*_*", L["text"])]  # numbered writing lines
    text = join(body if spec.get("titled") else [head["text"]] + body)
    return head, text, [(f"p{head['page']}", "") for _ in range(spec.get("n", 1))]


PARSERS = {"questions": parse_questions, "grid": parse_grid, "rows": parse_rows,
           "single": parse_single, "textbox": parse_textbox, "choice": parse_choice,
           "complexity": parse_complexity}


# ---------------------------------------------------------------- vocabulary

def parse_verb_examples(page, lines, y0, y1, header, prefix, k):
    """The situation | verb | child's example table: "verb (example)" with the situation under it."""
    # the columns' text starts left of their centred headings: split midway between headings
    h = {w["text"]: w for w in header["w"]}
    verb = h["GLAGOL"]
    example = next(w for w in header["w"] if w["text"] in ("PRIMER", "PRIMJER") and w["x0"] > verb["x0"])
    situation_label = next(w["text"] for w in header["w"] if w["text"] in ("PRIMER", "PRIMJER")).capitalize() + " situacije"
    # column borders are thin vertical rules; failing that, split midway between headings
    rules = sorted({round(r["x0"]) for r in page.rects if r["width"] < 1.5 and r["height"] > 8
                    and y0 - 30 <= r["top"] <= y1}
                   | {round(ln["x0"]) for ln in page.lines if abs(ln["x0"] - ln["x1"]) < 1
                      and y0 - 30 <= ln["top"] <= y1})
    left_of = lambda x: max([r for r in rules if r <= x + 1], default=None)
    xs = {"verb": left_of(verb["x0"]) or (h["SITUACIJE"]["x1"] + verb["x0"]) / 2,
          "example": left_of(example["x0"]) or (verb["x1"] + example["x0"]) / 2}
    cols = box_columns(page, y0, y1, k)
    assert len(cols) == 1, "verb example table: expected one group of answer columns"
    anchors = cols[0][2]
    rows = collections.defaultdict(lambda: {"situation": [], "verb": [], "example": []})
    stray = []
    for L in lines:
        if not (y0 < L["y"] < y1) or COL_HEADER.match(L["text"]) or L["text"] in ("ISKAZA",):
            continue
        a = anchor_for(L["w"][0]["x0"], L["y"], anchors, cells_of(page, y0, y1))
        if abs(a - L["y"]) > 18:
            stray.append(L["text"])
            continue
        for w in L["w"]:
            part = "situation" if w["x0"] < xs["verb"] else "verb" if w["x0"] < xs["example"] else "example"
            rows[a][part].append((L["y"], w["x0"], w["text"]))
    items = []
    for r, a in enumerate(anchors, start=1):
        if a not in rows:
            continue
        parts = {k: clean(join_words(sorted(v))) for k, v in rows[a].items()}
        # the situation tells parents what to look for; shown small under the verb, labelled
        # with the PDF's own column heading ("Primer situacije" / "Primjer situacije")
        items.append({"ref": f"{prefix} r{r}",
                      "text": f"{parts['verb']} (npr. {parts['example']})"
                              f"<br /><small>{situation_label}: {parts['situation']}</small>",
                      "note": ""})
    return items, stray


def parse_vocabulary(pdf, spec, form):
    pages = range(spec["pages"][0], spec["pages"][1] + 1)
    lines = [L for p in pages for L in page_lines(pdf.pages[p - 1], p)]
    s = next(i for i, L in enumerate(lines) if re.match(spec["start"], L["text"]))
    head = lines[s]
    first_cat = next(i for i, L in enumerate(lines) if VOCAB_HEAD.match(L["text"]) and i > s)
    intro = [L["text"] for L in lines[s + 1:first_cat] if not COL_HEADER.match(L["text"])]

    # regions: each starts at a category heading or a subheading and ends at the next marker
    marks = []
    for i, L in enumerate(lines):
        if i < first_cat:
            continue
        m = VOCAB_HEAD.match(L["text"])
        if m and int(m.group(1)) in CATEGORIES[form]:
            marks.append((i, "cat", int(m.group(1))))
        elif re.match(spec["subheads"], L["text"]):
            marks.append((i, "sub", None))
        elif re.match(spec["group_heads"], L["text"]):
            marks.append((i, "group", None))
    sections, items, cat, pending = [], [], None, []
    nums, regions = [], collections.Counter()
    for j, (i, kind, num) in enumerate(marks):
        L = lines[i]
        nxt = marks[j + 1][0] if j + 1 < len(marks) else len(lines)
        if kind == "group":
            pending = [L["text"]] + [x["text"] for x in lines[i + 1:nxt]  # heading + instructions
                                     if x["page"] == L["page"] and not LEGEND.match(x["text"])]
            continue
        if kind == "cat":
            cat = CATEGORIES[form][num]
            nums.append(num)
            sections.append({"id": cat, "title": clean(L["text"]), "text": "", "page_ref": L["page"]})
            if pending:
                sections[-1]["text"] = join(pending)
                pending = []
        # a region can run onto following pages (a table continued without a heading)
        found_all, texts = [], []
        for pno in sorted({x["page"] for x in lines[i + 1:nxt]} | {L["page"]}):
            page = pdf.pages[pno - 1]
            region = [x for x in lines[i + 1:nxt] if x["page"] == pno]
            top = L["y"] if pno == L["page"] else 0
            # the box region starts after the last column-header line (or instruction tail)
            starts = [x["y"] for x in region if COL_HEADER.match(x["text"])
                      or re.search(spec["intro_tail"], x["text"])]
            footer_y = min([x["y"] for x in region if re.match(r"^\*\s?(bilo|ili)", x["text"])]
                           or [page.height])
            end_y = min(region[-1]["y"] + 8 if region else top, footer_y)
            region_boxes = [b[1] for b in boxes(page) if top < b[1] < end_y]
            # instructions end at the column header, or just above the first box
            before = starts[-1] if starts else (min(region_boxes) - 7 if region_boxes else end_y)
            texts += [re.sub(r"\s*\*R\s+\*RiK$", "", x["text"]) for x in region
                      if x["y"] <= before and not COL_HEADER.match(x["text"])
                      and not LEGEND.match(x["text"])]
            texts += [x["text"] for x in region if x["y"] >= footer_y]
            if not any(before < y < end_y for y in region_boxes):
                continue
            # refs name the category, and a region letter when it has two box regions on a page
            regions[(nums[-1], pno)] += 1
            prefix = f"p{pno} #{nums[-1]}" + "abcdef"[regions[(nums[-1], pno)] - 1]
            if re.match(r"^PRIMJ?ER SITUACIJE", L["text"]):
                found, stray = parse_verb_examples(page, region, L["y"], end_y, L, prefix, spec["k"])
            else:
                found, stray = read_grid(page, region, before, end_y, spec["k"], prefix)
            if stray:
                raise SystemExit(f"{form} p{pno} {L['text'][:30]!r}: unplaced words {stray}")
            found_all += [dict(it, page=pno) for it in found]
        if texts:
            sec = sections[-1]
            sec["text"] = join([sec["text"]] + texts) if sec["text"] else join(texts)
        # read down each column, continuing into the same column on the next page
        found_all.sort(key=lambda it: (it.get("col", 0), it["page"], it.get("y", 0)))
        for it in found_all:
            items.append({"category": cat, "ref": it["ref"], "text": clean(it["text"]),
                          "note": it.get("note", "")})
    assert nums == sorted(CATEGORIES[form]), f"{form}: category headings {nums}"
    for it in items:  # drop the letter where a category has only one region on that page
        page_no, tag = it["ref"].split()[:2]
        if regions[(int(tag[1:-1]), int(page_no[1:]))] == 1:
            it["ref"] = it["ref"].replace(tag, tag[:-1], 1)
    return head, join(intro), sections, items


# ---------------------------------------------------------------- package

FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "dj",
                      "Č": "C", "Ć": "C", "Ž": "Z", "Š": "S", "Đ": "Dj"})


def code_name(text):
    s = unicodedata.normalize("NFC", text).translate(FOLD).lower()
    s = re.sub(r"\(.*?\)", "", s)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def apply_corrections(rows, corrections):
    """Apply the manifest's corrections, keyed by source_ref; each must match the source."""
    fixes = {c["source_ref"]: c for c in corrections or []}
    for r in rows:
        c = fixes.pop(r["source_ref"], None)
        if c:
            assert c["from"] == r["definition"], (
                f"{r['source_ref']}: correction expects {c['from']!r}, source has {r['definition']!r}")
            r["corrected_from"], r["definition"] = r["definition"], c["to"]
    assert not fixes, f"corrections for items not extracted: {list(fixes)}"


def apply_instruction_edits(parts, edits):
    """Apply the manifest's instruction_edits (paper-only wording adapted for the web form).

    Each edit names a type or section id and an exact substring of its text, which must
    occur exactly once there."""
    nodes = {}
    for p in parts:
        for t in p["types"]:
            for node in [t] + t.get("sections", []):
                nodes.setdefault(node["id"], []).append(node)
    for e in edits or []:
        hits = [n for n in nodes.get(e["id"], []) if e["from"] in n.get("text", "")]
        assert len(hits) == 1 and hits[0]["text"].count(e["from"]) == 1, (
            f"instruction edit for {e['id']!r}: {e['from']!r} must occur exactly once")
        hits[0]["text"] = re.sub(r"[ \t]+", " ", hits[0]["text"].replace(e["from"], e["to"])).strip()


def apply_item_markup(rows, markup):
    """Underline the parts of items the printed form underlines (manifest item_markup).

    Item text is shown as HTML (as the WS items' <b> already are); each span must occur
    exactly once in its item, or, with `within`, exactly once in that longer text, which
    must itself occur exactly once ("sam" in "Ja sam gladan", not in "sam, si, je")."""
    by_ref = {r["source_ref"]: r for r in rows}
    for m in markup or []:
        r = by_ref[m["source_ref"]]
        span, ctx = m["underline"], m.get("within", m["underline"])
        assert r["definition"].count(ctx) == 1 and ctx.count(span) == 1, (
            f"{m['source_ref']}: {span!r} (within {ctx!r}) must occur exactly once in {r['definition']!r}")
        r["definition"] = r["definition"].replace(ctx, ctx.replace(span, f"<u>{span}</u>"))


def apply_groups(parts, groups):
    """Give several sections a shared heading and instructions (the "group" key).

    The printed form puts a heading and its instructions (e.g. GRAMATIČKE REČI) before
    the first section they cover; the parser reads them into that section's text.
    Each group names its title, the sections it covers, and where in the first
    section's text its own instructions end (text_until)."""
    nodes = {n["id"]: n for p in parts for t in p["types"] for n in t.get("sections", [])}
    for g in groups or []:
        first = nodes[g["sections"][0]]
        text = first["text"]
        assert text.startswith(g["title"] + " "), (
            f"group {g['id']!r}: {g['sections'][0]!r} text must start with {g['title']!r}")
        assert text.count(g["text_until"]) == 1, (
            f"group {g['id']!r}: {g['text_until']!r} must occur exactly once")
        end = text.index(g["text_until"])
        group = {"id": g["id"], "title": g["title"], "text": text[len(g["title"]):end].strip()}
        first["text"] = text[end:]
        for sid in g["sections"]:
            nodes[sid]["group"] = group


def apply_paragraphs(parts, paragraphs):
    """Start a new paragraph (blank line) before each listed text, as the printed form does.

    The PDF's paragraph gaps are not kept by the parsers; the manifest lists them."""
    nodes = {n["id"]: n for p in parts for t in p["types"] for n in [t] + t.get("sections", [])}
    for e in paragraphs or []:
        text = nodes[e["id"]]["text"]
        assert text.count(" " + e["before"]) == 1, (
            f"paragraph break for {e['id']!r}: {e['before']!r} must occur exactly once, mid-text")
        nodes[e["id"]]["text"] = text.replace(" " + e["before"], "\n\n" + e["before"])


def form_of(package):
    return package.rsplit("_", 1)[1]


def extract(package):
    form = form_of(package)
    pdir = sources.PACKAGES / package
    manifest = yaml.safe_load((pdir / "manifest.yaml").read_text())
    rows, parts = [], []
    with pdfplumber.open(sources.path(manifest["sources"][0])) as pdf:
        all_lines = doc_lines(pdf, (1, len(pdf.pages)))
        for part_id, part_marker, specs in SECTIONS[form]:
            pi = next(i for i, L in enumerate(all_lines) if re.match(part_marker, L["text"]))
            title = [all_lines[pi]["text"]]
            nxt_line = all_lines[pi + 1]["text"]
            if nxt_line.isupper() and not LETTERED.match(nxt_line):
                title.append(nxt_line)
            n_title = len(title)  # heading lines
            title = re.sub(r"^(PRVI|DRUGI) (DEO|DIO)\s*", r"\1 \2: ", " ".join(title)).rstrip(": ")
            part_title = clean(title)
            # text printed between the part heading and its first section (WS part II)
            first = next(i for i, L in enumerate(all_lines)
                         if i > pi and re.match(specs[0]["start"], L["text"]))
            part_intro = join(L["text"] for L in all_lines[pi + n_title:first])
            types = collections.OrderedDict()
            for spec in specs:
                if spec["kind"] == "vocabulary":
                    head, intro, sections, items = parse_vocabulary(pdf, spec, form)
                    counts = collections.Counter(it["category"] for it in items)
                    expected = PAPER_COUNTS[form]
                    bad = {c: (counts[c], n) for c, n in expected.items() if counts[c] != n}
                    if bad:
                        raise SystemExit(f"{package}: counts differ from the 2017 paper (found, paper): {bad}")
                    for sec in sections:
                        sec["title"] = f"{sec['title']}"
                        sec.pop("page_ref")
                    for it in items:
                        rows.append({"item_type": "word", "category": it["category"],
                                     "choices": spec["choices"], "definition": it["text"],
                                     "source_ref": it["ref"], "note": it["note"]})
                    types["word"] = {"id": "word", "type": spec["widget"], "title": title_of(head),
                                     "text": intro, "sections": sections}
                    continue
                head, intro, items = PARSERS[spec["kind"]](pdf, spec)
                for k, (ref, text) in enumerate(items, start=1):
                    choices = spec.get("choices", "")
                    rows.append({"item_type": spec["type"], "category": spec["cat"],
                                 "choices": choices(text) if callable(choices) else choices,
                                 "definition": text,
                                 "source_ref": ref, "k": k,
                                 "scoring_category": (spec["scoring"][k - 1] if isinstance(spec.get("scoring"), list)
                                                      else spec.get("scoring", "")),
                                 "note": ""})
                t = types.setdefault(spec["type"], {"id": spec["type"],
                                                    "type": spec.get("widget", "radiobutton"),
                                                    "title": "", "sections": []})
                if spec["kind"] == "textbox":
                    t["type"] = "textbox"
                    section = {"id": spec["cat"], "title": title_of(head) if spec.get("titled") else "",
                               "text": intro}
                elif is_heading(head["text"]):
                    section = {"id": spec["cat"], "title": title_of(head), "text": intro}
                else:  # starts mid-section at an instruction: no title of its own
                    section = {"id": spec["cat"], "title": "", "text": join([strip_labels(head["text"]), intro])}
                t["sections"].append(section)
            parts.append({"id": part_id, "title": part_title, "types": list(types.values()),
                          "intro": part_intro})

    apply_corrections(rows, manifest.get("corrections"))
    apply_item_markup(rows, manifest.get("item_markup"))

    # page numbers: one page per section, in order (as the English forms do)
    page = 0
    for p in parts:
        for t in p["types"]:
            if t["sections"] and (t["id"] == "word" or len(t["sections"]) > 1):
                for s in t["sections"]:
                    page += 1
                    s["page"] = page
            else:
                page += 1
                t["page"] = page
                s = t.pop("sections")[0]
                t["title"] = t["title"] or s.get("title", "")
                t["text"] = s.get("text", "")
            if not t.get("sections"):
                t.pop("sections", None)
        # the part's intro opens its first page, as on paper (parts have no text of their own)
        intro = p.pop("intro")
        if intro:
            t0 = p["types"][0]
            t0["text"] = intro + ("\n\n" + t0["text"] if t0.get("text") else "")
    apply_instruction_edits(parts, manifest.get("instruction_edits"))
    apply_groups(parts, manifest.get("groups"))
    apply_paragraphs(parts, manifest.get("paragraphs"))
    return manifest, rows, parts


def name_items(rows):
    """Item names (export column headers) from the definitions, unique within the form."""
    seen = collections.Counter()
    names = []
    for r in rows:
        if r["item_type"] == "word":
            base = code_name(re.split(r"[,(]", r["definition"])[0]) or "word"
        else:
            base = f"{r['category']}_{r['k']:02d}"
        name = base if not seen[base] else f"{base}_{r['category']}"
        while seen[name]:
            name = f"{name}_{seen[name] + 1}"
        seen[base] += 1
        seen[name] += 1
        names.append(name)
    return names


def write(package, rows, parts, names):
    pdir = sources.PACKAGES / package
    for n, (r, name) in enumerate(zip(rows, names), start=1):
        r.update({"itemID": f"item_{n}", "item": name, "gloss": "", "uni_lemma": "",
                  "corrected_from": r.get("corrected_from", "")})
    with open(pdir / "items.csv", "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (pdir / "meta.json").write_text(json.dumps({"parts": parts}, indent=1, ensure_ascii=False) + "\n")
    counts = collections.Counter((r["item_type"], r["category"]) for r in rows)
    print(f"{package}: {len(rows)} items")
    for (t, c), n in counts.items():
        if t != "word":
            print(f"   {t:22s} {c:24s} {n:4d}")
    print(f"   {'word':22s} {'(all categories)':24s} {sum(n for (t, _), n in counts.items() if t == 'word'):4d}")


def main(packages):
    extracted = {}
    for p in packages:
        sources.verify(p)
        extracted[p] = extract(p)
    for form in sorted({form_of(p) for p in packages}):
        ek, ij = f"Serbian_Ekavian_{form}", f"Serbian_Ijekavian_{form}"
        if ek not in extracted:
            sys.exit(f"{ij} takes its item names from {ek}; extract both together")
        names = name_items(extracted[ek][1])
        write(ek, extracted[ek][1], extracted[ek][2], names)
        if ij in extracted:
            a, b = extracted[ek][1], extracted[ij][1]
            shape = lambda rows: [(r["item_type"], r["category"]) for r in rows]
            if shape(a) != shape(b):
                diff = next(i for i, (x, y) in enumerate(zip(shape(a), shape(b))) if x != y)
                sys.exit(f"{form}: dialects differ in structure at item {diff + 1}: "
                         f"{a[diff]['source_ref']} vs {b[diff]['source_ref']}")
            write(ij, b, extracted[ij][2], names)


if __name__ == "__main__":
    main(sys.argv[1:])
