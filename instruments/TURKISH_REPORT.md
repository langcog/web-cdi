# Turkish (TİGE-I / TİGE-II): how it was added and tested

- **Turkish Sözcükler ve Jestler:** TİGE-I, the counterpart of Words and
  Gestures, 8–16 months, 522 items.
- **Turkish Sözcükler ve Dilbilgisi:** TİGE-II, the counterpart of Words and
  Sentences, 16–36 months, 759 items.

Inside the app and the package folders they keep the IDs `Turkish_WG` and
`Turkish_WS`, because the form code (WG/WS) decides which instructions and
page logic a form gets.

Branch: `add-instrument/turkish`.

To run it yourself, see
[TESTING_TURKISH.md](TESTING_TURKISH.md).

## 1. Extraction

- **Source:** the two TİGE PDFs in the Drive folder (*Ready to go/Turkish*).
  They have a real text layer (they aren't scans), so the text was read
  directly, with no OCR.
- **Script:** [tools/extract_tige.py](tools/extract_tige.py) reads the text with
  `pdfplumber`. A table in the script lists every section: its pages, start and
  end markers, kind (questions, grid, vocabulary, complexity…) and answer
  options. It writes `packages/Turkish_W?/items.csv`, which records the page
  each item came from, and `meta.json`.
- **Vocabulary tables:** columns are found from the positions of the answer
  bubbles. The script stops if a category's word count differs from its
  printed header count, and every category matches. Totals are 418 (WG) and
  711 (WS), the same as Wordbank's.
- **Wording:** items keep the printed wording. The deliberate changes are
  listed under `decisions` in each manifest, for example removing the "____"
  underscores from write-ins and placing TİGE-II C on the combining page.
  After manual QA of TİGE-II, the "B."/"C." headings were removed from the
  combining and suffix questions (they're already the section titles), and
  the word-form examples were separated with " · ".

## 2. Checks before the app

| Check | Result |
|---|---|
| `validate.py` (structure, choice sets, item types against `meta.json`) | 0 errors in both packages |
| Second, independent reading of the page images (`image_reading.py`, Gemini) | WG 518/520 and WS 775/782 lines agree. Every difference was checked: Gemini misread "Şıışşt", and the rest are deliberate structural choices. No extraction errors. |
| LLM item QA (`qa_package.py`) | WG 0 flags. WS 1 flag ("Bant (plaster)", probably fine), left for the Turkish reviewer |
| Wordbank, word by word (`wordbank_compare.py`) | All 418 WG words match. WS: all 711 match, with three kinds of explained difference: the 56 FİİLLER-II verbs are filed under `action_words` in Wordbank (we keep the printed split as `action_words_2`); Wordbank adds notes to words with two meanings, e.g. "At (animal)"; and Wordbank's `item_367` has no definition, which is our "Yenge" (last word of the people column). Results in `qa/wordbank_compare.csv`. |

## 3. Putting it in the app

- **[tools/publish.py](tools/publish.py)**, a new generic step, copies a
  package's items, meta and scoring into `webcdi/` and registers it in
  `instruments.json` and `instrument_families.json` (family "Turkish Long").
- **Scoring:** `scoring.json` follows English WG/WS. *Substitution* (WG F) and
  *Suffix Use* (WS C) are scored separately, so the English-style totals stay
  comparable. There are no norms or percentiles.
- **Language setup:**
  - Turkish added to `settings.LANGUAGES`;
  - a `choice_set_tr` column with the Turkish answer labels (migration 0097);
  - the Turkish date picker;
  - `word_categories.csv` columns for the summary graph, plus a row for
    FİİLLER-II, without which the summary page crashed.
- **Turkish interface text and background questionnaire:**
  - `locale/tr` translates the 310 strings parents see.
  - `Turkish_Split.json` is the English questionnaire with the same questions,
    translated. The content is unchanged for now: dollars, pounds, zip code and
    ethnicity are still there.
  - The instruction pictures have Turkish speech bubbles, redrawn from the
    English images.

  All of this is a **draft** and needs a Turkish speaker's review.
- **Complexity labels (shared code):** a complexity item with a bold question
  now shows only the question as its label. Before, the answer options were
  also repeated as raw text under it. This changes Dutch WS too and has its
  own test (`cdi_forms/tests/tests_views/complexity_labels.py`).
- **Automated tests:** the full app suite (547 tests) passes. The counts in the
  loader tests were updated for the new forms. A scripted run filled in every
  item of both forms and checked that every page renders, the form submits,
  and the scores and downloads work.

## 4. Manual testing (Cherrie, 2026-12-14/15)

Each form was filled in on the local site with a planned answer pattern. The summary page, the item CSV and the summary CSV were then compared with the expected scores.

Answers are saved as each one is clicked, so going through the pages and submitting also tested saving.

### Turkish Sözcükler ve Jestler (TİGE-I)

| Score | Expected | Got |
|---|---|---|
| First Signs / Phrases | 2 / 5 | 2 / 5 |
| Imitation / Labeling | 1 / 0 | 1 / 0 |
| Words Understood / Produced | 5 / 2 | **8** / 2 |
| First / Games / Early Gestures | 6 / 3 / 9 | 6 / 3 / 9 |
| Object / Parent / Adult / Later Gestures | 2 / 1 / 0 / 3 | 2 / 1 / 0 / 3 |
| Total Gestures / Substitution | 12 / 1 | 12 / 1 |

Words Understood was 8 because three words in *Oyunlar ve rutinler* (Aferin, Alo, Ayıp) were saved as "understands" by accident. The score matches the saved answers. The summary graph matched too: sounds 50% understood and 20% said, games and routines about 10%.

### Turkish Sözcükler ve Dilbilgisi (TİGE-II)

| Score | Expected | Got |
|---|---|---|
| Total Produced (4 in sounds + 1 in FİİLLER-II) | 5 | 5 |
| How Children Use Words | 2 | 2 |
| Word Endings 1 | 3 | **1** |
| Combining / Suffix Use | 1 / 0 | 1 / 0 |
| Word Forms Nouns / Verbs / Total | 1 / 3 / 4 | 1 / 3 / 4 |
| Complexity | 2 | 2 |
| Combination Examples 1–3, other examples (text) | as typed | as typed |

Word Endings was 1 because only one "Bazen" (sometimes) was saved on that page. The score matches the saved answers. Every answer appeared in the item CSV under its item with the expected value (`produces`, `sometimes`/`often`/ `not yet`, `simple`/`complex`/`neither`, typed text).

**Conclusion:** on both forms, answers are saved as given, and every score is computed correctly from the saved answers.

## 5. Still open before going live

- Turkish speaker review: TİGE-II E–G, the one QA flag, the interface
  translation, the background questionnaire, and the speech-bubble words.
- Team decisions listed in STATUS.md: item naming, rewording E–G for parents,
  citation, interface language, and localising the questionnaire.
- Fill the empty `gloss` and `uni_lemma` columns from Wordbank's matches (all but Yenge have one).
- Smaller things:
  - the language names in the "other languages" list are still English;
  - the combination-example boxes always show, whereas in English they only
    appear after "Combining" is answered.
