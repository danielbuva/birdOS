# Old against new Box64 and Box86

For a handheld without a port that needs them. Results of 2026-12-26 in `results/`.

- `x86.py OUT SECONDS ARM...` starts a test port from the menu with `box64-ARM` (or `box86-ARM` with `W=86`) laid over the installed file: first picture, processor time, memory, pictures, save, leaving.
- `ZZBOX.sh`, `main.lua`, `conf.lua`: the 64-bit port, a scene for the x86-64 LÖVE 11.5 that comes with PortMaster. It needs stand-ins for libmodplug, libmpg123 and libtheoradec: empty functions under the names liblove asks for.
- `ZZBOX6.sh`, `zz32.c`: the 32-bit port, built with clang for i686 against empty libraries that only carry the names.
- `box-tools.sh OUT`: xdelta3 and innoextract by turns, results compared by their bytes. Its 7-Zip lines fail: `7zzs` is static, which Box86 can't run.

Every picture depends only on its number, so equal pictures have equal bytes.
