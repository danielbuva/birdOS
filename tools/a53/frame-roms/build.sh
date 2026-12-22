#!/bin/bash
# Rebuild ../frame_roms.py from the sources here. Debian or Ubuntu packages: z80asm,
# cc65, binutils-m68k-linux-gnu, binutils-arm-none-eabi. Only needed after an edit.
set -euo pipefail
cd "$(dirname "$0")"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
z80asm -o "$out/gb" gb.asm
z80asm -o "$out/sms" sms.asm
for f in nes:6502 pce:huc6280 snes:65816; do
    n=${f%:*}
    ca65 --cpu "${f#*:}" -o "$out/o" $n.s
    printf 'MEMORY { M: start=0, size=$10000, file="%s"; }\nSEGMENTS { CODE: load=M, type=rw; }\n' "$out/$n" >"$out/cfg"
    ld65 -C "$out/cfg" "$out/o"
done
m68k-linux-gnu-as -m68000 -o "$out/o" md.s
m68k-linux-gnu-ld --oformat binary -Ttext 0 -o "$out/md" "$out/o" 2>/dev/null
arm-none-eabi-as -mcpu=arm7tdmi -o "$out/o" gba.s
arm-none-eabi-ld -Ttext 0x08000000 -o "$out/elf" "$out/o"
arm-none-eabi-objcopy -O binary "$out/elf" "$out/gba"
python3 -I - "$out" ../frame_roms.py <<'P'
import base64, pathlib, sys, zlib
out, module = map(pathlib.Path, sys.argv[1:])
text = module.read_text()
head, tail = text.index("DATA = {\n"), text.index("}  # end of DATA\n")
body = "DATA = {\n"
for name in ("gb", "nes", "snes", "md", "pce", "sms", "gba"):
    packed = base64.b85encode(zlib.compress((out / name).read_bytes(), 9)).decode()
    body += f'    "{name}": (\n' + "".join(f'        "{x}"\n' for x in (packed[i:i + 100] for i in range(0, len(packed), 100))) + "    ),\n"
module.write_text(text[:head] + body + text[tail:])
P
