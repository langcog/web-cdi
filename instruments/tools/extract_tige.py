"""Prototype: read TİGE vocabulary tables by geometry and check against header counts."""
import collections
import re
import sys

import pdfplumber

BUBBLE = "О"  # the answer bubbles are Cyrillic capital O
HEADER = re.compile(r"^\s*(\d+)\.\s*(.+?)\s*\(\s*(\d+)\s*\)")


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


def vocab_tables(path, pages):
    with pdfplumber.open(path) as pdf:
        for pno in pages:
            page = pdf.pages[pno - 1]
            for t in page.find_tables():
                x0, top, x1, bottom = t.bbox
                head = page.crop((x0, top, x1, t.rows[0].bbox[3])).extract_text() or ""
                m = HEADER.match(head)
                if not m:
                    continue
                bubbles = [c for c in page.chars if c["text"] == BUBBLE
                           and top <= c["top"] <= bottom]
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
                        if not chars:
                            continue
                        text, fonts = cell_text(chars)
                        body = collections.Counter(c["fontname"] for c in page.chars
                                                   if c["text"] != BUBBLE).most_common(1)[0][0]
                        odd = [f for f in fonts if f != body]
                        items.append({"page": pno, "col": col + 1, "row": r, "text": text, "bold": odd})
                yield int(m.group(1)), m.group(2), int(m.group(3)), items


if __name__ == "__main__":
    path, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    out = sys.argv[sys.argv.index("--csv") + 1] if "--csv" in sys.argv else None
    rows = []
    total = 0
    for num, name, n, items in vocab_tables(path, range(first, last + 1)):
        for i in items:
            rows.append({"category_no": num, "category": name, "header_count": n,
                         "item": i["text"], "page": i["page"], "col": i["col"], "row": i["row"],
                         "note": "set in a second copy of the font" if i["bold"] else ""})
        ok = "ok" if n == len(items) else "MISMATCH"
        total += len(items)
        bold = [i["text"] for i in items if i["bold"]]
        print(f"{num:2d}. {name:40s} header={n:3d} found={len(items):3d} {ok}"
              + (f"  bold={bold}" if bold else ""))
        if "-v" in sys.argv:
            print("     ", " | ".join(i["text"] for i in items))
    print("total", total)
    if out:
        import csv
        import pathlib
        pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print("wrote", out, len(rows), "rows")
