# CB Shortcuts — indexed labels for accepted button codes

**Historical experiment, superseded by CG1:** the macro-based table hid the literal button names from the existing source reader. The original literal table and lookup were restored; the measurements below do not describe current production. The source-reader contract and screen-size gate pass after restoration.

The existing ordered button declaration is now the single source for the
small code→label index table. Only the three label lookups in the read-only
value renderer use it. Existing choices come from the fixed defaults or
accepted button list; the configuration parser, assignment validation,
file representation, order, and save code remain unchanged. No appearance
or real user configuration changes. All test settings are fictional
read-only fixtures; no activation, reset, clearing or assignment.

```
D=$(mktemp -d)
git show e6922271:apps/shortcuts/shortcuts.c > "$D/before.c"
bash kernel/rocknix/tests/conformance/shortcuts-label-work/compare.sh . "$D/before.c"
rm -r "$D"
```

Actual native app entry, three resolutions, ten languages, default and
valid pre-supplied configuration. 960 exact paired full-panel observations
from 16 initial/navigation frames, plus 60 exact isolated first pictures.
Original fixture bytes retained. GCC coverage counts actual pad_of scan
condition evaluations and value callbacks separately (no guessed device
latency). Ordinary navigation conditions 33,420→0 across three sizes;
initial-only conditions 4,910→0. Value callback counts unchanged.
The compact 26-byte lookup is generated from the ordered declaration;
native production-flags object +20 bytes, data/BSS identical. No startup
allocation or new scan. Root independently reran the relocated script,
all comparisons exact, including the unchanged first-picture callbacks.
No hardware, gameplay or persistence operation tested.
