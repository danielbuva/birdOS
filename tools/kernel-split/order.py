#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Link a kernel with its never-run functions last and weigh what is left in front.

    order.py [--middle[=KB] [--middle-tables]] [--onward] TREE OUT NAME...    NAME is one of the fronts below

TREE is a kernel built with KCFLAGS=-ffunction-sections and without names
(nameless=1). It is only read. OUT/NAME gets the linker script, the kernel, its
Image and in late what the Image lacks. split.py makes the two files of a card from them.
Needs pyelftools, zstd, ld.

    none      nothing late: the kernel to compare with
    dirs      Dot's first rule: arch, kernel, mm, lib and other core folders stay in front
    whole     what ran in a whole start, what a waiting CPU could need, and every function Linux patches
    settled   the same, but of what ran only what comes before the first mount. Until then the card
              brings the late code, and nothing can be mounted before all of it is there
    timed     keep what runs before the late code begins to arrive. Even a function Linux patches can come late.
              This is the one to build

The late code arrives in its order. In timed that is first the order of a start, up to the first mount: a function
only has to be there when its turn comes. A driver's start code comes late too, all of a file's together, in front of what the start
runs next. With it comes what a handheld may need at that moment without having
shown it in a recorded start: whatever those functions take the address of (interrupt handlers, timers, work, a
driver's operations) and what those call. Then what a start uses later, and all of the card's driver. When that is there
the driver begins, and Linux reads the rest itself: first the names that modules look up, then what C has used after a start,
then what nobody has.

With late functions come the texts and tables that nothing else refers to. Whoever reads one too early waits like
someone who calls a missing function. All of it lies behind the memory that Linux clears itself, at the kernel's
very end. In the middle it would leave a gap in the Image, and to fill 7 MB with zeros takes the loader as long as
to unpack the rest.

--middle gives timed a middle part, for START's second core: what a start runs before Linux takes that core. With KB so much of what
comes next goes with it, texts and tables too. That core has about 11 ms, and Linux waits for it.
--middle-tables also gives it read-only data first used by that code.
--onward includes the calls made by the native continuation in the order for timed.

The functions in front that Linux never patches stand together, from bird_fixed to bird_fixed_end:
split.py packs the late code against them, and Linux unpacks it with what it has there.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
CROSS = os.getenv('CROSS_COMPILE', 'aarch64-linux-gnu-')
SPEED = 23800  # bytes a millisecond of the card, measured on A
DIRS = ('arch/', 'kernel/', 'mm/', 'lib/', 'init/', 'certs/', 'security/', 'crypto/', 'drivers/irqchip/',
        'drivers/clocksource/', 'drivers/watchdog/', 'drivers/power/reset/', 'drivers/firmware/', 'drivers/base/')
# Linux's own start code, a section for each file (include/linux/init.h in kernel-split.patch), and who may name one that is late:
# the list of a level that runs after bird_late_begin(), and what only a warning or a debugger reads. Never Linux's early
# parameters and tables, whose turn comes before missing code can be brought in.
START = re.compile(r'\.(?:init|exit)\.text\.(?!bird_alt).+')      # not the instructions that Linux copies itself
CALLED_LATE = re.compile(r'\.initcall(?:[1-7]s?|rootfss?)\.init|\.exitcall\.exit|__bug_table|\.discard\..*|\.modinfo')
ORDINARY = re.compile(r'\.text\.(?!(?:asan|tsan|unknown|split|unlikely|hot|startup|exit|fixup)(?:\.|$))[A-Za-z0-9_][\w.]*')
COLD = re.compile(r'\.text\.unlikely\.[A-Za-z0-9_][\w.]*')
# The one who waits unpacks, checks and publishes. Every call these make is followed, function by function:
# the sections of the entry code and of the assembler files hold many that have nothing to do with it.
WAITER = re.compile(r'(?:(?:ZSTD|FSE|HUF)_\w*(?:ecompress|DTable|DCtx|DStream|DDict|Frame|ecode|copy|exec|window|'
                    r'readNCount|readStats)\w*|xxh64\w*|zstd_\w*(?:dstream|dctx|decompress)\w*|clean_dcache_range_nopatch|'
                    r'bird_late_(?:patch|serve|miss|sleep|restart|has|part|read|stuck|command|ask|take|taken)|sunxi_mmc_(?:take|set_up)|bird_trail\w*|bird_card_(?:read|ready)|mem(?:cpy|set|move|cmp))')
# When these run depends on the moment and not on the order: another core may be a little sooner, a timer may ring.
MOMENT = re.compile(r'kernel/(?:(?:sched|time|irq|rcu|locking|printk)/.*|softirq|workqueue|smp|smpboot|irq_work|kthread|stop_machine)\.o|'
                    r'lib/(?:plist|klist|timerqueue|rbtree|llist)\.o')
REPORTS = re.compile(r'_*printk|v?panic|__warn\w*|warn_\w*|_dev_\w+|__stack_chk_fail|dump_\w+|die|bird_probe_\w+')
ARRIVES = '# From here on the late code is there in time.'     # in before-mount.txt, and the next one too
OWN = '# From here on handheld-ran.txt has the order.'
MAPS = '# From here on Linux can wait for code.'         # in before-mount.txt: Linux has the maps of its late part
OTHERS = 'smp_init'                                     # takes the core that unpacks the middle part
MOUNT = '# From here on the list only says what ran before the first mount.'
STORAGE = '# From here on the card is in use.'       # in handheld-ran.txt, and the next one too
ITSELF = '# From here on Linux may have to read them itself.'
CARD = 'drivers/mmc/', 'arch/arm64/mm/bird-late.o'      # nothing of these may still be on the card
# Who gives Linux a function that an interrupt runs, and which argument that is. Then the fields that hold one.
REGISTERS = {
    **dict.fromkeys(('set_handle_irq', 'IRQ_WORK_INIT', 'IRQ_WORK_INIT_HARD', 'IRQ_WORK_INIT_LAZY', 'smp_call_function', 'on_each_cpu'), 0),
    **dict.fromkeys(('request_irq', 'request_threaded_irq', 'request_any_context_irq', 'request_percpu_irq', '__request_percpu_irq', 'timer_setup',
                     'timer_setup_on_stack', 'DEFINE_TIMER', 'hrtimer_setup', 'hrtimer_setup_on_stack', 'tasklet_setup', 'tasklet_init',
                     'DECLARE_TASKLET', 'open_softirq', 'irq_set_chained_handler', 'irq_set_chained_handler_and_data', 'irq_set_handler',
                     '__irq_set_handler', 'irq_set_handler_locked', 'init_irq_work', 'DEFINE_IRQ_WORK', 'INIT_CSD', 'smp_call_function_single',
                     'smp_call_function_many', 'smp_call_function_any', 'on_each_cpu_mask', 'on_each_cpu_cond_mask', 'call_rcu', 'call_rcu_hurry'), 1),
    **dict.fromkeys(('devm_request_irq', 'devm_request_threaded_irq', 'devm_request_any_context_irq', 'irq_set_chip_and_handler', 'call_srcu'), 2),
    'irq_domain_set_info': 4}
# The function that a thread runs behind the interrupt.
BEHIND = {'request_threaded_irq': 2, 'devm_request_threaded_irq': 3}
REGISTER = re.compile(r'\b(' + '|'.join(REGISTERS) + r')\s*\(')
# What a button's event goes through. The rest of that way is in use as soon as somebody listens.
PRESS = re.compile(r'\.(?:events?|filter)\s*=\s*&?(\w+)\s*[,;}]')
FIELD = re.compile(r'(?:\.|->)(?:irq_(?!domain|flags|base)\w+|(?:event_)?handler|func(?:tion)?|callback|set_next_\w+|set_state_\w+|tick_resume)\s*=\s*&?(\w+)\s*[,;}]')
# Tables of other power chips. The code that a start uses only names them. (Those of TV modes it reads: is a panel's mode one of them?)
UNREAD = re.compile(r'\.rodata\.axp(?!717|20x_i2c)\w+_(?:regulators|regmap_\w+|cells)(?:\.\d+)?')
# An interrupt doesn't get into the slow ways of these, or only to report something.
ASIDE = 'mm/', 'net/', 'fs/', 'drivers/net/', 'kernel/printk/', 'lib/vsprintf.o', 'lib/dump_stack.o'
CALLS = (279, 280, 282, 283)  # TSTBR14, CONDBR19, JUMP26, CALL26


base = runpy.run_path(str(HERE / 'needed.py'))['base']


def with_cases(unit, text, onward=False):
    """handheld-ran.txt's names with those of handheld-cases.txt, each behind its after line, unless a unit used it sooner."""
    if onward:
        # Before DATA opens, bird-onward gives its readers a process group.
        # Its later clone with CLONE_VFORK calls both halves of the wait in
        # kernel/fork.c. The wait updates the count at both ends, even
        # when the group does not need to freeze.
        text += (f'\nafter {STORAGE}\n__arm64_sys_setpgid security_task_setpgid\n'
                 'cgroup_enter_frozen cgroup_update_frozen cgroup_update_frozen_flag cgroup_leave_frozen\n')
    unit, at = unit[:], None
    for line in text.splitlines():
        if not line or line[0] == '#':
            continue
        if line.startswith('after '):
            if line[6:] not in unit:
                sys.exit(f'handheld-cases.txt: {line[6:]} is not in handheld-ran.txt')
            at = line[6:]
            continue
        for name in line.split():
            if name in unit:
                if unit.index(name) < unit.index(at):
                    continue
                unit.remove(name)
            unit.insert(unit.index(at) + 1, name)
            at = name
    return unit


def handlers(text):
    """The functions that a source hands over for interrupts, timers and the like."""
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    found = set(FIELD.findall(text))
    for match in REGISTER.finditer(text):
        depth, some = 0, ['']
        for c in text[match.end():match.end() + 1000]:
            depth += (c in '([{') - (c in ')]}')
            if depth < 0:
                break
            some.append('') if c == ',' and not depth else some.append(some.pop() + c)
        for place in {REGISTERS[match[1]], BEHIND.get(match[1], REGISTERS[match[1]])}:
            name = re.fullmatch(r'\s*(?:\([\w\s*]+\))?\s*&?(\w+)\s*', some[place]) if len(some) > place else None
            if name:
                found.add(name[1])
    return found


def late_start(some, users):
    """Of these files' start code that no start runs early, what comes late: all that nobody in front names."""
    while alien := {i for i in some if not users[i] - {i} <= some}:
        some = some - alien
    return some


# Writable objects stay put. Only a named, ordinary object can carry the
# turn of its first user to a table. Never follow a linker list or per-CPU area.
WRITABLE = re.compile(r'\.data\.(?!rel(?:\.ro)?$)[A-Za-z_][\w.]*')
PROTECTED = ('arch/arm64/mm/bird-late.o', 'drivers/mmc/host/sunxi-mmc.o', 'drivers/mmc/host/bird-archive.o',
             'lib/zstd/', 'lib/xxhash.o', 'lib/decompress', 'lib/zlib_inflate/', 'lib/xz/', 'lib/lz4/', 'lib/lzo/',
             'kernel/notifier.o', 'kernel/reboot.o', 'lib/bug.o', 'lib/bust_spinlocks.o', 'arch/arm64/kernel/process.o',
             'kernel/panic.o', 'kernel/printk/', 'kernel/crash', 'kernel/kexec', 'fs/pstore/', 'lib/reed_solomon/',
             'lib/dump_stack.o', 'lib/vsprintf.o', 'arch/arm64/kernel/traps.o', 'arch/arm64/kernel/stacktrace.o')


# Keep each input file's literal pools distinguishable through the partial
# link. GCC still shares a literal within a file. The final link can merge
# strings that stay in front, as before.
POOL = r'\.rodata(?:\.str1\.\d+)?'


def separate(tree, out):
    """Repeat the kernel's ld -r on its ordered thin archive, without changing it."""
    path = out / 'vmlinux.o'
    subprocess.run([CROSS + 'ld', '-EL', '-maarch64elf', '-z', 'noexecstack', '--no-warn-rwx-segments',
                    '-r', '--unique=.text.*', '--unique=.rodata', '--unique=.rodata.str1.*', '-Map', out / 'files.map',
                    '-o', path, '--whole-archive', 'vmlinux.a', '--no-whole-archive'], cwd=tree, check=True)
    return path


def inputs(sections, text, pattern):
    """Match separate sections to their files, in the order reported by ld."""
    rows = re.findall(rf'^ ({pattern})\s+0x[\da-f]+\s+(0x[\da-f]+) (.+)$', text, re.M)
    parts = [(i, s) for i, s in enumerate(sections) if re.fullmatch(pattern, s.name)]
    if not rows or len(rows) != len(parts):
        raise ValueError(f'the file list does not cover {pattern}')
    files = {}
    for (i, s), (name, size, path) in zip(parts, rows):
        if name != s.name or int(size, 16) != s['sh_size'] or not path.endswith('.o'):
            raise ValueError(f'wrong section for {path}')
        files[i] = path
    return files


def copies(names, files):
    """Look up both the original name and the name specific to this object."""
    return {i: [key for name in some for key in ((name, name + '@' + files[i]) if i in files else (name,))]
            for i, some in names.items()}


def ran(plain, names, seen):
    """A bare name in this part of the list means all copies, an unnamed section stays in front."""
    return {i for i in plain if not names[i] or not seen.isdisjoint(names[i])}


def pools(sections, text):
    return {i for i, path in inputs(sections, text, POOL).items() if path.startswith(PROTECTED)}


def label(i, name):
    # The original name stays in the ELF until apart() gives a late
    # section its place. Never move a second file just because names match.
    if ORDINARY.fullmatch(name) or COLD.fullmatch(name):
        return f'{name}.bird.{i}'
    return f'{name}#{i}' if re.fullmatch(POOL, name) else name


def early_pools(place, sizes, pools):
    """Keep the first code together. The first 128 KiB block may have
    only 64 KiB left after the end of the kernel's zeroed memory.
    """
    keep = set()
    used = 0
    for i in sorted(place, key=place.get):
        if i in sizes:
            if used >= 64 << 10:
                break
            used += sizes[i]
        elif i in pools:
            keep.add(i)
    return keep


def with_tables(place, readers, writable, protected, later=frozenset()):
    """Propagate registration time through pointers, even a cycle of them."""
    data = set(readers) - protected - later
    # Start only at a real reader. A cycle with no known user stays in front.
    turns = dict(place)
    todo = data
    while todo:
        changed = set()
        for i in todo:
            best = min((turns[r] for r in readers[i] if r in turns), default=None)
            if best is not None and (i not in turns or best < turns[i]):
                turns[i] = best
                changed.add(i)
        todo = {i for i in data if readers[i] & changed}
    # Remove everything a front reader can reach, including a parameter
    # naming a writable object several pointers away, or an unrooted cycle.
    data &= turns.keys()
    while True:
        allowed = place.keys() | data | later
        alien = {i for i in data if not readers[i] <= allowed}
        if not alien:
            break
        data -= alien
    return {**place, **{i: (*turns[i], i) for i in data - writable}}


def middle_tables(ahead, later, readers, sizes, protected):
    """Bring a table with its first reader in the middle part. The sections
    already placed in later blocks may share it but cannot move it here.
    Leave the first two pieces of code together and their tables in front.
    """
    start, used = {}, 0
    for n, i in enumerate(ahead):
        if used >= 64 << 10:
            start[i] = (n,)
        used += sizes[i]
    place = with_tables(start, readers, set(), protected, later)
    return ahead[:len(ahead) - len(start)] + sorted(place, key=place.get)


def middle_part(candidates, matches, soon):
    """What every start runs first between Linux's maps and its other cores, in that order. START's second core can still unpack it
    then. Another list's name may be from any moment, so only this one counts."""
    begin, end = soon.index(MAPS), soon.index(OTHERS)
    turn = {name: n for n, name in reversed(list(enumerate(soon)))}
    first = {i: min((turn[n] for n in matches[i] if n in turn), default=0) for i in candidates}
    return sorted((i for i in candidates if begin < first[i] < end), key=lambda i: (first[i], i))


def cold_parts(cold, users, late, protected):
    """Only late users may reach a cold section. A reference from an
    early table or a failure path keeps the entire chain in front.
    """
    allowed = late - protected
    candidates = cold - protected
    # A cycle of cold sections is no evidence of a late caller.
    reached = set()
    while more := {i for i in candidates - reached if users[i] & (allowed | reached)}:
        reached |= more
    return late_start(reached, {i: users[i] - allowed for i in reached})


def exported(script):
    """The linker script without the five tables of exported names, and what stood in them."""
    table = r'(?<!\w)__(?:ksymtab|kcrctab)\w* : AT\([^{]*\{([^{}]*)\}'
    found = re.findall(table, script)
    if len(found) != 5:
        sys.exit(f'{len(found)} tables of exported names in the linker script, not 5')
    return re.sub(table, '', script), '\n  '.join(map(str.strip, found))


def early_names(verbose, soon):
    """The older whole start has no order. Only a later turn in the
    ordered list can release one of its names. Keep the fault cases.
    """
    cut = soon.index(ARRIVES)
    older = verbose.index(MOUNT)
    return set(soon[:cut]) | set(verbose[:older]) | (set(verbose[older + 1:]) - set(soon[cut + 1:]))


def first_part(early, waiter, patched, moment, following, later=()):
    """A patch in code known to run later does not run that code.
    Still follow every early caller, even if it contains a patch.
    """
    front = early | waiter
    todo = front | (patched - set(later))
    while todo:
        todo = (following(todo) & moment) - front
        front |= todo
    return front


def longer(ahead, late, sizes, room, trailing=()):
    """The middle part with what comes next, up to ROOM bytes in all, and the rest."""
    room -= sum(sizes[name] for name in ahead)
    for n, name in enumerate(late):
        room -= sizes[name]
        if room < 0:
            # The patcher compares an address with bird_middle_end. Keep
            # that boundary on ordinary code so that a table or cold
            # fragment cannot alias the address in the linked reader audit.
            # Leave the last function with its trailing data. Keep every
            # relative order and never grow the middle past the limit.
            while n and late[n] in trailing:
                n -= 1
            return ahead + late[:n], late[n:]
    return ahead + late, []


def fronts(tree, obj, middle=None, tables_in_middle=False, onward=False):
    """The sections of ordinary functions, and for every front the ones that come late. With MIDDLE, a number of bytes, the last of
    these fronts leaves its middle part out too. That is at least all that runs before the other cores."""
    whole, missed, soon, unit = ([base(x) for x in (HERE / entry).read_text().splitlines() if x in (MAPS, ARRIVES, OWN, MOUNT, STORAGE, ITSELF) or x and x[0] != '#']
                                 for entry in ('ran.txt', 'verbose-ran.txt', 'before-mount.txt', 'handheld-ran.txt'))
    unit = with_cases(unit, (HERE / 'handheld-cases.txt').read_text(), onward)
    turn = {name: n for n, name in reversed(list(enumerate(soon)))}
    first, soon_listed = early_names(missed, soon), soon
    storage, itself = unit.index(STORAGE), unit.index(ITSELF)
    whole, missed, soon = set(whole + unit[:itself]), set(missed), set(soon)
    there = {name: n for n, name in reversed(list(enumerate(unit)))}
    with obj.open('rb') as f:
        elf = ELFFile(f)
        sections = list(elf.iter_sections())
        symbols = list(elf.get_section_by_name('.symtab').iter_symbols())
        code = {i for i, s in enumerate(sections) if s['sh_flags'] & 6 == 6}
        sizes = {i: sections[i]['sh_size'] for i in code}
        separate_pools = {i for i, s in enumerate(sections) if re.fullmatch(POOL, s.name)}
        mapping = obj.with_name('files.map').read_text()
        files = inputs(sections, mapping, r'\.text\.\S+')
        reserved = pools(sections, mapping)
        tables = {i for i, s in enumerate(sections) if (s.name == '.rodata' or s.name.startswith('.rodata.'))
                  and s['sh_flags'] & 7 == 2}
        writable = {i for i, s in enumerate(sections) if WRITABLE.fullmatch(s.name) and s['sh_flags'] & 7 == 3}
        objects = tables | writable
        far = elf.get_section_by_name('.symtab_shndx')      # with more sections than a symbol has room for
        far = struct.unpack(f'<{len(symbols)}I', far.data()) if far else None
        home = [far[n] if far and s['st_shndx'] == 0xffff else s['st_shndx'] for n, s in enumerate(symbols)]
        names, inside = defaultdict(list), defaultdict(lambda: defaultdict(list))
        for i, s in zip(home, symbols):
            if s['st_info']['type'] == 'STT_FUNC' and isinstance(i, int):
                names[i].append(base(s.name))
                inside[i][s['st_value']].append(base(s.name))

        starts = {i: sorted(inside[i]) for i in code}

        def function(i, offset):
            """The section, and where in it the function around offset begins."""
            n = bisect_right(starts[i], offset)
            return i, starts[i][n - 1] if n else 0

        calls, points, sites, readers = defaultdict(set), defaultdict(set), defaultdict(Counter), defaultdict(set)
        begins, users = {i for i in code if START.fullmatch(sections[i].name)}, defaultdict(set)
        cold = {i for i in code if COLD.fullmatch(sections[i].name)}
        for table in sections:
            if table['sh_type'] != 'SHT_RELA' or not sections[table['sh_info']]['sh_flags'] & 2:
                continue
            source = sections[table['sh_info']].name
            for offset, info, more in struct.iter_unpack('<QQq', table.data()):
                symbol, target = symbols[info >> 32], home[info >> 32]
                if target in objects:
                    readers[target].add(table['sh_info'])
                if target in cold or target in begins and not CALLED_LATE.fullmatch(source):
                    users[target].add(table['sh_info'])
                if target not in code:
                    continue
                if table['sh_info'] in code and info & 0xffffffff in CALLS:
                    calls[function(table['sh_info'], offset)].add(function(target, symbol['st_value'] + more))
                elif table['sh_info'] in code:
                    points[table['sh_info']].add(target)
                elif source.startswith('.altinstructions') and offset % 12 == 0:
                    sites['alternatives'][target] += 1
                elif source.startswith('__jump_table') and offset % 16 == 0:
                    sites['switches'][target] += 1
                elif source.startswith('runtime_'):
                    sites['runtime constants'][target] += 1
        key = {i: label(i, sections[i].name) for i in code | objects}
        section = {i: sections[i].name if i in code else key[i] for i in code | objects}
        matches = defaultdict(list, copies(names, files))
    plain = {i for i in code if ORDINARY.fullmatch(section[i])}
    core = {i for i in plain if files[i].startswith(DIRS) and not files[i].startswith(CARD)}
    driver = {i for i in plain if files[i].startswith(CARD)}
    moment = {i for i in plain if MOMENT.fullmatch(files[i])}
    handed, press = set(), set()
    keep = set()
    for path in tree.rglob('*.o'):
        command = path.with_name(f'.{path.name}.cmd')
        source = re.search(r'^source_\S+ := (\S+)$', command.read_text(errors='replace'), re.M) if command.exists() else None
        if source:
            away = path.relative_to(tree).as_posix().startswith(ASIDE)
            if not away and (tree / source[1]).exists():
                text = (tree / source[1]).read_text(errors='replace')
                handed |= handlers(text)
                if source[1].startswith(('drivers/input/', 'drivers/tty/')):
                    press |= set(PRESS.findall(text))
            if path.relative_to(tree).as_posix().startswith(PROTECTED):
                with path.open('rb') as f:
                    if f.read(4) == b'\x7fELF':
                        keep.update(s.name for s in ELFFile(f).iter_sections())
    waiter = {(i, at) for i in code for at in inside[i] if any(map(WAITER.fullmatch, inside[i][at]))}
    # bird_late_sleep() lets others run, and so does bird_late_take() before it has the flag. What that takes is in use long before.
    todo = [(i, at) for i, at in waiter if 'bird_late_sleep' not in inside[i][at]]
    while todo:
        for one in calls[todo.pop()] - waiter:
            if not any(REPORTS.fullmatch(n) or n.startswith('usleep_range') for n in inside[one[0]][one[1]]):
                waiter.add(one)
                todo.append(one)
    waiter = {i for i, _ in waiter}

    def called(some):
        return {i for (caller, _), those in calls.items() if caller in some for i, _ in those}

    every = whole | missed | soon
    patched = set().union(*sites.values())
    needed = waiter | patched       # older comparisons still keep every patch site in front
    used, before = ran(plain, matches, every), ran(plain, matches, missed | soon)
    early = ran(plain, matches, first)
    # Keep the margin for interrupts, callbacks, the driver and anything
    # whose turn is uncertain. A later patch site alone is not a caller.
    later = {i for i in (plain & patched) - moment - driver if not turn.keys().isdisjoint(matches[i])
             and handed.isdisjoint(names[i]) and not points[i]}
    front = first_part(early, waiter, patched, used & moment,
                       lambda todo: called(todo).union(*(points[i] for i in todo)), later)
    begins = late_start({i for i in begins - waiter if first.isdisjoint(matches[i])}, users)
    late = {'none': set(), 'dirs': {i for i in plain - used - set(sites['runtime constants']) if i not in core},
            'whole': plain - used - needed, 'settled': plain - before - needed, 'timed': plain - front | begins}
    # An unlikely section can also be an entire function, including
    # an exception handler. Use the actual references, not its spelling.
    critical = {i for i in code if section[i] in keep or files.get(i, '').startswith((*PROTECTED, *CARD, 'arch/arm64/'))}
    late['timed'] |= cold_parts(cold - ran(cold, matches, first), users, late['timed'], critical | waiter)
    for name, some in late.items():
        print(f'{name:9} {len(some):6} late functions,', ', '.join(
            f'{sum(sites[k][i] for i in some)} of {sum(sites[k].values())} {k}' for k in sites))

    def follows(some):
        """These functions and all that they call directly, but for reports and slow ways."""
        todo = [(i, at) for i in plain for at in inside[i] if some.intersection(inside[i][at])]
        found = set(todo)
        while todo:
            for one in calls[todo.pop()] - found:
                if not files.get(one[0], '').startswith(ASIDE) and not any(map(REPORTS.fullmatch, inside[one[0]][one[1]])):
                    found.add(one)
                    todo.append(one)
        return {i for i, _ in found} & plain

    # A core reads what is missing at any moment, so the order only decides how long somebody waits. What a unit used until its
    # applications were ready comes first, in that order, and before the card's driver begins. A button doesn't wait either.
    pressed, sure = follows(press), follows(handed)

    # Between the two lines of before-mount.txt every start goes the same way. Start code behind them is in no list of a unit yet, and
    # nor is what stood in front when that list was made: what depends on the moment, and what Linux patches. It comes in front of what
    # a unit ran next after it.
    ordered = sorted((n, there[key]) for name, n in turn.items()
                     for key in {name, name.partition('@')[0]} if there.get(key, itself) < itself)

    def turn_of(i):
        early = min((turn[n] for n in matches[i] if turn[ARRIVES] < turn.get(n, 0) < turn[OWN]), default=None)
        if early is not None:
            return 0, early - len(turn)
        seen = min((turn[n] for n in matches[i] if n in turn), default=None)
        unit_used = min((there[n] for n in matches[i] if n in there), default=None)
        if i in begins or seen is not None and unit_used is None:
            if seen is None:
                return 6, 0
            after = bisect_right(ordered, (seen, 0))
            return 0, min((place for _, place in ordered[after:after + 5]), default=itself - 1) - 0.5, seen
        if unit_used is not None and unit_used < itself:
            return 0, unit_used
        if i in pressed or i in driver:
            return 1, 0
        if unit_used is not None:
            return 2, unit_used
        # No start of a unit used these. An interrupt may, or a start that goes another way.
        return (3, 0) if i in sure else (4, min(turn.get(n, 0) for n in matches[i])) if i in before else (5, 0) if i in used else (6, 0)

    protected = reserved | {i for i in objects if section[i] in keep}
    # Even a late function from one of these files needs its messages
    # available during a failed read. Keep what it names in front.
    protected.update(i for i, sources in readers.items() if any(section.get(r) in keep for r in sources))

    def arrive(some):
        """These functions and what only they read, in order. Then the last one that a unit uses before its card is in use, and
        the last one before the card's driver begins."""
        functions = {i: (*turn_of(i), i) for i in some}
        place = with_tables(functions, readers, writable, protected)
        # A new pool can push an early function across the first block
        # boundary. Keep those pools in front and follow their pointers too.
        keep = early_pools(place, sizes, separate_pools)
        if keep:
            place = with_tables(functions, readers, writable, protected | keep)
        place.update({i: (6, 0, i) for i in place if UNREAD.fullmatch(section[i])})
        order = sorted(place, key=place.get)
        def end(first):
            return next((key[i] for i in reversed(order) if place[i] < first), None)

        driven = end((2,))
        return spread([key[i] for i in order], driven), end((0, storage)), driven, set(place)

    # Not what brings it in, an entry from user space, or what an exception goes through
    starts_early = {i for i in code if START.fullmatch(section[i])}
    # and not what bird_late_setup() calls: until its end nobody can wait.
    setup = {(i, at) for i in code for at in inside[i] if 'bird_late_setup' in inside[i][at]}
    todo = list(setup)
    while todo:
        for one in calls[todo.pop()] - setup:
            if not any(map(REPORTS.fullmatch, inside[one[0]][one[1]])):
                setup.add(one)
                todo.append(one)
    ahead = middle_part((plain | starts_early) - late['timed'] - waiter - critical - {i for i, _ in setup}, matches, soon_listed) if middle is not None else []
    apart_too = {name: ahead if name == 'timed' else [] for name in late}

    def lists(name, some):
        order, soon_end, driven, placed = arrive(some)
        parts = apart_too[name]
        if parts and tables_in_middle:
            leave = protected | writable | {i for i in readers if UNREAD.fullmatch(section[i])}
            parts = middle_tables(parts, placed, readers, sizes, leave)
            added = set(parts) - set(apart_too[name])
            print(f'middle data: {len(added)} sections, {sum(sections[i]["sh_size"] for i in added)} bytes')
        first = [key[i] for i in parts]
        if first and middle:
            trailing = {key[i] for i in placed if i in objects or i in cold}
            first, order = longer(first, order, {key[i]: sections[i]['sh_size'] for i in key}, middle, trailing)
        return ([key[i] for i in sorted((plain - some - set(apart_too[name])) & patched)],
                [key[i] for i in sorted(plain - some - set(apart_too[name]) - patched)], order, soon_end, driven, files, first)
    return {name: lists(name, some) for name, some in late.items()}


def spread(names, before):
    """The probes of a test kernel (bird-late-test.h) go to different blocks, the last one to the end. Those that run while the
    card's driver is at work go behind what comes before it."""
    every = [x for x in names if x.startswith('.text.bird_probe_')]
    names = [x for x in names if x not in every]
    for own in (False, True):
        probes = [x for x in every if x.startswith('.text.bird_probe_rest_') == own]
        room = len(names) - names.index(before) - 1 if own and before else len(names) // 2
        for i, probe in enumerate(reversed(probes)):
            names.insert(len(names) - (2 * i + own) * room // (2 * len(probes)), probe)
    return names


def names(tree, out, linked):
    """The kernel's own list of names, if it has one, as scripts/link-vmlinux.sh makes it: each link moves it once more."""
    if '\nCONFIG_KALLSYMS=y\n' not in (tree / '.config').read_text():
        return False
    every = ['--all-symbols'] if '\nCONFIG_KALLSYMS_ALL=y\n' in (tree / '.config').read_text() else []
    arch = 'arch/arm64/include'
    paths = (arch, arch + '/generated', 'include', arch + '/uapi', arch + '/generated/uapi', 'include/uapi', 'include/generated/uapi')
    old = b''
    for turn in range(5):
        listed, made = out / f'names{turn}', out / f'names{turn}.o'
        listed.write_bytes(old)
        text = subprocess.run([tree / 'scripts/kallsyms', *every, '--pc-relative', listed], capture_output=True, check=True).stdout
        subprocess.run([CROSS + 'gcc', '-nostdinc', *(f'-I{x}' for x in paths), '-include', 'include/linux/kconfig.h', '-D__KERNEL__',
                        '-D__ASSEMBLY__', '-c', '-x', 'assembler-with-cpp', '-', '-o', made], input=text, cwd=tree, check=True)
        linked(out / 'vmlinux', made)
        found = subprocess.check_output([CROSS + 'nm', '-n', out / 'vmlinux'])
        now = subprocess.run(['sed', '-f', tree / 'scripts/mksysmap'], input=found, capture_output=True, check=True).stdout
        if now == old:
            (out / 'System.map').write_bytes(now)
            return True
        old = now
    raise SystemExit('the list of names never fits')


def apart(path, out, late, soon, before, files, ahead=()):
    """A copy whose late sections are called by their place, or an earlier line of the linker script would take them.

    The linker would also keep one of several equal texts, or end a short one in a longer one, wherever that arrives."""
    place = {name: n for n, name in reversed(list(enumerate(late)))}
    sooner = {name: n for n, name in enumerate(ahead)}
    with path.open('rb') as f:
        elf = ELFFile(f)
        found = {i: (label(i, s.name), s['sh_flags']) for i, s in enumerate(elf.iter_sections())
                 if ORDINARY.fullmatch(s.name) or COLD.fullmatch(s.name) or label(i, s.name) in place or label(i, s.name) in sooner}
        table, each, own = elf['e_shoff'], elf['e_shentsize'], elf.get_shstrndx()
        texts = bytearray(elf.get_section(own).data())
    data = bytearray(path.read_bytes())
    origins = {}
    for i, (name, flags) in found.items():
        struct.pack_into('<I', data, table + i * each, len(texts))
        if name in place:
            n = place[name]
            tag = '.ro' if flags & 7 == 2 else '.cold' if COLD.fullmatch(name) else ''
            part = (n > place.get(soon, -1)) + (n > place.get(before, -1))
            name = f'.bird_late.{part}.{n:06}{tag}'
        elif name in sooner:
            tag = '.ro' if flags & 7 == 2 else '.cold' if COLD.fullmatch(name) else ''
            name = f'.bird_late.m.{sooner[name]:06}{tag}'
        if i in files:
            origins[name] = files[i]
        texts += name.encode() + b'\0'
        if flags & 0x30:                                                        # SHF_MERGE, SHF_STRINGS
            struct.pack_into('<Q', data, table + i * each + 8, flags & ~0x30)
            struct.pack_into('<Q', data, table + i * each + 56, 0)
    struct.pack_into('<2Q', data, table + own * each + 24, len(data), len(texts))
    out.write_bytes(data + texts)
    return origins


def link(tree, obj, out, name, patched, fixed, late, soon, before, files, ahead):
    out = out / name
    out.mkdir(parents=True)
    script = (tree / 'arch/arm64/kernel/vmlinux.lds').read_text()
    rest = re.search(r'\*\(\.text \.text\.\[_0-9.*?\.text\.fixup\)', script).group(0)
    script = script.replace(rest, '*(.text .text.fixup)\n' + ''.join(f'*({s})\n' for s in patched)
                            + 'bird_fixed = .;\n' + ''.join(f'*({s})\n' for s in fixed) + 'bird_fixed_end = .;', 1)
    script = script.replace('*(.gnu.warning)', f'*(.gnu.warning) bird_rest = .; {rest} bird_rest_end = .;', 1)
    # The names that only a module's loading looks up. The first one comes long after the card's driver.
    script, exports = exported(script)
    end = ' __pecoff_data_size = '
    assert script.count(end) == 1
    script = script.replace(end, f""" .bird_late : {{
  bird_late = .;
  *(SORT_BY_NAME(.bird_late.m.*))
  . = ALIGN(4096);
  bird_middle_end = .;
  *(SORT_BY_NAME(.bird_late.0.*))
  bird_soon_end = .;
  *(SORT_BY_NAME(.bird_late.1.*))
  bird_driver_end = .;
  . = ALIGN(8);
  {exports}
  . = ALIGN(8);
  *(SORT_BY_NAME(.bird_late.2.*))
  . = ALIGN(4096);
  bird_late_end = .;
 }}
 . = ALIGN(0x10000);
""" + end)
    (out / 'vmlinux.lds').write_text(script)
    drop = ['--gc-sections'] if '\nCONFIG_LD_DEAD_CODE_DATA_ELIMINATION=y\n' in (tree / '.config').read_text() else []
    origins = apart(obj, out / 'vmlinux.o', late, soon, before, files, ahead)
    objects = [x for x in ('.vmlinux.export.o', 'init/version-timestamp.o') if (tree / x).exists()]

    def linked(to, *more):
        subprocess.run([CROSS + 'ld', '-EL', '-maarch64elf', '-z', 'noexecstack', '--no-warn-rwx-segments',
                        '--no-undefined', '-X', '--pic-veneer', '--fix-cortex-a53-843419', *drop, '-o', to,
                        '--emit-relocs', '-Map', out / 'vmlinux.map', '-T', out / 'vmlinux.lds',
                        '--whole-archive', out / 'vmlinux.o', *objects, '--no-whole-archive', *more],
                       cwd=tree, check=True)
    if not names(tree, out, linked):
        linked(out / 'vmlinux')
    (out / 'vmlinux.o').unlink()
    # Give both kinds of trace the same address-to-object map. Keep this
    # outside the kernel so local symbol names and module exports stay intact.
    rows = re.findall(r'^ (\.\S+)\s+(0x[\da-f]+)\s+(0x[\da-f]+) ', (out / 'vmlinux.map').read_text(), re.M)
    with (out / 'vmlinux.files').open('w') as f:
        for key, address, size in rows:
            if key in origins and int(address, 16) and int(size, 16):
                print(address, size, origins[key], file=f)
    if (tree / 'scripts/sorttable').exists():    # as Linux's own last step, or the start sorts its faults itself
        subprocess.run([tree / 'scripts/sorttable', out / 'vmlinux'], check=True)
    for only, to in (('-R', '.modinfo', '-R', '.bird_late'), 'Image'), (('-j', '.bird_late'), 'late'):
        subprocess.run([CROSS + 'objcopy', '-O', 'binary', '-S', *only, out / 'vmlinux', out / to], check=True)
    lines = subprocess.check_output([CROSS + 'nm', out / 'vmlinux'], text=True).splitlines()
    at = {line.split()[2]: int(line.split()[0], 16) for line in lines}
    assert at['bird_rest'] == at['bird_rest_end'], 'a function is in neither list'
    change = runpy.run_path(str(HERE.parents[1] / 'kernel/bird-boot/branch.py'))['change']
    image, behind, start = (out / 'Image').read_bytes(), (out / 'late').read_bytes(), at['bird_late'] - at['_text']
    assert len(image) <= start and len(behind) == at['bird_late_end'] - at['bird_late']
    whole = change(image + bytes(start - len(image)) + behind, 1)

    def packed(data):
        done = subprocess.run(['zstd', '-q', '-19', '-T1', '--check', '-c'], input=data, capture_output=True, check=True)
        return 16 + len(done.stdout)

    front = packed(whole[:len(image)])
    blocks = at['bird_middle_end'] - at['_text']
    middle = f', middle {blocks - start:7}, packed {packed(whole[start:blocks]):7}' if blocks > start else ''
    tail = packed(whole[blocks:]) if behind else 0
    return f'{name:9} late {len(behind):8} bytes, front {len(image):8}, packed front {front:8} = {front / SPEED:5.1f} ms, late {tail:8} = {tail / SPEED:5.1f} ms{middle}'


def main():
    asked = [x for x in sys.argv[1:] if re.fullmatch(r'--middle(=\d+)?', x)]
    middle = int(asked[0].partition('=')[2] or 0) << 10 if asked else None
    tables = '--middle-tables' in sys.argv[1:]
    if tables:
        if middle is None:
            raise SystemExit('--middle-tables needs --middle')
        asked.append('--middle-tables')
    onward = '--onward' in sys.argv[1:]
    if onward:
        asked.append('--onward')
    tree, out, *wanted = (x for x in sys.argv[1:] if x not in asked)
    tree, out = Path(tree).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        obj = separate(tree, Path(tmp))
        lists = fronts(tree, obj, middle, tables, onward)
        with ThreadPoolExecutor(4) as pool:
            for line in pool.map(lambda name: link(tree, obj, out, name, *lists[name]), wanted):
                print(line, flush=True)


if __name__ == '__main__':
    main()
