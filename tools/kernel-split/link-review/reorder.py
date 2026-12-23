"""Scratch link-order proof; does not create a runnable split or alter permissions."""
from pathlib import Path
import sys
k=Path(sys.argv[1]); lists=Path(sys.argv[2])
assert not (k/'.git').exists(), 'use a disposable extracted kernel tree'
assert not (lists/'vmlinux.lds.S.original').exists(), 'already ordered; use fresh tree'
config=(k/'.config').read_text().splitlines()
assert '# CONFIG_KALLSYMS is not set' in config and 'CONFIG_TRIM_UNUSED_KSYMS=y' in config
p=k/'arch/arm64/kernel/vmlinux.lds.S'
base=p.read_text()
early=(lists/'early.txt').read_text().splitlines()
late=(lists/'late.txt').read_text().splitlines()
assert early and late and set(early).isdisjoint(late)
assert base.count('\t\t\tTEXT_TEXT\n')==1
assert base.count('\t\t\t*(.gnu.warning)\n')==1
# Same macro ordering as the original linker, except explicitly classified
# ordinary C text. Everything special remains in the first region.
(p.parent/'bird-split-early.lds.h').write_text(''.join('*(%s)\n'%x for x in early))
(p.parent/'bird-split-late.lds.h').write_text(''.join('*(%s)\n'%x for x in late))
s=base.replace('\t\t\tTEXT_TEXT\n','''            ALIGN_FUNCTION();
            *(.text.asan.* .text.tsan.*)
            *(.text.unknown .text.unknown.*)
            TEXT_SPLIT
            TEXT_UNLIKELY
            . = ALIGN(PAGE_SIZE);
            TEXT_HOT
            *(.text .text.fixup)
#include "bird-split-early.lds.h"
            NOINSTR_TEXT
            *(.ref.text)
''')
s=s.replace('\t\t\t*(.gnu.warning)\n','''            *(.gnu.warning)
            . = ALIGN(PAGE_SIZE);
            __bird_late_start = .;
#include "bird-split-late.lds.h"
            . = ALIGN(PAGE_SIZE);
            __bird_late_end = .;
            __bird_unclassified_start = .;
            *(TEXT_MAIN .text.fixup)
            __bird_unclassified_end = .;
''')
(lists/'vmlinux.lds.S.original').write_text(base)
p.write_text(s)
