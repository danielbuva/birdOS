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
| `rg35xxsp` | First pass. The default menu draws at 640x480 on a computer, and `tools/device/tree.sh` builds its device tree. No kernel or card build, never started. Not done: looks, apps, the pages of other programs, Scraper pictures for the narrower panel. |

The RG35XX SP comes with two different panels. The tree and panel file for the second one
(`rg35xx-sp-v2-panel`) have the timings of the stock system on the unit that was read:
24 MHz, 720 x 560 total. The first one's are 800 x 500.
