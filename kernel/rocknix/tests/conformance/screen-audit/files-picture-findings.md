# Files and Game Picture — BF3 native host capture

Command (choose a fresh disposable output directory):

```sh
python3 -B kernel/rocknix/tests/conformance/screen-audit/root-files-picture.py --out /tmp/bird-files-picture-audit
```

The native standalone programs use the existing public file-panel/button interface
and generated language files. Each app was captured in ten languages (en, de, es,
fr, it, ja, ko, pt, ru, zh) and three actual geometry contracts (720×480,
640×480, 720×720). Files: 7 captures per combination (root, ROMS, Alpha,
options, and each Back). Game Picture: 8 captures per combination (system list,
all-system settings, integer scaling and smoothing selections, Back, GB scope,
its settings, Back). All 450 captures were nonzero and stable, every button
changed the visible frame, both programs exited normally; all original fixture
files remained identical. No file operation or value-changing button selected.

Visual review of full-size contact sheets covered all 300 distinct
route/geometry/language frames (110 initially reviewed and 190 in a second
independent review); the other 150 return screenshots were byte-identical
to earlier corresponding states. No confirmed clipped/overlapping/off-screen
label was found in these particular captures. The English scoped SCREEN
EFFECT inherited value moves to a smaller second line at the narrow
geometry; it remains visible. At both 720 widths it fits.

Separate observed localization gaps, not clipping: Files' options show
Copy / Move / Rename / Delete and the free-space suffix and English month abbreviation in English even
with a non-English breadcrumb and localized New folder; verified in
all three geometries. Picture's all-system settings title uses English
ALL SYSTEMS despite the preceding localized system-list row; observed
at every tested geometry across all nine translations. These are findings,
not source changes. Do not infer a translation error for literal fixture
folder names or the GB and SNES system identifiers.

The screenshot files and JSON route inventory are generated, not stored in
Git. This is a bounded route audit, not full UI coverage or automated
all-language text recognition; additional dialog states, write actions,
per-game choices, physical presentation and scrolling remain outside the visual finding list.
