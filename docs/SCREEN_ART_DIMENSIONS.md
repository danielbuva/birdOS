# K11 — Screen-sized art and generators

**Source review / host, 2026-12-30.** Compared the review branch and the
port owner's `201363135f5c3b61d99ad53264c19f029687a786` tree. These
are size assumptions, not permission to alter boot, panel or theme
implementation. No actual media, artwork, boot image or package was built.

| Source | Current dimension contract | Next owner-reviewed work |
|---|---|---|
| `tools/system/bird-charge-picture.h` | Width from the compile-time device contract, otherwise 720; height fixed 480. Battery/digits centered horizontally. | Host width test below. A square display needs an explicit vertical placement/height decision; do not infer 720-row support from width alone. |
| `firmware/generate-launcher-bootlogo.py` | 720×480 constants, PNG validation, BMP size, fingerprints, packing stride and exact framebuffer bytes. CLI has no device size option. | Boot-image owner needs to change the format and generator together for each verified target, preserving existing raw bytes when unchanged. No change here. |
| `firmware/cart_theme.py`, `firmware/generate-cart-theme.py` | Fixed 720×480, input validation and preview. | Separate future generator work; current themes untouched. |
| `firmware/launcher_theme.py` | Schema currently rejects non-720×480. Pure visible-region logic uses the schema dimensions; packing accepts a width argument. | Test those pure routines with generated valid geometry before a schema review; no theme packaging or changes now. |
| `kernel/rocknix/provision/themes.py` | Screen tuple 720×480, wallpaper/hues/plainer construction uses it. | Coordinate with theme owner, no composition change. |
| `brand/menu-backgrounds/pixels.py` | Original logical 360×240 doubled to 720×480. | A future explicit canvas parameter can preserve 3:2 on 720×480; don't stretch art to square automatically. |
| `tools/start-picture/film.py` | 720-coordinate demonstration polygon and 720×480 video frame size. | Demo-only, not the production display path; no media generation in this task. |
| `tools/artbook/make-pack.py` | 480-pixel crop/portrait content policy, not a general panel-sized exporter. | Distinguish content fit from full-screen art before altering its contract. |

## Host-only width regression

`python3 -B kernel/rocknix/tests/test-charge-picture-width.py` compiles
the actual standalone charge painter twice in separate C namespaces,
using its original default width and the existing 640-pixel device
contract. For every ordinary integer charge percentage 0 through 100,
each narrow pixel matches the centered 40-pixel crop of the original
720-wide drawing, both outer strips were black, the colored fill and
terminal are exact, and padded stride pixels remain untouched. 101
comparisons passed on the Linux host. The 720 output is unmodified.
No charger, power event, standby, framebuffer, panel or boot flow ran.

**Held:** square charge placement, boot art and actual panel output
need the port owner's canonical geometry and their respective
implementation owners. The port branch conflict remains unresolved.
