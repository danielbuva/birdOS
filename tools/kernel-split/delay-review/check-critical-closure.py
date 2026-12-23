#!/usr/bin/env python3
"""Conservative, read-only ELF section-reference accounting.

The result is not a proof of indirect dispatch, runtime fixups, or
correctness of a new mapping/fault implementation. No executable outputs.
"""
from collections import defaultdict, deque
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.constants import SH_FLAGS
from elftools.elf.enums import ENUM_RELOC_TYPE_AARCH64

# Root groups for established early kernel entry, exception/IRQ,
# panic/restart, and decompression. These are conservative file groups.
GROUPS = {
    "entry": ("init/", "arch/arm64/kernel/", "arch/arm64/mm/"),
    "irq": ("kernel/irq/", "kernel/softirq.o", "kernel/entry/"),
    "panic_restart": ("kernel/panic.o", "kernel/reboot.o", "drivers/power/reset/", "drivers/watchdog/"),
    "decode": ("lib/decompress", "lib/zlib_inflate/", "lib/zstd/"),
}

def main(tree, late_file):
    late=set(late_file.read_text().splitlines())
    origins=defaultdict(set)
    for p in tree.rglob("*.o"):
        rel=p.relative_to(tree).as_posix()
        group=[name for name,prefixes in GROUPS.items() if rel.startswith(prefixes)]
        if not group: continue
        with p.open("rb") as f:
            e=ELFFile(f)
            for sec in e.iter_sections():
                if sec["sh_flags"] & SH_FLAGS.SHF_EXECINSTR and sec["sh_size"]:
                    origins[sec.name].update(group)
    with (tree/"vmlinux.o").open("rb") as f:
        e=ELFFile(f); sections=list(e.iter_sections())
        graph=defaultdict(set); calls=defaultdict(set); unresolved=defaultdict(set); total=0
        call_types={ENUM_RELOC_TYPE_AARCH64[n] for n in ('R_AARCH64_CALL26','R_AARCH64_JUMP26')}
        for r in sections:
            if not isinstance(r,RelocationSection): continue
            src=r["sh_info"]
            if not sections[src]["sh_flags"] & SH_FLAGS.SHF_ALLOC: continue
            st=e.get_section(r["sh_link"])
            for rel in r.iter_relocations():
                sym=st.get_symbol(rel["r_info_sym"])
                dst=sym["st_shndx"]
                total+=1
                if isinstance(dst,int):
                    if sections[dst]["sh_flags"] & SH_FLAGS.SHF_ALLOC:
                        graph[src].add(dst)
                        if rel['r_info_type'] in call_types: calls[src].add(dst)
                elif dst=="SHN_UNDEF" and sym.name:
                    unresolved[src].add(sym.name)
        def reach(roots, edges):
            seen=set(roots); q=deque(roots)
            while q:
                for dst in edges[q.popleft()]-seen:
                    seen.add(dst); q.append(dst)
            return seen
        print("allocated relocations",total)
        allroots=set()
        for group in GROUPS:
            roots={i for i,s in enumerate(sections) if group in origins[s.name]}
            allroots.update(roots)
            seen=reach(roots,graph)
            reached_late={i for i in seen if sections[i].name in late}
            print(group,"roots",len(roots),"reachable sections",len(seen),
                  "late sections",len(reached_late),"late bytes",sum(sections[i]["sh_size"] for i in reached_late))
        seen=reach(allroots,graph)
        reached_late={i for i in seen if sections[i].name in late}
        und=set().union(*(unresolved[i] for i in seen))
        direct=reach(allroots,calls)
        direct_late={i for i in direct if sections[i].name in late}
        print("direct call/jump union",len(direct),"late sections",len(direct_late),"late bytes",sum(sections[i]["sh_size"] for i in direct_late))
        print("union","roots",len(allroots),"reachable sections",len(seen),
              "late sections",len(reached_late),"late bytes",sum(sections[i]["sh_size"] for i in reached_late),
              "unresolved symbols",len(und))
        print("Conservative merged sections, including shared data; not all references are executable paths.")
        print("No guarantee for dynamic callback/indirect reachability or actual fault-handler closure.")
if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
