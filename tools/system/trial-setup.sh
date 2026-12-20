# Runs on the handheld after trial.sh send. Builds disposable DATA and
# STORAGE trees for both arms. Only reads the installed card.
set -eu
cd /tmp/bird-pid1
release=$(sed -n 's/.*bird_release=\([^ ]*\).*/\1/p' /proc/cmdline)
mkdir -p installed; cp /flash/SYSTEM installed/SYSTEM
for a in installed source; do
    d=$a/data
    mkdir -p $d/Bird/log $d/Bird/state $d/Bird/runtime $d/ROMS/GB $d/ROMS/bios $d/ROMS/Ports \
        $d/ROMS/savestates $d/ROMS/screenshots $d/MEDIA $d/MUOS/runtime
    printf 'revision\tbird-canonical-namespace-v1\nstate\tcommitted\n' >$d/Bird/namespace-v1.tsv
    cp /storage/bird-data/Bird/layout $d/Bird/layout
    cp Replay.gb $d/ROMS/GB/
    # The card is case-insensitive. The RAM fixture must give the reader
    # and the original port scripts the same directory for both spellings.
    [ -e "$d/ROMS/ports" ] || ln -s Ports "$d/ROMS/ports"
done
# The new layout A installer selects managed saves on an empty card.
# Do not turn the installed reference into a migrated installation.
printf 'bird-saves-v1\n' >source/data/Bird/state/save-profile
# Write only the used blocks. A sparse image keeps the RAM cost near 25 MB.
python3 - <<'P'
import subprocess
raw = subprocess.run(["zstd", "-qdc", "STORAGE.zst"], capture_output=True, check=True).stdout
for path in ("source/data/MUOS/runtime/ROCKNIX-STORAGE", "installed/data/Bird/runtime/storage.ext4"):
    with open(path, "wb") as f:
        f.truncate(len(raw))
        for o in range(0, len(raw), 65536):
            block = raw[o:o + 65536]
            if block.count(0) != len(block):
                f.seek(o)
                f.write(block)
P
# Split releases bind their packs from DATA.
if [ -d "/storage/bird-data/Bird/runtime/$release/packs" ]; then
    mkdir -p "installed/data/Bird/runtime/$release"
    cp -r "/storage/bird-data/Bird/runtime/$release/packs" "/storage/bird-data/Bird/runtime/$release/components.json" \
        "installed/data/Bird/runtime/$release/"
fi
df -m /tmp | tail -1
