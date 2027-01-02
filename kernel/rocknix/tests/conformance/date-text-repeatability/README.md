# Date text generation reproducibility (CF2)

**Host, verified:** `tools/generate-date-text.py` was run twice
in independent copied roots with input mtimes and SOURCE_DATE_EPOCH
946684800 / 1577836800, PYTHONHASHSEED 17 / 393, C locale and UTC.
Only five files are needed: the date generator, shared menu parser
and encoder source, menu metadata, date locale metadata, and glyph
table. The theme tree and all other look/theme files were absent.
The generator's own `--check` passed in each root.

Both newly generated headers and the checked-in
`launcher/date-text.generated.h` match exactly, 12,504 bytes,
mode 0644, SHA256
`0811f21bcc0853c83ef681754c2d12548df66ddf79935fee58130bfacace9045`.
No first differing byte and no production correction. This covers
the ten date locales, not runtime rendering or clock behavior.
No clock settings, actual user data, boot, firmware, or
device paths were used.

The existing generated repeatability gate now tests date text
independently of the optional pinned zone-table input:

```sh
python3 kernel/rocknix/tests/test-conformance-generated-repeatability.py --date-only
```
