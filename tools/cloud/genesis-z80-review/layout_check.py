#!/usr/bin/env python3
"""Generate a disposable sizeof/offsetof probe from the exact pinned YM declarations.
Print the generated C on stdout; compile for ARM64 against matching ABI.
Never runs the core or changes the serializer.
"""
import pathlib, sys
if len(sys.argv)!=2: raise SystemExit('layout_check.py PREPARED_CORE/core/sound/ym2612.c')
t=pathlib.Path(sys.argv[1]).read_text()
s=t[t.index('typedef struct',t.index('/* struct describing')):t.index('/* emulated chip */')]
print('#include <stdint.h>\n#include <stddef.h>\n#include <stdio.h>\ntypedef int32_t INT32; typedef uint8_t UINT8; typedef uint32_t UINT32; typedef uint16_t UINT16;')
print(s)
print('''int main(void) {
  printf("SLOT %zu CH %zu YM %zu DT %zu ALGO %zu OPN_dt_tab %zu\\n", sizeof(FM_SLOT),sizeof(FM_CH),sizeof(YM2612),offsetof(FM_SLOT,DT),offsetof(FM_CH,ALGO),offsetof(YM2612,OPN.ST.dt_tab));
  printf("connect1 %zu connect3 %zu connect2 %zu connect4 %zu mem_connect %zu\\n",offsetof(FM_CH,connect1),offsetof(FM_CH,connect3),offsetof(FM_CH,connect2),offsetof(FM_CH,connect4),offsetof(FM_CH,mem_connect));
}''')
