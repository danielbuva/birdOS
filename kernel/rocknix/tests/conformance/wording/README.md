# CK: direct wording review (host source analysis)

The [wording policy](../../../../../docs/WORDING.md) names the established
labels, ordinary sentences and the nominal 51-letter help line. The
[existing inventory](../../../../../tools/words.py) reports all candidate
strings from a maintained list of source files. Its pending list and
generator's menu fit and glyph checks remain the existing gates.

Run this complementary audit from the root:

```sh
python3 -B tools/wording-audit.py
python3 -B tools/wording-audit.py --json
python3 -B kernel/rocknix/tests/test-conformance-wording-audit.py
```

The JSON gives exact English keys, file and line locations, and per-app
counts for direct literal UI calls in 17 native applications. It counts
only the declared text argument positions of documented kit calls, joins
adjacent C string literals, and ignores dynamic expressions and comments.
It can see mixed-case single words missed by the broad text heuristic.
In particular, six files with direct screen calls are outside the existing
inventory: `apps/guide/guide-find.h`, `apps/guide/guide-pages.h`,
`apps/playtime/code.h`, `apps/playtime/cover.h`,
`apps/terminal/terminal-help.h` and `apps/tv/app.c`.

For each language, a direct English key missing from both its screen
catalog and the invariant list is a fallback **candidate**; this is not
proof that the call was reached. A short identical English menu/app label
whose translations differ is a terminology **review candidate**, not an
error: menu labels may be shorter or context-specific. Case alone does
not flag a difference. Help widths are the nominal 51-cell rule on
literal `kit_help` arguments (wide glyphs count twice). The two narrow
layouts can split a line; actual clipping requires a picture. Rows without
a direct call are not declared unused: dynamic strings, tables and other
owners' screens can still refer to them.

## January 2 source checkpoint (07aee266)

225 distinct key candidates, no exact retired English phrase from the
unambiguous Before/After pairs in WORDING on the audited menu or calls.

| Language | Missing direct keys | Wide help candidates | Shared-label differences |
| --- | ---: | ---: | ---: |
| English | — | 1 | — |
| German | 19 | 1 | 3 |
| Spanish | 18 | 0 | 2 |
| French | 19 | 1 | 2 |
| Italian | 19 | 1 | 0 |
| Japanese | 19 | 0 | 5 |
| Korean | 19 | 0 | 3 |
| Brazilian Portuguese | 18 | 1 | 2 |
| Russian | 19 | 1 | 3 |
| Simplified Chinese | 19 | 0 | 2 |

These counts are a historical checkpoint, not fixed acceptance limits.
TV alone contributes 10 missing direct keys in Spanish/Portuguese, 11
in the other seven translations. The Calendar help text is 52 nominal
cells in English, and 52–63 cells in the five reported translations;
the normal narrower layouts may wrap it, so there is no clipping claim.
For words like English FILES, the menu might choose Spanish TÍTULOS
while an app uses ARCHIVOS. They need context, not an automatic global
replacement.

The fixture exercises ordinary positive source extraction and validates
deterministic generation, all nine catalog pairings, location/count
consistency and a documented policy pair. It does not test a malformed
file, write language packs, change stored keys or judge translations.
Native review and rendered-screen fit remain separate work.

## Follow-up: exact Guide/Search labels (a8343597)

Nine language-specific commits reuse existing catalog/menu vocabulary for
ordinary `Guide`, `Search` and (where absent) `SEARCH` keys. No previous
translation was replaced. The exact-key fallback total fell from 169 to
144: 16 per reviewed non-English language. All 36 generated title/search
key checks across Spanish and the other eight locales passed, as did
`test-screen-words.py` with the original glyph requirements. The remaining
terms and nominal widths still need context and rendered review; no
native-speaker or physical-screen claim is made.

The next-program follow-up (3bc21487) reuses the existing translated `NEXT `
prefix in each of nine languages for the TV format `NEXT: %s`. The original
prefix, placeholder and a fictional title are checked through the generated
language package. All nine checks and the original glyph test passed, leaving
135 direct fallback candidates (15 per language). Those remaining phrases
need context-specific translation, not substitution from unrelated words.
