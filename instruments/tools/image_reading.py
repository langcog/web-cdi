"""Second, independent reading of a PDF instrument's pages, compared with its items.csv.

Pipeline step 2 asks for two independent extractions of every PDF, with their
disagreements going to a person. The first is the package's own extractor (the
text layer, or OCR for scans). This tool is the second: it draws each page as an
image and has Gemini transcribe the items it sees, without access to items.csv,
then compares the two readings page by page.

Works for any package whose source is a PDF and whose items.csv source_ref values
start with the page, "p<N>" (e.g. "p4 c2 r7", "p9 A.3"). Spreadsheet and Word
sources are read directly and need no image reading.

Matching ignores order (a model may read a table across rather than down): first
exact matches after folding (Unicode NFKC, quote and dash styles, spacing), then the
closest remaining pairs. Items whose definition holds several printed sentences
("<b>question</b><br />a\\b\\c", as in complexity items) are compared sentence by
sentence. Each unit ends up as one of:

  agree     same text in both readings
  minor     differs only in case, punctuation or spacing
  differs   paired with a similar but different transcription
  missing   in items.csv, not found in the image reading
  extra     in the image reading, not in items.csv

Everything except "agree" goes to a reviewer, who checks the page image. Real
extraction errors are fixed in the extractor; errors printed in the form go in the
manifest's corrections: list. The model reading is never copied into items.csv.

Page images are cached under instruments/.cache/pages/<Package>/ (gitignored: they
are copies of licensed forms); model responses are cached by llm.py. The report is
written to packages/<Package>/qa/image_reading.csv.

Usage: python image_reading.py PACKAGE [PACKAGE ...] [--dpi 200]
"""

import argparse
import collections
import csv
import difflib
import re
import unicodedata

import pdfplumber
import yaml

import llm
import sources

CACHE = sources.REPO / "instruments" / ".cache" / "pages"
PAGE_REF = re.compile(r"^p(\d+)\b")
PAIR_MIN = 0.6  # similarity below which two leftovers are reported separately

