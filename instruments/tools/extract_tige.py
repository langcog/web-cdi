"""Extract the Turkish TİGE-I (WG) and TİGE-II (WS) forms from their PDFs into packages.

Deterministic: every item comes from the PDF's text layer by fixed rules, and keeps
its location (page, and column/row or question number) in items.csv's source_ref.

- Vocabulary tables are read by geometry. Each category header prints its item
  count, which must match. The answer bubbles (Cyrillic "О") set the column edges,
  and each table row's band bounds the cell.
- Other sections are read line by line. Answer bubbles there are the letter "O" in
  the body font, so a standalone "O" counts as a bubble only when it is set apart by
  a wide gap on both sides (the Turkish pronoun "o" sits at normal word spacing).
- SECTIONS below lists, per form, every section with its page range, start/end
  markers, item type, category and choice set. Each mapping decision is there.

Usage: python extract_tige.py Turkish_WG Turkish_WS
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

BUBBLE = "О"  # Cyrillic capital O: the vocabulary tables' answer bubbles
HEADER = re.compile(r"^\s*(\d+)\.\s*(.+?)\s*\(\s*(\d+)\s*\)")
NUMBERED = re.compile(r"^(\d+)\.\s+(.*)$")
SECTION = re.compile(r"^([A-G])\.\s+(.*)$")
GAP = 6  # pt; a bubble is separated from its neighbours by more than this
ANSWER_WORDS = {"evet", "hayır", "hayir", "henüz", "değil", "bazen", "b", "azen", "çoğu", "zaman",
                "hiç", "anlar"}
RUNNING = ("Aksu-Koç", "Türkçe İletişim Gelişimi Envanteri (")

COLUMNS = ["itemID", "item", "item_type", "category", "choices", "definition", "gloss",
           "uni_lemma", "scoring_category", "source_ref", "corrected_from", "note"]

# Turkish vocabulary categories -> the section ids the English forms use
CATEGORY_IDS = {
    "ÇEŞİTLİ SESLER VE HAYVAN SESLERİ": "sounds", "HAYVANLAR": "animals",
    "TAŞITLAR": "vehicles", "OYUNCAKLAR": "toys", "YİYECEK VE İÇECEKLER": "food_drink",
    "GİYSİLER": "clothing", "VÜCUT BÖLÜMLERİ": "body_parts",
    "KÜÇÜK EV EŞYALARI": "household", "MOBİLYALAR VE ODALAR": "furniture_rooms",
    "EVİN DIŞI": "outside", "GİDİLECEK YERLER": "places", "İNSANLAR": "people",
    "OYUNLAR VE RUTİNLER": "games_routines", "FİİLLER": "action_words",
    "FİİLLER-I": "action_words", "FİİLLER-II": "action_words_2",
    "TANIMLAMAYA YARDIMCI SÖZCÜKLER": "descriptive_words",
    "ZAMAN BİLDİREN SÖZCÜKLER": "time_words", "ZAMİRLER": "pronouns",
    "SORU SÖZCÜKLERİ": "question_words", "YER BİLDİREN SÖZCÜKLER": "locations",
    "BELİRLEYİCİ SÖZCÜKLER": "quantifiers", "BAĞLAÇLAR": "connecting_words",
}

NO_YES, NSO, NYSO = "no; yes", "never; sometimes; often", "not yet; sometimes; often"

# kind: questions (numbered items), grid (3-column phrase list), single (one question),
# textbox (free text), rows (suffix rows, one checkbox each), complexity (question + 3
# sentences), vocabulary, skip (extracted nowhere, recorded in the manifest)
SECTIONS = {
    "Turkish_WG": {
        "parts": [
            (1, "BÖLÜM I: ERKEN SÖZCÜKLER", [
                dict(kind="questions", type="first_signs", cat="first_signs", choices=NO_YES,
                     pages=(2, 2), start="A. ANLAMANIN", end="B. İFADELER", widget="radiobutton"),
                dict(kind="grid", type="phrases", cat="phrases", choices="understands",
                     pages=(2, 2), start="B. İFADELER", end="C. KONUŞMAYA", widget="checkbox"),
                dict(kind="questions", type="starting_to_talk", cat="starting_to_talk", scoring=["imitation", "label"],
                     choices=NSO, pages=(2, 2), start="C. KONUŞMAYA", end=None,
                     widget="radiobutton"),
                dict(kind="vocabulary", type="word", choices="understands; produces",
                     pages=(3, 8), start="D. SÖZCÜK", widget="modified_checkbox"),
            ]),
            (2, "BÖLÜM II: HAREKETLER VE JESTLER", [
                dict(kind="questions", type="gestures", cat="gestures_first", scoring="gestures_first", choices=NYSO,
                     pages=(9, 9), start="A. İLK İLETİŞİM", end="B. OYUNLAR"),
                dict(kind="questions", type="gestures", cat="gestures_games", scoring="gestures_games", choices=NO_YES,
                     pages=(9, 9), start="B. OYUNLAR", end=None),
                dict(kind="questions", type="gestures", cat="gestures_objects", scoring="gestures_objects",
                     choices=NO_YES, pages=(10, 10), start="C. NESNELERLE", end=None),
                dict(kind="questions", type="gestures", cat="gestures_parent", scoring="gestures_parent", choices=NO_YES,
                     pages=(11, 11), start="D. ANNE-BABA", end="E. YETİŞKİN"),
                dict(kind="questions", type="gestures", cat="gestures_adult", scoring="gestures_adult", choices=NO_YES,
                     pages=(11, 11), start="E. YETİŞKİN", end=None),
                dict(kind="single", type="gestures", cat="gestures_substitution", scoring="gestures_substitution",
                     choices=NO_YES, pages=(12, 12), start="F. YERİNE", end="Yanıtınız evet"),
                dict(kind="textbox", type="gestures_examples", cat="gestures_examples",
                     pages=(12, 12), start="Yanıtınız evet", end=None, n=1),
                dict(kind="textbox", type="other_examples", cat="other_examples",
                     pages=(13, 13), start="DİĞER EKLEMELER", end=None, n=1),
            ]),
        ],
    },
    "Turkish_WS": {
        "parts": [
            (1, "BÖLÜM I: ÇOCUKLARIN KULLANDIĞI SÖZCÜKLER", [
                dict(kind="vocabulary", type="word", choices="produces", pages=(2, 10),
                     start="BÖLÜM I:", widget="checkbox"),
                dict(kind="questions", type="usage", cat="how_use_words", choices=NYSO,
                     pages=(11, 11), start="B. ÇOCUĞUNUZ SÖZCÜKLERİ", end=None,
                     widget="radiobutton"),
            ]),
            (2, "BÖLÜM II: CÜMLELER ve DİLBİLGİSİ", [
                dict(kind="questions", type="ending", cat="word_endings", scoring="word_endings_1", choices=NYSO,
                     pages=(12, 13), start="A. SÖZCÜK EKLERİ", end="B. ÇOCUĞUNUZ BİRDEN",
                     widget="radiobutton"),
                dict(kind="single", type="combine", cat="combine", choices=NYSO,
                     pages=(13, 13), start="B. ÇOCUĞUNUZ BİRDEN", end="C. ÇOCUĞUNUZ",
                     widget="radiobutton", name="combine"),
                dict(kind="single", type="suffix_use", cat="suffix_use", choices=NYSO,
                     pages=(13, 13), start="C. ÇOCUĞUNUZ", end="D. Çocuğunuzdan",
                     widget="radiobutton", name="suffix_use",
                     scoring="suffix_use"),
                dict(kind="textbox", type="combination_examples", cat="combination_examples", scoring=["combination_example1", "combination_example2", "combination_example3"],
                     pages=(13, 13), start="D. Çocuğunuzdan", end="Eğer yukarıdaki", n=3,
                     titled=True),
                dict(kind="skip", pages=(13, 13), start="Eğer yukarıdaki", end=None,
                     why="stopping rule, dropped (2026-10-09)"),
                dict(kind="rows", type="word_form", cat="word_forms_nouns", scoring="word_forms_nouns_1", choices="produces",
                     pages=(14, 14), start="E. DURUM", end="F. FİİL", widget="checkbox",
                     rewording=True),
                dict(kind="rows", type="word_form", cat="word_forms_verbs", scoring="word_forms_verbs_1", choices="produces",
                     pages=(14, 14), start="F. FİİL", end="Şimdi size aynı fiillerle",
                     rewording=True),
                dict(kind="rows", type="word_form", cat="word_forms_verbs_2", scoring="word_forms_verbs_1",
                     choices="produces", pages=(14, 14), start="Şimdi size aynı fiillerle",
                     end=None, rewording=True),
                dict(kind="rows", type="word_form", cat="word_forms_verbs_3", scoring="word_forms_verbs_1",
                     choices="produces", pages=(15, 15), start="Şimdi de şu sözcükleri",
                     end="G. KARMAŞIK", rewording=True),
                dict(kind="complexity", type="complexity", cat="complexity",
                     choices="simple; complex; neither", pages=(15, 16), start="G. KARMAŞIK",
                     end=None, widget="radiobutton", rewording=True),
                dict(kind="textbox", type="other_examples", cat="other_examples",
                     pages=(17, 18), start="DİĞER EKLEMELER", end=None, n=1),
            ]),
        ],
    },
}


# ---------------------------------------------------------------- vocabulary tables

def cell_text(chars):
    lines = {}
    for c in chars:
        lines.setdefault(round(c["top"] / 3), []).append(c)
    out = []
    for _, cs in sorted(lines.items()):
        cs.sort(key=lambda c: c["x0"])
        s, prev = "", None
        for c in cs:
            if prev is not None and c["x0"] - prev["x1"] > c["size"] * 0.2:
                s += " "
            s += c["text"]
            prev = c
        out.append(s.strip())
    text = ""
    for line in out:
        text += ("" if not text or text.endswith(("/", "-")) else " ") + line
    return text, sorted({c["fontname"] for c in chars})


def vocab_tables(pdf, pages):
    for pno in pages:
        page = pdf.pages[pno - 1]
        body = collections.Counter(c["fontname"] for c in page.chars
                                   if c["text"] != BUBBLE).most_common(1)[0][0]
        for t in page.find_tables():
            x0, top, x1, bottom = t.bbox
            head = page.crop((x0, top, x1, t.rows[0].bbox[3])).extract_text() or ""
            m = HEADER.match(head)
            if not m:
                continue
            bubbles = [c for c in page.chars if c["text"] == BUBBLE and top <= c["top"] <= bottom]
            # bubble columns: 6 on TİGE-I (anlar, anlar ve söyler) and 3 on TİGE-II
            xs = sorted({round(b["x0"]) for b in bubbles})
            clusters = []
            for x in xs:
                if clusters and x - clusters[-1][-1] <= 3:
                    clusters[-1].append(x)
                else:
                    clusters.append([x])
            if len(clusters) % 3:
                raise SystemExit(f"p{pno}: {len(clusters)} bubble columns in '{head.strip()}'")
            per = len(clusters) // 3
            groups = [clusters[g * per:(g + 1) * per] for g in range(3)]
            items = []
            for col in range(3):
                cx0 = x0 if col == 0 else max(groups[col - 1][-1]) + 8
                bx = min(groups[col][0])
                for r, row in enumerate(t.rows[2:], start=1):
                    ry0, ry1 = row.bbox[1], row.bbox[3]
                    chars = [c for c in page.chars
                             if cx0 <= c["x0"] < bx - 2 and ry0 <= (c["top"] + c["bottom"]) / 2 < ry1
                             and c["text"].strip() and c["text"] != BUBBLE]
                    if chars:
                        text, fonts = cell_text(chars)
                        items.append({"ref": f"p{pno} c{col + 1} r{r}", "text": text,
                                      "odd_font": [f for f in fonts if f != body]})
            yield int(m.group(1)), m.group(2).strip(), int(m.group(3)), items


# ---------------------------------------------------------------- text lines

def page_lines(page, pno):
    """Lines of a page as (text, segments, had_bubble), with answer bubbles removed.

    segments are (x0, text) runs between bubbles, used for the phrase grid."""
    words = page.extract_words(keep_blank_chars=False, x_tolerance=1.5)
    rows = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0] - w["top"]) < 3:
            rows[-1][1].append(w)
        else:
            rows.append([w["top"], [w]])
    out = []
    for top, ws in rows:
        ws.sort(key=lambda w: w["x0"])
        segs, cur, bubble = [], [], False
        for i, w in enumerate(ws):
            gap_l = w["x0"] - ws[i - 1]["x1"] if i else 99
            gap_r = ws[i + 1]["x0"] - w["x1"] if i + 1 < len(ws) else 99
            # Cyrillic "О" never occurs in Turkish text; a Latin "O" needs the gaps
            if w["text"] == BUBBLE or (w["text"] == "O" and gap_l > GAP and gap_r > GAP):
                bubble = True
                if cur:
                    segs.append(cur)
                cur = []
                continue
            cur.append(w)
        if cur:
            segs.append(cur)
        seg_texts = [(s[0]["x0"], " ".join(w["text"] for w in s)) for s in segs]
        text = " ".join(t for _, t in seg_texts)
        if not text or text.startswith(RUNNING) or text.isdigit():
            continue
        if re.fullmatch(r"[.…_\s]+", text):  # dotted or underlined writing lines
            continue
        out.append({"text": text, "segs": seg_texts, "bubble": bubble, "page": pno,
                    "top": top})
    return out


def is_answer_labels(text):
    words = [w for w in text.split() if w not in ("O", BUBBLE)]
    return bool(words) and all(w.strip(":").lower() in ANSWER_WORDS for w in words)


def slice_lines(pdf, spec):
    """Lines from the start marker (inclusive) to the end marker (exclusive)."""
    first, last = spec["pages"]
    lines = [l for p in range(first, last + 1) for l in page_lines(pdf.pages[p - 1], p)]
    s = next((i for i, l in enumerate(lines) if l["text"].startswith(spec["start"])), None)
    if s is None:
        raise SystemExit(f"start marker {spec['start']!r} not found on pages {spec['pages']}")
    e = len(lines)
    if spec.get("end"):
        e = next((i for i, l in enumerate(lines[s + 1:], s + 1)
                  if l["text"].startswith(spec["end"])), None)
        if e is None:
            raise SystemExit(f"end marker {spec['end']!r} not found after {spec['start']!r}")
    return lines[s], lines[s + 1:e]


def join(texts):
    out = ""
    for t in texts:
        out += ("" if not out or out.endswith(("/", "-")) else " ") + t
    return out.strip()


def header_title(line):
    return line["text"]


# ---------------------------------------------------------------- section parsers

def parse_questions(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    intro, items, cur = [], [], None
    for l in lines:
        m = NUMBERED.match(l["text"])
        if m:
            cur = {"n": int(m.group(1)), "parts": [m.group(2)], "ref": f"p{l['page']}"}
            items.append(cur)
        elif is_answer_labels(l["text"]):
            continue
        elif cur is None:
            intro.append(l["text"])
        else:
            cur["parts"].append(l["text"])
    for it in items:
        text = join(it["parts"])
        it["write_in"] = bool(re.search(r"_{3,}", text))
        it["text"] = re.sub(r"\s*_{3,}", "", text).strip()
    nums = [it["n"] for it in items]
    assert nums == list(range(1, len(nums) + 1)), f"{spec['start']}: numbering {nums}"
    return head, join(intro), [(f"{it['ref']} {spec['start'][0]}.{it['n']}", it["text"],
                                "write-in line on the form (Belirtiniz___), not on the web form"
                                if it["write_in"] else "") for it in items]


def parse_grid(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    intro, cells, starts = [], [], None
    for l in lines:
        if is_answer_labels(l["text"]):
            continue
        if not l["bubble"]:
            intro.append(l["text"])
            continue
        if starts is None or len(l["segs"]) > len(starts):
            starts = [x for x, _ in l["segs"]]
        cells.append(l)
    grid = collections.defaultdict(list)
    for r, l in enumerate(cells, start=1):
        for x, t in l["segs"]:
            col = min(range(len(starts)), key=lambda i: abs(starts[i] - x))
            grid[col].append((f"p{l['page']} c{col + 1} r{r}", t))
    items = [it for col in sorted(grid) for it in grid[col]]  # down each column
    return head, join(intro), items


def parse_single(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    m = SECTION.match(head["text"])
    body = [l["text"] for l in lines if not is_answer_labels(l["text"])]
    text = join(body)  # the header is the section title, so it is not repeated here
    return head, "", [(f"p{head['page']} {m.group(1) if m else ''}", text)]


def parse_textbox(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    # titled: the lettered header becomes the section title; drop the numbered answer lines
    body = [l["text"] for l in lines if not re.match(r"^\d\.\s*_*\s*$", l["text"])]
    text = join(body if spec.get("titled") else [head["text"]] + body)
    return head, text, [(f"p{head['page']}", "") for _ in range(spec["n"])]


def parse_rows(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    intro, items = [], []
    for l in lines:
        if l["bubble"] and "-" in l["text"]:
            # one table row: keep the cells apart, as in the printed table
            items.append((f"p{l['page']} row{len(items) + 1}", " · ".join(l["text"].split())))
        elif not items and not re.fullmatch(r"(\w+\s?){2,4}", l["text"]) or "." in l["text"]:
            intro.append(l["text"])
    return head, join(intro), items


def parse_complexity(pdf, spec):
    head, lines = slice_lines(pdf, spec)
    intro, items, cur = [], [], None
    for l in lines:
        m = NUMBERED.match(l["text"])
        if m:
            cur = {"n": int(m.group(1)), "q": [m.group(2)], "opts": [], "ref": f"p{l['page']}"}
            items.append(cur)
        elif cur is None:
            intro.append(l["text"])
        elif l["bubble"]:
            cur["opts"].append(l["text"])
        else:
            cur["q"].append(l["text"])
    out = []
    for it in items:
        assert len(it["opts"]) == 3, f"G.{it['n']}: {it['opts']}"
        out.append((f"{it['ref']} G.{it['n']}",
                    f"<b>{join(it['q'])}</b><br />" + "\\".join(it["opts"])))
    return head, join(intro), out


PARSERS = {"questions": parse_questions, "grid": parse_grid, "single": parse_single,
           "textbox": parse_textbox, "rows": parse_rows, "complexity": parse_complexity}


# ---------------------------------------------------------------- package

FOLD = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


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


def extract(package):
    pdir = sources.PACKAGES / package
    manifest = yaml.safe_load((pdir / "manifest.yaml").read_text())
    rows, parts = [], []
    with pdfplumber.open(sources.path(manifest["sources"][0])) as pdf:
        for part_id, part_title, specs in SECTIONS[package]["parts"]:
            types = collections.OrderedDict()
            for spec in specs:
                if spec["kind"] == "skip":
                    slice_lines(pdf, spec)  # the markers must still be there
                    continue
                if spec["kind"] == "vocabulary":
                    head, intro_lines = slice_lines(pdf, {**spec, "end": "1. "})
                    sections = []
                    for num, name, n, items in vocab_tables(pdf, range(*spec["pages"][:1],
                                                                       spec["pages"][1] + 1)):
                        if len(items) != n:
                            raise SystemExit(f"{package} {num}. {name}: header says {n}, found {len(items)}")
                        cat = CATEGORY_IDS[name]
                        sections.append({"id": cat, "title": f"{num}. {name} ({n})"})
                        for it in items:
                            rows.append({"item_type": "word", "category": cat,
                                         "choices": spec["choices"], "definition": it["text"],
                                         "source_ref": it["ref"],
                                         "note": "set in a second copy of the font" if it["odd_font"] else ""})
                    types["word"] = {"id": "word", "type": spec["widget"],
                                     # TİGE-II has no lettered header here, only the part's
                                     "title": "" if head["text"] == part_title else header_title(head),
                                     "text": join(l["text"] for l in intro_lines
                                                  if not l["text"].startswith(("A.", "D."))),
                                     "sections": sections}
                    continue
                head, intro, items = PARSERS[spec["kind"]](pdf, spec)
                for k, item in enumerate(items, start=1):
                    ref, text, note = (item + ("",))[:3]
                    notes = [n for n in (note, "needs_rewording (interviewer wording)"
                                         if spec.get("rewording") else "") if n]
                    rows.append({"item_type": spec["type"], "category": spec["cat"],
                                 "choices": spec.get("choices", ""), "definition": text,
                                 "source_ref": ref, "name": spec.get("name"), "k": k,
                                 "scoring_category": (spec["scoring"][k - 1] if isinstance(spec.get("scoring"), list)
                                                      else spec.get("scoring", "")),
                                 "note": "; ".join(notes)})
                t = types.setdefault(spec["type"], {"id": spec["type"],
                                                    "type": spec.get("widget", "radiobutton"),
                                                    "title": "", "sections": []})
                if spec["kind"] == "textbox":
                    t["type"] = "textbox"
                if spec["kind"] == "textbox":
                    section = {"id": spec["cat"], "title": header_title(head) if spec.get("titled") else "",
                               "text": intro or ""}
                elif SECTION.match(head["text"]):
                    section = {"id": spec["cat"], "title": header_title(head), "text": intro}
                else:  # starts mid-section at an instruction paragraph: no title of its own
                    section = {"id": spec["cat"], "title": "", "text": join([head["text"], intro])}
                if spec.get("rewording"):
                    section["needs_rewording"] = True
                if not any(s["id"] == spec["cat"] for s in t["sections"]):
                    t["sections"].append(section)
            parts.append({"id": part_id, "title": part_title, "types": list(types.values())})

    apply_corrections(rows, manifest.get("corrections"))

    # item names (export column headers) and ids
    seen = collections.Counter()
    for n, r in enumerate(rows, start=1):
        if r["item_type"] == "word":
            base = code_name(r["definition"].split("/")[0]) or f"word_{n}"
        elif r.get("name"):
            base = r["name"]
        else:
            base = f"{r['category']}_{r['k']:02d}"
        name = base if not seen[base] else f"{base}_{r['category']}"
        while seen[name]:
            name = f"{name}_{seen[name] + 1}"
        seen[base] += 1
        seen[name] += 1
        r.update({"itemID": f"item_{n}", "item": name, "gloss": "", "uni_lemma": "",
                  "corrected_from": r.get("corrected_from", "")})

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
                if t["sections"]:
                    s = t.pop("sections")[0]
                    t["title"] = t["title"] or s.get("title", "")
                    t["text"] = s.get("text", "")
                    if s.get("needs_rewording"):
                        t["needs_rewording"] = True
            if not t.get("sections"):
                t.pop("sections", None)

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


if __name__ == "__main__":
    for p in sys.argv[1:]:
        sources.verify(p)
        extract(p)
