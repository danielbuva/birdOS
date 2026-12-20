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
for archive, path in (("STORAGE.zst", "source/data/MUOS/runtime/ROCKNIX-STORAGE"),
                      ("installed.zst", "installed/data/Bird/runtime/storage.ext4")):
    with subprocess.Popen(["zstd", "-qdc", archive], stdout=subprocess.PIPE) as proc, open(path, "xb") as f:
        while block := proc.stdout.read(65536):
            if block.count(0) == len(block):
                f.seek(len(block), 1)
            else:
                f.write(block)
        if proc.wait() or f.tell() != 256 * 1024 * 1024:
            raise SystemExit(f"invalid trial seed {archive}")
        f.truncate()
P
# Split releases bind their packs from DATA.
if [ -d "/storage/bird-data/Bird/runtime/$release/packs" ]; then
    mkdir -p "installed/data/Bird/runtime/$release"
    cp -r "/storage/bird-data/Bird/runtime/$release/packs" "/storage/bird-data/Bird/runtime/$release/components.json" \
        "installed/data/Bird/runtime/$release/"
fi
df -m /tmp | tail -1
