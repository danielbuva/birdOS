# BB1: literal external menu scenarios

[scenarios.json](scenarios.json) is an original set of annotated button
scripts. The expected roots, ordered lists, trails, selected rows,
requests and ownership are based on the public
[menu](../../../../../docs/MENU.md), [frontend interface](../../../../../docs/FRONTENDS.md),
[collections](../../../../../docs/COLLECTIONS.md), and
[recent-list contract](../../../../../docs/RECENT_GAMES.md).
These expectations describe a plain 720x480 reference view; themes may
place and draw the labels differently. A future frontend still has to
show the same meaningful selection and request the same address.
No bitmap hash or layout offset is prescribed as the oracle.

Four fixed fictional card inventories are in the scenarios manifest.
The adapter creates disposable original path placeholders, invokes the
actual library indexer to generate the catalogue, and checks the
generated external inventory. These files are not runnable games and
must never be supplied to an emulator. The small catalogue mirrors the
three invented titles created by the existing frontend checker; the
large catalogue has 19 titles so three nine-row pages are required
on the reference screen.

The early-selection script requires an ordinary small early catalogue
before storage is announced. It expects selection to queue, then the menu
request to identify the chosen row when the ordinary readiness signals
arrive. Do not start the owner, supervisor or requested content in a
conformance runner. A simulated content return simply starts the later
menu on its retained normal session files.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-menu.py
```

The optional existing external [checker](../../../../../tools/frontend/check.py)
launches the full early and later executables as real programs in a
disposable guest, feeds a virtual pad and inspects a virtual panel. It
does **not** execute requested content. It needs a compatible guest
kernel with the real virtual framebuffer and input drivers, the matching
modules, the two complete trusted launcher binaries for this build,
and the tool commands its own README requires:

- `BIRD_MENU_GUEST_KERNEL`: absolute path to the compatible ARM64 test kernel;
- `BIRD_MENU_GUEST_MODULES`: matching extracted module directory containing
  `virtio_dma_buf.ko` and `virtio-gpu.ko`;
- `BIRD_MENU_EARLY_LAUNCHER` and `BIRD_MENU_LATER_LAUNCHER`: current full
  launcher binaries built for their normal respective modes;
- optional `BIRD_MENU_GUEST_BASE`: ordinary generated
  `launcher-base.xrgb` corresponding to those binaries when needed;
- `aarch64-linux-gnu-gcc`, `qemu-system-aarch64`, `cpio`, and `mke2fs`
  available by their ordinary command names.

This adapter does not edit the production build recipe or existing
checker. With compatible inputs, it invokes that existing checker for
the three supported terminal-request plans, then compares its actual
request paths (including the next A after each normal menu return).
No performance metric is used as the new conformance oracle. The
existing checker has its own separate readiness/timing checks.

## Evidence and limitations, 2027-01-02

**Prepared, not menu-tested.** On the cloud, actual indexer output
matched all four authored inventories: 0, 3, 19 and 3 game addresses.
The menu test exits 77: the available pinned Debian 6.12 cloud kernel
has DRM disabled, the matching required virtual GPU modules and the
checker tools/full launcher inputs are absent, and the existing
host-included launcher test harness would consult private source
functions rather than launch the standalone program. No such host
harness, replacement framebuffer or synthetic menu was used to claim
a pass.

Even when the optional checker can execute, its transcript only gates
terminal requests and normal return requests; it does not capture every
intermediate frame. All other per-step text/pixel expectations,
multi-page behavior, Favorites/Recent, empty roots and pre-ready
selection are retained as unexecuted specifications until there is a
compatible full external observation adapter. No live service,
controller, device, boot software, save, or emulator was invoked.
