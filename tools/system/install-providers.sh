#!/bin/bash
set -euo pipefail
cd "/work/$1"
dest=$PWD/root/usr
board=$PWD/emulators/standalone
inputs=/inputs/providers
strip=aarch64-birdos-linux-gnu-strip

install -m755 "$board"/ppsspp-sa/scripts/* \
    apps/control-gen/scripts/* "$dest/bin/"
sed -i 's/@GRENDERER@/0 (OPENGL)/g' "$dest/bin/start_ppsspp.sh"
# runemu supplies the platform as a second argument. Only pass the selection.
printf '%s\n' '#!/bin/sh' 'exec /usr/bin/OpenBOR "$1"' >"$dest/bin/start_OpenBOR.sh"
chmod 755 "$dest/bin/start_OpenBOR.sh"
test "$(wc -c <"$board/openbor/config/master.cfg")" = 320
install -Dm644 "$board/openbor/config/master.cfg" "$dest/config/openbor/master.cfg"
install -m644 oga/oga_controls_settings.txt "$dest/bin/"
psp=$dest/config/ppsspp
install -m755 ppsspp/build/PPSSPPSDL "$dest/bin/ppsspp"
mkdir -p "$psp"
cp -r ppsspp/build/assets "$psp/"
cp -r "$board/ppsspp-sa/config/PSP" "$psp/"
cp "$board"/ppsspp-sa/sources/H700/* "$psp/PSP/SYSTEM/"
# libretro-database's PSP cheats, CC BY-SA 4.0 (psp-cheats.py).
xz -dc /recipe/psp-cheats.db.xz >"$psp/PSP/Cheats/cheat.db"
# SDL reads birdOS's list of controllers. The debugger is a web page for a
# computer's browser.
rm -r "$psp"/assets/{gamecontrollerdb.txt,debugger}

optional=()
if [[ $1 == providers ]]; then
    install -m755 /recipe/start_drastic.sh /recipe/start_portmaster.sh "$dest/bin/"
    install -Dm644 /recipe/portmaster-sitecustomize.py "$dest/lib/bird-portmaster/sitecustomize.py"
    python3 -B /recipe/check-drastic.py "$dest/bin/start_drastic.sh"
    nds=$dest/config/drastic
    mkdir -p "$nds"/{config,microphone}
    cp "$board"/drastic-sa/config/H700/* "$nds/config/"
    cp "$board/drastic-sa/config/drastic.gptk" "$nds/"
    cp "$board/drastic-sa/sources/microphone.wav" "$nds/microphone/"

    mkdir -p "$dest/share/box64/lib" root/etc/binfmt.d
    cp box64/x64lib/* "$dest/share/box64/lib/"
    cp box64/build/box64 "$dest/bin/"
    cp box64/tests/box64-bash "$dest/bin/bash-x64"
    bash /recipe/x86-libs.sh x86-64 "$dest/bin" "$dest/share/box64/lib"
    cp box64/system/box64.box64rc "$dest/config/"
    ln -s /storage/.config/box64.box64rc root/etc/box64.box64rc
    cp compat/box64/config/box64.conf root/etc/binfmt.d/
    tar -xf "$inputs/compat.tar.gz" --exclude='compat/libSDL2-2.0.so.0*' -C "$dest/lib"

    optional=("$dest/bin/box64" "$dest/lib/libdrastouch.so")
fi

# Refuse a successful link that still needs the builder's libraries.
lib=/work/root/target/usr/lib
for file in "$dest"/bin/{ppsspp,OpenBOR,gptokeyb,control-gen,list-guid,oga_controls} \
    "$dest/lib/inputfilter.so" "${optional[@]}"; do
    "$strip" --strip-unneeded "$file"
    "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib" --list "$file" >imports
    awk -v dir="$lib/" '
        $1 == "linux-vdso.so.1" || index($1,dir) == 1 { next }
        $2 != "=>" || index($3,dir) != 1 { print; exit 1 }
    ' imports
done

if [[ $1 == native-apps ]]; then
    find root -type f -print0 | sort -z | xargs -0 sha256sum >manifest.sha256
    exit 0
fi

# The upstream release includes a nested archive. The one-unzip
# bootstrap and exact manifest are shared with the configurator.
pm=$dest/config/PortMaster
mkdir -p "$pm/release" gui
cp apps/portmaster/sources/mapper.txt "$pm/"
install -m644 /recipe/portmaster-control.txt "$pm/control.txt"
if [[ -f /contract/panel.h ]]; then
    # Both supported device_info versions read these fixed answers. The
    # newer one also filters games by the panel shape and built-in sticks.
    sed -i -e 's/DEVICE_NAME=RG34XX-SP/DEVICE_NAME=RG35XX-SP/' \
        -e 's/DISPLAY_WIDTH=720/DISPLAY_WIDTH=640/' \
        -e 's/ASPECT_X=3 ASPECT_Y=2/ASPECT_X=4 ASPECT_Y=3/' \
        -e 's/3:2 720x480/4:3 640x480/' -e 's/ analog_1 analog_2 / /' \
        -e 's/rumble wide"/rumble"/' -e 's/ANALOG_STICKS=2/ANALOG_STICKS=0/' "$pm/control.txt"
fi
tar -xf "$inputs/PortMaster-GUI.tgz" -C gui --strip-components=1
# The zip gets birdOS's builds of PortMaster's GPL helpers (portmaster-tools.sh), aarch64
# from this stage and armhf from apps-armhf. The committed manifest names their sums.
cmp portmaster/built-from /armhf/portmaster/built-from || {
    echo 'PortMaster helpers: the armhf ones are from another recipe, run apps-armhf again' >&2; exit 1; }
/usr/bin/python3 -B /project/generate-portmaster-provider-manifest.py /inputs/providers/PortMaster.zip \
    portmaster/portmaster-provider.manifest.tsv \
    --revision "$(awk -F '\t' '$1=="revision"{print $2}' /bird/portmaster-provider.manifest.tsv)" \
    --source-url "$(awk -F '\t' '$1=="source-url"{print $2}' /bird/portmaster-provider.manifest.tsv)" \
    --archive-sha256 "$(awk -F '\t' '$1=="archive"{print $3}' /bird/portmaster-provider.manifest.tsv)" \
    --archive-md5 "$(awk -F '\t' '$1=="archive"{print $4}' /bird/portmaster-provider.manifest.tsv)" \
    --built portmaster --built /armhf/portmaster
if ! cmp portmaster/portmaster-provider.manifest.tsv /bird/portmaster-provider.manifest.tsv; then
    diff /bird/portmaster-provider.manifest.tsv portmaster/portmaster-provider.manifest.tsv >&2 || true
    echo "PortMaster helpers: their sums differ from the committed manifest. Copy $PWD/portmaster/portmaster-provider.manifest.tsv" >&2
    echo 'over kernel/rocknix/stock-root/, put its sha256 in test-portmaster-provider-manifest.py, and run providers again.' >&2
    exit 1
fi
/usr/bin/python3 -B - "$pm/release/PortMaster.zip" \
    "$(awk -F '\t' '$1=="revision"{print $2}' /bird/portmaster-provider.manifest.tsv)" <<'PY'
from pathlib import Path
import runpy
import sys
import zipfile

bootstrap = runpy.run_path("/project/configurator/build-packs.py")["portmaster_bootstrap"]
out, revision = Path(sys.argv[1]), sys.argv[2].encode()
print(bootstrap(Path("/inputs/providers/PortMaster.zip"), out,
                Path("/bird/portmaster-provider.manifest.tsv"),
                built=[Path("portmaster"), Path("/armhf/portmaster")]))
with zipfile.ZipFile(out) as z:
    src = Path("gui/PortMaster")
    for name in ("PortMaster.sh", "harbourmaster", "pugwash", *(
            str(p.relative_to(src)) for p in (src / "pylibs").rglob("*.py"))):
        data = (src / name).read_bytes()
        if name == "pugwash":
            data = data.replace(b"'2023-01-07-1007'", b"'%s'" % revision, 1)
            data = data.replace(b"'developer'", b"'beta'", 1)
        if data != z.read("PortMaster/" + name):
            raise ValueError(f"PortMaster source mismatch in {name}")
PY
unzip -q "$pm/release/PortMaster.zip" -d verify
# Our control.txt knows this version's answers.
grep -qx 'export DEVICE_INFO_VERSION="0.2.9"' verify/PortMaster/device_info.txt
sh /bird/verify-portmaster-provider.sh /bird/portmaster-provider.manifest.tsv "$PWD/verify/PortMaster"
rm -rf verify

# This port belongs on user storage. Produce a separate offline import
# tree, with the line added by HarbourMaster, never install over a book.
unzip -q "$inputs/koreader.zip" -d reader
sed -i '1a # PORTMASTER: koreader.zip, KOReader.sh' reader/KOReader.sh
chmod 755 reader/KOReader.sh
for pair in 'PORT_SOURCE KOReader.sh' 'ARCHIVE koreader/koreader.zip'; do
    read -r key path <<<"$pair"
    hash=$(sed -n "s/^KOREADER_${key}_SHA=//p" /bird/run-content.sh)
    echo "$hash  reader/$path" | sha256sum -c -
done
find root reader -type f -print0 | sort -z | xargs -0 sha256sum >manifest.sha256
