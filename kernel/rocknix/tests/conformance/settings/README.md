# BA2: ordinary settings examples

All names, inputs, and choices here are fictional. No game is launched.
The [card settings reference](../../../../../docs/reference/card-settings.md)
defines the file ownership and accepted ordinary formats.

## Executable-reader fixtures

`shortcut-cases.json` records the initial assignments and the expected
assignments after an explicit button operation. An absent file is the
ordinary default, not an empty malformed shortcuts record. The minimum
record has only Hold, and the maximum record gives all 11 actions distinct
buttons. The historical record is the exact bytes written by the ordinary
standalone Shortcuts executable built from
`927bb4fd454e49d5fad4b26cc6b837e856fd1b50`: open the app with no file, Down
to Save State, A to change, A to select the face button, then Back. It
uses the same text schema; it is earlier writer evidence, not evidence
of a changed schema.

- `shortcuts-minimum.txt`: Select is Hold, no optional action assigned.
- `shortcuts-maximum.txt`: All 11 assignments are distinct. Changing Save
  from A to X swaps Load to A; unrelated assignments stay the same.
- `shortcuts-history-927bb4fd.txt`: Earlier writer output, with Save on A.
  Changing Save to L1 swaps Load to A; other assignments stay the same.

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-settings.py
python3 -B kernel/rocknix/tests/test-conformance-settings.py --historical
```

The family adapter builds/runs the actual standalone app with the
existing file-backed panel and synthetic button pipe. Each normal case
opens and leaves without writing, applies one ordinary UI edit, verifies
all resulting assignments, and opens again without a write. The
historical option independently builds the pinned earlier app in a
temporary source tree and verifies its output bytes exactly. No private
program functions, text extraction from code, instruction counts, or
screen-coordinate layout are test assertions. The distinct opening
pictures are checked as an additional observation, not a fixed image
hash. Linux/native compiler required. No real provider input/game,
hardware buttons or saved settings are touched.

## Reference-only ordinary settings examples

These samples are not executable-read assertions yet. They cover
ordinary words and scoped records whose runtime owner requires an
integrated or dedicated safe external adapter.

| File under `ordinary-words/` | Destination under DATA `Bird/state/` | Meaning |
| --- | --- | --- |
| `language-empty` | language | Zero bytes, ordinary first/default choice (English). |
| `language-ja` | language | Menu language Japanese. |
| `recent-games-max` | recent-games | 36 visible recent entries, current maximum preference. |
| `haptics-step-ten` | haptics | Highest offered menu-vibration preference, not a hardware measurement. |
| `menu-sound` | menu-sound | Music rather than clicks. |
| `pictures` | pictures | Box art in rows. |
| `home-style` | home-style | Console systems on Home. |
| `home-tiles` | home-tiles | Ordered three root tiles and one fictional Game Boy system tile with non-ASCII display text. |
| `play-choices` | play-choices | Game Boy system chooses Gambatte/balanced/fastest; one fictional game inherits those fields and selects title-screen start. |
| `picture-look` | picture-look | Grid everywhere, one fictional non-ASCII pathname overrides frame with glow while retaining grid. |
| `perf-look` | perf-look | Small display everywhere; large display for the same fictional title. |

No tests in this family attempt to apply charge, display, controller,
network, or other hardware policy. The reference-only samples are not
counted as actual launcher reads, accepted non-ASCII UI rendering, or
integrated provider behavior.
