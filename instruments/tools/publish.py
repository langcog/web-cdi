"""Publish a package into the app (pipeline step 6): write the files webcdi/ loads.

From packages/<Package>/ it writes
  webcdi/cdi_form_csv/cdi_forms/[<Language>_<Form>].csv        items.csv, app columns only
  webcdi/cdi_forms/form_data/<Language>_<Form>_meta.json        meta.json, authoring-only keys dropped
  webcdi/cdi_forms/form_data/scoring/<Language>_<Form>_scoring.json   scoring.json (if present)
and registers the instrument and its family in webcdi/static/json/instruments.json
and instrument_families.json. Both registries are hand-formatted, so new records are
appended as text in the same style; an existing record must already match (the tool
stops rather than rewrite it).

The package stays the authoring source; rerun this after changing it. The manifest's
instrument: block supplies language, form, verbose_name, family, min_age, max_age and
optionally demographics (list of background_info files) and chargeable (default 0).

A new language also needs one-time app setup that this tool only checks for:
settings.LANGUAGES and LANGUAGE_DICT, a choice_set_<code> column (migration +
cdi_form_csv/choice_options.csv), a <Language>_no_demographics.json background form,
and a datepicker locale. See .claude/skills/webcdi/references/instruments-and-forms.md.

Usage: python publish.py PACKAGE [PACKAGE ...]
"""

import csv
import json
import re
import sys

import yaml

import sources

WEBCDI = sources.REPO / "webcdi"
APP_COLUMNS = ["itemID", "item", "item_type", "category", "choices", "definition", "gloss",
               "complexity_category", "uni_lemma", "scoring_category"]
AUTHORING_KEYS = {"needs_rewording"}  # meta.json keys the app doesn't use


def var_safe(s):
    return re.sub(r"[^0-9A-Za-z]+", "_", s).strip("_")


def strip_keys(obj):
    if isinstance(obj, dict):
        return {k: strip_keys(v) for k, v in obj.items() if k not in AUTHORING_KEYS}
    if isinstance(obj, list):
        return [strip_keys(v) for v in obj]
    return obj


def append_record(path, record, match):
    """Append `record` to a hand-formatted JSON list, or check an existing one."""
    text = path.read_text(encoding="utf8")
    existing = [r for r in json.loads(text) if all(r.get(k) == v for k, v in match.items())]
    if existing:
        if existing[0] != record:
            raise SystemExit(f"{path.name}: a record for {match} exists and differs; edit it by hand:\n"
                             f"  have {existing[0]}\n  want {record}")
        return "already registered"
    lines = ["\t{"] + [f"\t\t{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in record.items()]
    lines[-1] = lines[-1].rstrip(",")
    block = "\n".join(lines + ["\t}"])
    head, close = text.rstrip().rsplit("]", 1)
    assert not close.strip(), f"{path.name} does not end with ]"
    sep = ",\t" if "},\t{" in text else ",\n\t"  # the families file writes "},\t{"
    path.write_text(head.rstrip() + sep + block.lstrip("\t") + "\n]\n", encoding="utf8")
    json.loads(path.read_text(encoding="utf8"))  # still valid
    return "added"


def language_setup_gaps(language):
    gaps = []
    settings = (WEBCDI / "webcdi" / "settings.py").read_text(encoding="utf8")
    m = re.search(r'LANGUAGE_DICT = \{(.*?)\}', settings, re.S)
    code = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', m.group(1))).get(language) if m else None
    if not code:
        gaps.append(f'settings.LANGUAGE_DICT has no "{language}"')
    if f'("{language}")' not in settings.replace("_(", "("):
        gaps.append(f'settings.LANGUAGES has no "{language}"')
    if code:
        with open(WEBCDI / "cdi_form_csv" / "choice_options.csv", encoding="utf8") as f:
            header = next(csv.reader(f))
        col = "choice_set_" + code.replace("-", "_")
        if col not in header:
            gaps.append(f"choice_options.csv has no {col} column (and needs a migration)")
    if not (WEBCDI / "cdi_forms" / "form_data" / "background_info" / f"{language}_no_demographics.json").exists():
        gaps.append(f"no background_info/{language}_no_demographics.json")
    return gaps


def publish(package):
    pdir = sources.PACKAGES / package
    manifest = yaml.safe_load((pdir / "manifest.yaml").read_text())
    ins = manifest["instrument"]
    name = f"{var_safe(ins['language'])}_{var_safe(ins['form'])}"
    rel = {
        "csv_file": f"cdi_form_csv/cdi_forms/[{name}].csv",
        "json_data": f"cdi_forms/form_data/{name}_meta.json",
        "scoring_json": f"cdi_forms/form_data/scoring/{name}_scoring.json",
    }

    with open(pdir / "items.csv", encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    cols = [c for c in APP_COLUMNS if c in rows[0]]
    with open(WEBCDI / rel["csv_file"], "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    meta = strip_keys(json.loads((pdir / "meta.json").read_text()))
    (WEBCDI / rel["json_data"]).write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")

    record = {"language": ins["language"], "family": ins["family"], "form": ins["form"],
              "verbose_name": ins["verbose_name"], "min_age": ins["min_age"],
              "max_age": ins["max_age"], "csv_file": rel["csv_file"], "json_data": rel["json_data"]}
    if (pdir / "scoring.json").exists():
        (WEBCDI / rel["scoring_json"]).write_text((pdir / "scoring.json").read_text())
        record["scoring_json"] = rel["scoring_json"]
    if ins.get("demographics"):
        record["demographics"] = ins["demographics"]

    reg = append_record(WEBCDI / "static" / "json" / "instruments.json", record,
                        {"language": ins["language"], "form": ins["form"]})
    fam = append_record(WEBCDI / "static" / "json" / "instrument_families.json",
                        {"name": ins["family"], "chargeable": ins.get("chargeable", 0)},
                        {"name": ins["family"]})
    print(f"{package} -> {name}: {len(rows)} items; instrument {reg}; family {fam}")
    for g in language_setup_gaps(ins["language"]):
        print(f"   language setup missing: {g}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        publish(p)
