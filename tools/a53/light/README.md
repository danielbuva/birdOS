# Comparing six cores on AArch64

This lab builds only the selected libretro libraries. Keep it in a new
temporary directory. Use the generated test cartridges and the free author
diagnostics. Leave the system and save directories empty.

## Build

Use AArch64 Linux with GCC and G++ 14, Make, CMake, pkg-config, binutils,
Git, patch, Python 3 and the zlib headers. Start at the root of birdOS.
Set `INPUTS` to the directory containing `patches.tgz`, `source.tgz` and
the six `core/NAME.tgz` archives from [sources](../../system/sources) and
[cores.lock](../../system/cores.lock). The builder checks the hashes.

```sh
lab=$(mktemp -d)
base=c6799c7a67c4fc2dd1fe051b26390835dd5e9223
git archive "$base" tools/system | tar -xf - -C "$lab"
tools/a53/light/build.sh "$INPUTS" "$lab/tools/system" "$lab/old"
tools/a53/light/build.sh "$INPUTS" tools/system "$lab/new"
```

To build one core, append its name from the lock file. Give each build a
fresh output directory. Both sides use the recipe's source preparation,
Arm flags, stack protection and training runs. Five cores have to replay
the training cartridges with the same output before and after training.
mGBA uses link-time optimization. The lab keeps symbols and uses the
guest compiler and C library. The birdOS SDK, installation and timing
on the device are separate checks.
