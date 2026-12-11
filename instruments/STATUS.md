# New-instruments campaign: status

> Drafted with Claude Opus 5.5 from the campaign's working sessions (Oct–Nov 2026). Not yet reviewed by the team.

This page is the single record of where each instrument stands and what has
been decided. Update it in the same PR as the work it describes. Discussion
happens in Slack #cdi-team; when something is decided there, copy the
decision here with its date.

## Status by instrument

Stages: **sourced** (files in the Drive folder) → **extracted** (package in
`packages/`) → **validated** (checks + LLM QA pass) → **reviewed** (native
speaker + Advisory Board sign-off, recorded in the manifest) → **published**
(copied into `webcdi/`, PR merged, on staging) → **live**.

| Instrument | Stage | Next step | Notes | Decision questions |
|---|---|---|---|---|
| English (New Zealand) short form | extracted, validated | **human review** publish into `webcdi/` and test end to end | US L2A + 6 NZ substitutions; reuses L2A itemIDs; 16–30 mo | 1. Export column names: keep `word_1`…`word_100`, or reuse the US L2A code names (`baa_baa`…) so the two forms' downloads line up? **latter**<br>2. Background questionnaire: the US one asks for zip codes and US race categories. Use the "no demographics" variant, or build an NZ version? (asked 2026-10-12, unanswered) **for now just set the demographics to be for the place, not international/interoperable (bigger feature saved for later); for demographic questions, if a non-eng question gets same info as one in eng, just use the eng version and translate it and let them complain** <br>3. Confirm the 16–30 mo age range, and record who granted permission (MB8 tracker: approved 2026-07-13) and the citation. |
| Turkish WG/WS (TİGE-I/II) | extracted (branch `add-instrument/turkish`) | second, independent reading of the page images; Wordbank word-by-word check | packages `Turkish_WG` (522 items, 8–16 mo) and `Turkish_WS` (759 items, 16–36 mo) from the PDF text layer; word counts match every category header and Wordbank (418/711); stopping rule dropped; TİGE-II complexity keeps its third answer ("Hiçbirini demiyor") as a new choice set | 1. Item names (export column headers, can't change once data is collected): the Turkish word in ASCII (`elbise`, `ogretmen`)? Folding merges different words, which then get a category suffix: su/şu, kuş/küs, duş/düş, köy/koy.<br>2. TİGE-II Part II E–G are worded for an interviewer reading to the mother ("Şimdi size … okuyacağım", "annenin cevabı"). Who rewrites them for parents?<br>3. Yes/no questions use the app's "no; yes" set, so they show Hayır / Evet, the reverse of the printed Evet / Hayır. OK, or add a "yes; no" set?<br>4. Gestures B.8 ("Annenin söylediği diğer oyunlara katılır. Belirtiniz___") has a write-in line. Drop it, or add a text box?<br>5. TİGE-II C ("Çocuğunuz sözcüklere ek takmaya başladı mı?") has no English counterpart; it's a second item on the combining page. OK?<br>6. Citation.<br>7. Interface: translate Web-CDI into Turkish (~400 strings), or use English? |
| Swedish WG/WS/CDI-III | sourced | extract (PDF) | clean text layer; Wordbank has WG/WS (385/710 vs forms' 382/711); **CC BY-NC-ND: this is ok because we're not changing** | 1. Permission in writing: the 2026-10-09 decision says it covers web adaptation, but who granted it, and when? Do typo fixes count as derivatives under "ND"? Citation?<br>2. All three forms, including CDI-III?<br>3. Item counts: which are right, the forms' 382/711 or Wordbank's 385/710? Align itemIDs with Wordbank?<br>4. Interface: Swedish translation, or English?<br>5. Background questionnaire, age ranges, and whether to load Swedish norms as benchmarks. |
| Serbian WG/WS, Ekavian + Ijekavian | sourced | extract (PDF) | clean Latin text; not in Wordbank; dialects differ in some items | 1. Permission from the authors (Anđelković, Ševa, Savić, Tutnjević) to host both dialect versions? Citation?<br>2. Publish Ekavian and Ijekavian as separate instruments?<br>3. Interface: Serbian translation, or English?<br>4. Background questionnaire. |
| English (Australian) | sourced | assess | long form as an xlsx item table + short form in a paper supplement (Word file with item tables, so no PDF extraction needed) + Kalashnikova et al. 2016 article; Wordbank has the WS long form | 1. Long form, short form, or both?<br>2. Permission and citation (Kalashnikova et al. 2016)?<br>3. Background questionnaire: Australian version, or "no demographics"? |
| Bulgarian WG/WS + short form | sourced | add to plan (#cdi-team) | adaptation 2012, v2.1; clean Cyrillic text layer (WG 10 pp, WS 10 pp, short form 3 pp, a Words & Sentences form); plus 2 pp of additional background questions in Bulgarian and English; no permission recorded | 1. Is Bulgarian part of this campaign?<br>2. Which forms: WG, WS, short form?<br>3. Permission and citation?<br>4. Use the additional background questions?<br>5. Interface: Bulgarian translation, or English? |
| Cantonese WG/WS | sourced | needs a text source | WG: Traditional Chinese, but the font doesn't map, so the text can't be extracted; WS: scanned book pages, no text layer; both marked "版權所有 © Copyright reserved"; ask for Word files or plan OCR with a double check | 1. Permission, given "Copyright reserved"? Citation?<br>2. Can we get the original Word files, or OCR with Cherrie (Cantonese reader) resolving disagreements?<br>3. A second Cantonese reader for the sign-off sample?<br>4. Interface: Cantonese translation, or English? |
| Mandarin (Putonghua) WG/WS | sourced | needs a text source | Simplified Chinese; scanned book pages, no text layer; marked "版权所有 © Copyright reserved"; ask for Word files or plan OCR with a double check | 1. Permission, given "Copyright reserved"? Citation?<br>2. Original Word files, or OCR? Who reviews?<br>3. Simplified only, or a Traditional version too?<br>4. Interface: Mandarin translation, or English? |
| Wolof short forms A/B | sourced | answer the decision questions (#cdi-team) | in-house adaptation (Marchman, Weber, Diop, 2012–13); Word docs; A: 105 words, 20–30 mo; B: 110 words, 20–44 mo; designed for examiner-read administration with yes/no/don't know; 3 Form A items fit the Rasch model poorly (Weber et al. 2018, J Child Lang); no permission recorded | 1. Start working on it? Do MB8 or the Advisory Board need it?<br>2. Form A, B, or both?<br>3. Both forms are designed to be read aloud by an examiner. Adapt them for parents to fill in, or support examiner entry? Keep "I don't know"?<br>4. Do co-developers Ann Weber and Yatma Diop agree? |
| Hindi WS | blocked | wait for a Word version | PDF uses a pre-Unicode font; Virginia has asked the developers | — (waiting on the developers) |
| Arabic | not ready | get form details from Mike | Drive folder "Arabic-need form info from MF" is empty | 1. Which forms, and where are they? |
| Other NZ lists (Te Reo Māori, Cantonese, Mandarin simplified/traditional, Samoan, Tongan) | dropped | — | xlsx files still in the Drive folder; see the 2026-10-12 decision | — |

Table checked against the Drive folder (local copy in `forms/`) on 2026-12-03.

## Decisions
- **2026-12-03 (Virginia, Mike, Cherrie):**
  - priority list: serbian
  - All the forms gave us permission and we're not changing content so don't have to worry about license (but ask in slack if we're making some kind of change)
  - wolof is ok don't have to change it to be parent-fillable/verbally administered; demographics: for now just set the demographics to be for the place, not international/interoperable (bigger feature saved for later)
  - for demographic questions, if a non-eng question gets same info as one in eng, just use the eng version and translate it and let them complain, take out zipcode and ethnicity for non-US forms, use local currency for income question
  - instrument names are opaque and flat hierarchy → just change the instruments page UI to be hierarchical (american eng > eng-short, eng-long), add some kind of short description?
  - nz-eng same level as american-eng, aus-eng, etc (dialect = lang)
  - drop all non-ready-to-gos
  - bulgarian ok (use superset of the eng and bulgarian demographics form, with eng version as primary)
  - virginia making mockup of hierarchy of languages and their more informative labels

- **2026-10-09 (Virginia, Mike):** Serbian forms are final; ignore "pilot".
  Turkish: adapt as standalone parent-report WG/WS and drop the stopping
  rules. Swedish: the existing permission covers web adaptation. Hindi waits
  for a Word version.
- **2026-10-12 (#cdi-team):** host the **NZ English short form only**, age
  range 16–30 months. The other NZ lists (Te Reo Māori, Cantonese, Mandarin
  simplified/traditional, Samoan, Tongan) are dropped. Their extraction, QA
  flags and documented corrections are kept out of this public repo (no
  recorded permission to publish them); Mike has them on a local branch if
  Mandarin/Cantonese short forms are revisited. MB8 may instead use the
  Texas team's forthcoming forms (needed Feb/Mar 2027).
  Note: only the Te Reo list was a translation of NZ English; the others
  were language-specific lists.
- **2026-10-12:** typo fixes to live instruments confirmed by Virginia and
  merged (#666): US short forms (show→shoe, raisin→rain), Argentine Spanish
  (adiós), Dutch (fruitsap, pistolet, sleutel). Item code names (export
  column headers) were deliberately left unchanged.
- **LLM QA (2026-10):** run both Gemini models and give reviewers the union of
  flags. On 141 injected faults in five live instruments, gemini-3.8-flash
  caught 135 and gemini-3.1-pro-preview 136, but Pro found about twice as
  many real errors already in the live forms (`calibration/`). Flags are
  advisory; nothing changes without a person.

## Open questions

Questions about a single instrument are in the table's "Decision questions"
column; questions that cut across instruments are here.

- **Live typos awaiting a native speaker:** Korean WS 떄려→때려, 뺴앗아→빼앗아;
  Hebrew WS קלמטינה→קלמנטינה, עיין→עין; Quebec French WS "pinnote"→"pinotte".
  The calibration also found English-gloss errors in Dutch WS and a misspelled
  itemID (`itme_445`); see `calibration/*_untouched_flags.csv`.
- **Interface language for new languages:** each new UI language means about
  400 interface strings plus a background questionnaire (see
  `.claude/skills/webcdi/references/instruments-and-forms.md`). Decide per
  language whether to translate fully; MB8's tracker lists proofreaders.
