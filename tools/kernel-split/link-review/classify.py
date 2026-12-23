"""Measure-only function grouping. No late execution or page-table changes."""
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
from elftools.elf.elffile import ELFFile
from elftools.elf.constants import SH_FLAGS

kernel=Path(sys.argv[1])
ran=Path(sys.argv[2])
out=Path(sys.argv[3])
def base(name):
    return re.sub(r'(?:(?:\.(?:constprop|isra|part|cold|llvm)(?:\.[0-9a-f]+)?)+)$','',name)
seen={base(x.strip()) for x in ran.read_text().splitlines() if x.strip() and not x.startswith('#')}
# Preserve architecture and core machinery wholesale in the first measurement.
# This is conservative and not a proof of static closure.
keepdirs=('arch/','kernel/','mm/','lib/','init/','certs/','security/','crypto/',
          'drivers/irqchip/','drivers/clocksource/','drivers/watchdog/',
          'drivers/power/reset/','drivers/firmware/','drivers/base/')
special=re.compile(r'^\.text\.(?:asan|tsan|unknown|split|unlikely|hot|startup|exit|fixup)(?:\.|$)')
ordinary=re.compile(r'^\.text\.[A-Za-z0-9_][A-Za-z0-9_.]*$')
refs=defaultdict(set)
owned=set()
duplicates=Counter()
for p in kernel.rglob('*.o'):
    rel=p.relative_to(kernel).as_posix()
    cmd=p.with_name('.'+p.name+'.cmd')
    try:
        source=next((x for x in cmd.read_text(errors='replace').splitlines() if x.startswith('source_')), '')
    except OSError:
        source=''
    if not source: # aggregate partial links are not direct objects
        continue
    try:
        with p.open('rb') as f:
            e=ELFFile(f)
            for sec in e.iter_sections():
                if ordinary.fullmatch(sec.name) and sec['sh_flags'] & SH_FLAGS.SHF_EXECINSTR:
                    owned.add(sec.name)
                    if rel.startswith(keepdirs) or not source.endswith('.c'):
                        refs[sec.name].add(rel)
    except (OSError, ValueError):
        pass
# vmlinux.o is actual partially linked input; it retains the merged
# section names and local function aliases, including duplicates.
with (kernel/'vmlinux.o').open('rb') as f:
    e=ELFFile(f)
    symbols=defaultdict(list)
    for sym in e.get_section_by_name('.symtab').iter_symbols():
        if isinstance(sym['st_shndx'],int) and sym['st_info']['type']=='STT_FUNC':
            symbols[sym['st_shndx']].append(sym.name)
            duplicates[base(sym.name)]+=1
    early=[]; late=[]; sizes=Counter(); groups=Counter()
    for idx,sec in enumerate(e.iter_sections()):
        name=sec.name
        if not ordinary.fullmatch(name) or special.match(name) or not sec['sh_flags'] & SH_FLAGS.SHF_EXECINSTR:
            continue
        names=symbols[idx]
        # Conservative: unknown/unowned sections, aliases and critical objects remain early.
        why='cold'
        if not names or name not in owned: why='unknown'
        elif any(base(n) in seen or duplicates[base(n)]!=1 for n in names): why='trace-or-duplicate'
        elif name in refs: why='core'
        elif not all(base(n)==base(name[6:]) for n in names): why='alias'
        (late if why=='cold' else early).append(name)
        sizes[why]+=sec['sh_size']; groups[why]+=1
# For a measurement-only reordered ELF, preserve all special code early.
# The explicit early names precede the normal catchall; cold names are
# collected in their own bounded page-aligned region in a scratch linker plan.
assert len(set(early+late))==len(early+late)
out.mkdir(exist_ok=True)
(out/'early.txt').write_text('\n'.join(early)+'\n')
(out/'late.txt').write_text('\n'.join(late)+'\n')
for k in sorted(sizes): print(k,groups[k],sizes[k])
print('trace names',len(seen),'late candidates',len(late))
