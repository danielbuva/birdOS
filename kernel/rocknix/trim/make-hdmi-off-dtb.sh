#!/bin/sh
# Device-test candidate: the shipping RG34XX-SP DTB with the HDMI output path
# disabled (encoder, PHY, TV TCON, connector and the HDMI sound card). The
# sun4i DRM driver skips disabled nodes, so the internal panel binds alone.
# Measure boot, idle power and RAM against the stock DTB before offering it.
# Usage: make-hdmi-off-dtb.sh <shipping.dtb> <output.dtb>   (needs fdtput)
set -eu
[ "$#" -eq 2 ] || { echo "usage: $0 <shipping.dtb> <output.dtb>" >&2; exit 1; }
SHIPPING_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
RESULT_SHA=70040b08e1d2c912d7475bf584e7a38587acce224790430fcd3ec4c7929ba97d
sha() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | awk '{print $1}'; }
[ "$(sha "$1")" = "$SHIPPING_SHA" ] || { echo "error: not the shipping DTB" >&2; exit 1; }
[ ! -e "$2" ] || { echo "error: output exists: $2" >&2; exit 1; }
cp "$1" "$2"
chmod u+w "$2"
for node in /soc/hdmi@6000000 /soc/hdmi-phy@6010000 \
	/soc/lcd-controller@6515000 /connector /soc/ahub1_mach_hdmi; do
	fdtput -t s "$2" "$node" status disabled
done
[ "$(sha "$2")" = "$RESULT_SHA" ] || { echo "error: HDMI-off DTB identity changed" >&2; rm -f "$2"; exit 1; }
echo "HDMI-off DTB: $2"