SCHEMA = {
    "type": "object",
    "properties": {
        "headers": {"type": "array", "items": {"type": "string"}},
        "items": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headers", "items"],
}

PROMPT = """This is one page of a {language} parent-report questionnaire about a child's
language (a MacArthur-Bates CDI adaptation).

Transcribe, exactly as printed:
- "headers": every section or category heading on the page, including any number and
  any count in brackets.
- "items": every item a parent responds to, in reading order. That is each word or
  phrase in a checklist (for a table, read down each column, then the next column),
  each numbered question or statement (without its number), each row of examples
  answered with a single mark, and each sentence a parent chooses between when the
  answers are printed sentences.

Do not include answer labels or column headings (for example yes/no, never/sometimes/
often, understands/says), answer circles or boxes, page headers and footers,
instructions, or blank lines for writing. Copy each item character for character,
including diacritics, punctuation, slashes, brackets and quotation marks. Do not
correct, normalise or translate anything; if something is hard to read, give your
best reading."""


def fold(t):
    t = unicodedata.normalize("NFKC", t)
    t = re.sub(r"[“”„‟«»″]", '"', t)
    t = re.sub(r"[‘’‚‛′]", "'", t)
    t = re.sub(r"[‐‑‒–—]", "-", t)
    return re.sub(r"\s+", " ", t).strip()


def loose(t):
    """Fold further: lower case, no punctuation or spaces (for "minor")."""
    return re.sub(r"[\W_]+", "", fold(t).casefold())


def units(definition):
    """A definition as the printed sentences it contains."""
    text = re.sub(r"<br\s*/?>|</b>", "\\\\", definition)
    text = re.sub(r"<[^>]+>", "", text)
    return [u.strip() for u in text.split("\\") if u.strip()]


def render(pdf, package, pno, dpi):
    path = CACHE / package / f"p{pno:02d}_{dpi}dpi.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf.pages[pno - 1].to_image(resolution=dpi).save(path)
    return path


def compare_page(ours, theirs):
    """ours: [(itemID, text)], theirs: [text] -> report rows."""
    rows = []
    left = list(ours)
    pool = collections.Counter(fold(t) for t in theirs)
    raw = {fold(t): t for t in theirs}
    rest = []
    for iid, t in left:                                  # 1. exact after folding
        k = fold(t)
        if pool[k]:
            pool[k] -= 1
            rows.append((iid, "agree", t, raw[k], 1.0))
        else:
            rest.append((iid, t))
    theirs_left = [raw[k] for k, n in pool.items() for _ in range(n)]
    loose_pool = collections.defaultdict(list)
    for t in theirs_left:
        loose_pool[loose(t)].append(t)
    rest2 = []
    for iid, t in rest:                                  # 2. only case/punctuation
        cand = loose_pool.get(loose(t))
        if cand:
            other = cand.pop()
            theirs_left.remove(other)
            rows.append((iid, "minor", t, other, 1.0))
        else:
            rest2.append((iid, t))
    pairs = sorted(((difflib.SequenceMatcher(None, fold(t), fold(o)).ratio(), i, j)
                    for i, (_, t) in enumerate(rest2) for j, o in enumerate(theirs_left)),
                   reverse=True)
    used_i, used_j = set(), set()
    for r, i, j in pairs:                                # 3. closest remaining pairs
        if r < PAIR_MIN:
            break
        if i in used_i or j in used_j:
            continue
        used_i.add(i)
        used_j.add(j)
        iid, t = rest2[i]
        rows.append((iid, "differs", t, theirs_left[j], round(r, 2)))
    for i, (iid, t) in enumerate(rest2):
        if i not in used_i:
            rows.append((iid, "missing", t, "", ""))
    for j, o in enumerate(theirs_left):
        if j not in used_j:
            rows.append(("", "extra", "", o, ""))
    return rows


def run(package, dpi):
    pdir = sources.PACKAGES / package
    manifest = yaml.safe_load((pdir / "manifest.yaml").read_text())
    src = next((s for s in manifest["sources"] if s["path"].lower().endswith(".pdf")), None)
    if src is None:
        raise SystemExit(f"{package}: no PDF source; image reading is for PDFs only")
    language = manifest["instrument"]["language"]
    with open(pdir / "items.csv", encoding="utf8") as f:
        items = list(csv.DictReader(f))

    by_page, unchecked = collections.defaultdict(list), []
    for r in items:
        if not r["definition"].strip():
            continue  # text boxes: nothing printed to compare
        m = PAGE_REF.match(r.get("source_ref", ""))
        if not m:
            unchecked.append(r["itemID"])
            continue
        for u in units(r["definition"]):
            by_page[int(m.group(1))].append((r["itemID"], u))

    report, totals = [], collections.Counter()
    with pdfplumber.open(sources.path(src)) as pdf:
        for pno in sorted(by_page):
            png = render(pdf, package, pno, dpi)
            parsed, meta = llm.ask_json("page_compare", PROMPT.format(language=language),
                                        SCHEMA, images=[(png.read_bytes(), "image/png")])
            rows = compare_page(by_page[pno], parsed["items"])
            counts = collections.Counter(s for _, s, *_ in rows)
            totals.update(counts)
            print(f"{package} p{pno:<3d} ours={len(by_page[pno]):3d} image={len(parsed['items']):3d}  "
                  + "  ".join(f"{k}={counts[k]}" for k in ("agree", "minor", "differs", "missing", "extra")
                              if counts[k]))
            report += [{"page": pno, "status": s, "itemID": iid, "items_csv": a, "image_reading": b,
                        "similarity": sim, "model": meta["model_version"]} for iid, s, a, b, sim in rows]

    order = {"differs": 0, "missing": 1, "extra": 2, "minor": 3, "agree": 4}
    report.sort(key=lambda r: (order[r["status"]], r["page"]))
    out = pdir / "qa" / "image_reading.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(report[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(report)
    n = sum(totals.values())
    print(f"{package}: {n} units on {len(by_page)} pages; "
          + ", ".join(f"{k} {totals[k]}" for k in order if totals[k])
          + (f"; {len(unchecked)} items without a page in source_ref: {unchecked[:5]}" if unchecked else ""))
    print(f"   wrote {out.relative_to(sources.REPO)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("packages", nargs="+")
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args()
    for p in args.packages:
        sources.verify(p)
        run(p, args.dpi)
