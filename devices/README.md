# Other handhelds

The RG34XX-SP is birdOS's device: its facts are in
[`bird-device-contract.tsv`](../bird-device-contract.tsv) and its build passes nothing
extra. A folder here is another handheld, chosen when the program is built. Nothing is
decided while it runs.

- `device.tsv`: only the lines of the contract that differ.
- `bird-device-contract.h`, `theme.generated.h`: made by `tools/device/screen.py`, which also
  writes the menu's background picture (`--base`). Build the menu with
  `-DBIRD_CONTRACT_HEADER='"../devices/NAME/bird-device-contract.h"'` and
  `-DBIRD_THEME_HEADER='"../devices/NAME/theme.generated.h"'`.

A 640x480 screen is as high as ours, so the default menu is the middle of the 720 one.

| Folder | State |
| --- | --- |
| `rg35xxsp` | First pass. The default menu draws at 640x480 on a computer. No device tree for birdOS, no card build, never on a handheld. Not done: looks, apps, the pages of other programs, Scraper pictures for the narrower panel. |
