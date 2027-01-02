# SPDX-License-Identifier: GPL-2.0-or-later
"""The boot card while Linux still needs it for its own code. See docs/KERNEL_SPLIT.md."""
from collections import Counter
from pathlib import Path
import re
import struct
import subprocess
import sys


ARCHIVE = 'bird-initramfs.cpio.gz'
SECTOR, LANDING = 512, 32 << 10    # bird-late.c, fetch()


def transfers(front, table, archive, left, copy):
    """(block, piece, byte offset in the file, bytes) for each read Linux must make.

    A piece begins with the sector it shares with the preceding block. Its
    leading bytes count against the size of the landing area as well.
    """
    packed, count = struct.unpack_from('<2I', front, table)
    if not 0 <= copy < left <= packed <= len(archive):
        raise ValueError('no split handover')
    first = packed - left
    previous = None
    for block in range(count):
        start, size = struct.unpack_from('<2I', front, table + 16 + block * 16)
        if start < first:
            continue
        if start != (first if previous is None else previous) or not size or start + size > packed:
            raise ValueError('unexpected block boundaries')
        previous = start + size
        at = len(archive) - packed + start
        for piece, offset in enumerate(range(at // SECTOR * SECTOR, at + size, LANDING)):
            amount = min(LANDING, ((at + size - offset + SECTOR - 1) // SECTOR) * SECTOR)
            yield block, piece, offset, amount
    # U-Boot's copy of the middle part comes last. Linux never asks
    # the card for it on this path.
    if previous != packed - copy:
        raise ValueError('missing last block')


# Issue the same write again from a running core after the first failed
# read has exhausted its retries. The watchdog can fire before the next
# 1 ms check. A subsequent repair of the count is too late in that case.
RECLEAR = r'''    if (rtc != MAP_FAILED && !access(T "chosen/bird,late-archive", F_OK)
        && strstr(log, "bird.late_cleared=")) {
        for (int i = 0; i < 3000 && !(rtc[0x118 / 4] & 255); i++) usleep(1000);
        errno = 0;
        if (rtc[0x118 / 4] == 0x42534601 && clear_unfinished("", 1) < 0 && errno == EBUSY
            && rtc[0x118 / 4] == 0x42534601) {
            /* The faulting core can still be sending its trail directly
             * to the UART. Delay only this report, never the write. */
            usleep(50000);
            if (rtc[0x118 / 4] == 0x42534601)
                puts("card test: refused a late clear");
        }
    }
'''


# One case only, in a new synthetic disk. Like bird-init, PID 1 blocks
# SIGINT and handles it in process context. Stopping at sync would leave
# a deleted file with a live owner. Its last close must come first.
CLOSE_DATA = r'''    if (strstr(log, "check.close=1") && !access(T "chosen/bird,late-archive", F_OK)) {
        sigset_t mask;
        sigemptyset(&mask);
        sigaddset(&mask, SIGINT);
        mkdir("/data", 0755);
        for (int i = 0; i < 500 && access("/dev/mmcblk0p2", F_OK); i++) usleep(10000);
        if (!sigprocmask(SIG_BLOCK, &mask, NULL) && !mount("/dev/mmcblk0p2", "/data", "exfat", 0, NULL)) {
            int sig = signalfd(-1, &mask, SFD_CLOEXEC);
            struct signalfd_siginfo info;
            int fd = open("/data/open", O_RDWR | O_CREAT | O_EXCL, 0600);
            if (fd >= 0 && write(fd, "x", 1) == 1 && !fsync(fd) && !unlink("/data/open") && !syncfs(fd)) {
                puts("card test: DATA busy");
                fflush(stdout);
                if (read(sig, &info, sizeof info) == sizeof info && info.ssi_signo == SIGINT
                        && !close(fd) && !umount("/data")) {
                    /* The restart notifier writes directly to the UART.
                     * Drain the tty first so its bytes cannot be overtaken.
                     * This measures the order, never delays the actual close. */
                    if (puts("card test: DATA closed") >= 0 && !fflush(stdout)
                            && !tcdrain(STDOUT_FILENO))
                        reboot(RB_AUTOBOOT);
                    perror("card test: report or restart");
                }
            }
        }
    }
'''


# Reaching /init alone proves little. Check a real file on the disk, even on
# the whole kernel after a restart. No file or directory is written on the card.
READ_CARD = r'''    mkdir("/check", 0755);
    for (int i = 0; i < 500 && access("/dev/mmcblk0p1", F_OK); i++) usleep(10000);
    if (!mount("/dev/mmcblk0p1", "/check", "vfat", MS_RDONLY, 0)) {
        int f = open("/check/extlinux/extlinux.conf", O_RDONLY);
        char name[10];
        if (read(f, name, sizeof name) == sizeof name && !memcmp(name, "LABEL BIRD", sizeof name))
            puts("card test: read the selector");
        close(f);
        umount("/check");
    }
'''


# Only the writable case uses the rest of the disposable image. The
# boot partition has 100 MiB, leaving a gap before this small volume.
DATA_START = 144 << 20
DATA_SIZE = 64 << 20


def make_data(image):
    part = image.with_name('exfat')
    with part.open('wb') as output:
        output.truncate(DATA_SIZE)
    subprocess.run(['mkfs.exfat', '-q', '-c', '128K', part], check=True)
    with image.open('r+b') as out, part.open('rb') as source:
        out.seek(DATA_START)
        while chunk := source.read(1 << 20):
            out.write(chunk)
    part.unlink()


def check_data(image):
    """QEMU has exited. Check both boot regions and every allocated cluster in place."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kernel/rocknix/provision'))
    try:
        import card_whole
    finally:
        sys.path.pop(0)

    class Data(card_whole.Volume):
        def read(self, at, size):
            if at < 0 or at + size > DATA_SIZE:
                raise ValueError('read outside the test volume')
            return super().read(DATA_START + at, size)

    v = Data(image)
    if v.flags or v.doubts or v.faults() or v.lost or v.unaccounted() or v.files:
        return [f'DATA after reboot: flags {v.flags}, unclaimed {v.unaccounted()}, '
                f'doubts {v.doubts}, faults {v.faults()}, files {len(v.files)}']
    return []


def payload_sectors(fast, archive, plan):
    """No faults. Count a shared sector each time it is requested."""
    left, = struct.unpack_from('<I', fast, 56)
    front = (len(fast) + SECTOR - 1) // SECTOR
    prefix = (len(archive) - left + SECTOR - 1) // SECTOR
    return front, prefix, sum(size // SECTOR for _, size in plan)


def cases(row, words, front, table, fast, archive, layout):
    length, left, middle = struct.unpack_from('<Q2I', fast, 48)
    if length != struct.unpack_from('<I', front, table)[0]:
        raise ValueError('FAST and the table disagree')
    copy = 0
    if middle:
        address = table + 16 + layout['BLOCKS'] * 16 + layout['ARCHIVE']
        at, copy = struct.unpack_from('<2I', front, address)
        if not copy or at + copy != length:
            raise ValueError('bad copy of the middle part')
    blocks, = struct.unpack_from('<I', front, table + 4)
    reads = list(transfers(front, table, archive, left, copy))

    plan = tuple((offset // SECTOR, amount) for _, _, offset, amount in reads)
    if len(set(plan)) != len(plan):
        raise ValueError('two late pieces use the same start sector and length')
    sectors = Counter(pos for pos, _ in plan)

    def one(name, absent=0, missed=0, target=0, order='', block=0, reason=None, args='', **extra):
        options = dict(tf1=absent, order=order, plan=plan, blocks=blocks, **extra)
        if missed:
            # A short final piece and the following block can *start* at
            # the very same sector. The core needing code can read either first.
            sector, size = plan[target]
            options['target'] = target
            fault = f'timeout:{size}' if sectors[sector] > 1 else 'timeout'
            options['spoiled'] = (fault, ARCHIVE, sector * SECTOR, missed)
        if not args:
            args = f'bird.late_{order or "before"}={block or 1} '
        if reason:
            return row('TF1 ' + name, 'U-Boot', None, 0x01, words(args), restarts=1, again=True, why=reason, **options)
        return row('TF1 ' + name, 'fast', None, None, words(args), **options)

    yield one('good')
    yield one('absent once', 1)
    yield one('absent twice', 2)
    yield one('absent three times', 3)
    yield one('absent until restart', 4, reason='the card is missing')
    for index, (block, piece, _, _) in enumerate(reads):
        where = f'block {block} piece {piece}'
        yield one('absent at ' + where, 1, prefix=index, args=f'bird.late_prefix={block * 256 + piece} ')
        yield one('timeout ' + where, 0, 1, index)
        yield one('six alone ' + where, 0, 6, index, 'before', block)
        for order in ('before', 'between', 'after'):
            yield one(f'timeout {order} PF6 {where}', 1, 1, index, order, block)
            yield one(f'six {order} PF6 {where}', 1, 6, index, order, block)
    for index in dict.fromkeys((0, len(reads) - 1)):
        block, piece, _, _ = reads[index]
        for order in ('before', 'between', 'after'):
            # Both limits at once. Each last retry must still get a turn.
            yield one(f'last retries {order} PF6 at {block}.{piece}', 3, 6, index, order, block)
            # Before the driver begins, only the recovery start can sample the switch.
            yield one(f'exhausted {order} PF6 at {block}.{piece}', int(order != 'before'), 7, index, order, block,
                      "the card can't be read")
    index = len(reads) - 1
    block = reads[index][0]
    # With this link the final piece holds no code that a normal start uses.
    # Check that a thread with no waiting core also has a way out.
    # Only the test kernel installs the immediate wake hook. While a
    # background read is pending, sleep must finish the read or refuse.
    # Fourteen delayed retries exceed the five-second suspend deadline
    # but stay below the sixteen attempts that trigger full recovery.
    armed = 'test: code stays on the card'
    complete = 'test: all code is there before 3'
    yield one('Linux sleeps', args='bird.late_wait=1 ', slow=16,
              lines=(armed, complete, 'slept=6', 'then=524288', 'bird-late: all'))
    yield one('Linux refuses sleep', 0, 14, index, 'after', args='bird.late_wait=1 ', slow=16,
              lines=(armed, 'slept=-1', 'then=524288', 'Linux read on.* 14 errors', 'bird-late: all'))
    yield one('Linux switches off', args='bird.late_wait=2 ', slow=16,
              lines=(armed, complete, 'reboot: Power down'))
    yield one('fifteen in the background', 1, 15, index, 'after', args='bird.late_after=1 ')
    yield one('exhausted in the background', 1, 16, index, 'after', reason="the card can't be read in the background",
              args='bird.late_after=1 ')
    yield one('close DATA before recovery', 1, 16, index, 'after', reason="the card can't be read in the background",
              args='bird.late_after=1 check.close=1 ', close_data=True)
    yield one('exhausted after clearing the count', 1, 7, index, 'after', block, "the card can't be read",
              f'bird.late_cleared={block} ', cleared=True)


def check(options, text, said, start):
    """Never count an untriggered injection, an inverted order, or a start without the disk as a pass."""
    problems = []
    events = [line for line in said if line.startswith('TF1: ')]
    samples = [line for line in events if ' PF6 ' in line]
    faults = [line for line in events if ' timeout ' in line]
    absent = options['tf1']
    # When the first kernel restarts before its rescan only the second one sees the pin.
    if len(samples) <= absent or any(line != f'TF1: PF6 {i + 1} {"absent" if i < absent else "present"}'
                                    for i, line in enumerate(samples)):
        problems.append(f'card detect {samples}')
    if 'spoiled' in options:
        _, file, at, count = options['spoiled']
        sector = start[file] + at // SECTOR
        if len(faults) != count or any(line != f'TF1: timeout CMD18 {sector} {"0x100" if i else "0x104"}'
                                       for i, line in enumerate(faults)):
            problems.append(f'missed answers at {sector} {faults}')
        if faults:
            size = options['plan'][options['target']][1]
            # Check the actual command preceding every timeout, independent
            # of the transfer order and even when the kernel restarted.
            command = None
            for line in events:
                if line.startswith(('TF1: CMD18 ', 'TF1: CMD17 ')):
                    command = line.split()[1:4]
                if ' timeout ' in line and command != ['CMD18', str(sector), str(size)]:
                    problems.append(f'wrong read of sector {sector}: {command}, wanted {size} bytes')
                    break
        if len(samples) > absent and faults and options['order']:
            first, found = events.index(samples[0]), events.index(samples[absent])
            begin, end = events.index(faults[0]), max(i for i, line in enumerate(events) if ' timeout ' in line)
            if not {'before': end < first, 'between': first < begin <= end < found, 'after': begin > found}[options['order']]:
                problems.append('order of card detect and timeout')
    elif faults:
        problems.append('unexpected timeout')
    if options.get('close_data'):
        if not re.search(r"^count=42534601\n.*?^cleared=00000000\n.*?^card test: DATA busy\n"
                         r".*?^card test: DATA closed\n.*?the card can't be read in the background.*?^count=42534602$",
                         text, re.M | re.S):
            problems.append('PID 1 must put DATA away before recovery')
    if options.get('cleared'):
        between = re.search(r"^count=42534601\n.*?^cleared=00000000\n(.*?)^count=42534602$", text, re.M | re.S)
        if not between or "the card can't be read" not in between[1]:
            problems.append('the unfinished count was not cleared before the failure and restored on restart')
        # A second core may print before or after the restart message.
        if not between or "card test: refused a late clear\n" not in between[1]:
            problems.append('a late clear must fail before the watchdog fires')
    if not options.get('again'):
        done = re.search(r'bird-late: Linux read on from sector (\w+), (\d+) parts, (\d+) errors', text)
        all_in = "bird-late: all %d blocks in place" % options['blocks']
        if not done or int(done[2]) != len(options['plan']) or int(done[3]) != len(faults) or all_in not in text:
            problems.append('late reads')
        # Account for every piece and retry, including the shared sectors. A
        # retry is at the interrupted piece, not the start of the block.
        expected = Counter((start[ARCHIVE] + pos, size) for pos, size in options['plan'])
        if 'spoiled' in options:
            expected[sector, options['plan'][options['target']][1]] += count
        first = min(pos for pos, _ in expected)
        last = max(pos + size // SECTOR for pos, size in expected)
        sent = Counter((int(line.split()[2]), int(line.split()[3])) for line in events
                       if line.startswith('TF1: CMD18 ') and first <= int(line.split()[2]) < last)
        if 'prefix' in options and samples:
            before = tuple((int(line.split()[2]) - start[ARCHIVE], int(line.split()[3]))
                           for line in events[:events.index(samples[0])]
                           if line.startswith('TF1: CMD18 ') and first <= int(line.split()[2]) < last)
            at = options['prefix']
            if before != options['plan'][:at]:
                problems.append(f'expected the first {at} pieces at the negative sample, got {len(before)}')
        if any(first <= int(line.split()[2]) < last for line in events if line.startswith('TF1: CMD17 ')):
            problems.append('unexpected single-sector read of late code')
        if expected != sent:
            problems.append(f'missing reads {expected - sent}, extra reads {sent - expected}')
    if 'test: TF1 power off before the last block' in text:
        problems.append('power-off requested while late code was outstanding')
    # An interrupted /init can already have printed a count or read a
    # file. Require a read by the kernel that actually finished.
    last = re.split(r'^count=[0-9a-f]{8}$', text, flags=re.M)[-1]
    if 'card test: read the selector' not in last.splitlines():
        problems.append('no disk')
    return problems


# These names include the routines which absorb smaller static helpers
# with GCC 14. Show the card wait loops separately. The number of trips
# through a loop depends on when this particular guest gets an answer.
GUARD = set("""
bird_late_restart retry_block bird_late_serve bird_late_background bird_late_now
bird_late_close bird_late_ends
mmc_rescan mmc_recheck_boot_card sunxi_mmc_before_reset sunxi_mmc_request
sunxi_mmc_set_ios sunxi_mmc_handle_manual_stop sun6i_rtc_nvmem_write bird_late_write_count
""".split())
OTHER = set("""
bird_late_stuck bird_late_read bird_late_part bird_late_rest bird_card_read
mmc_gpio_get_cd mmc_power_off bird_card_begin bird_card_done
""".split())


def areas(symbols):
    """Text ranges from nm -n -S on the vmlinux used to make this FAST."""
    end = 0
    for line in symbols.splitlines():
        row = line.split()
        if len(row) != 4 or row[2] not in ('T', 't') or row[3].split('.')[0] not in GUARD | OTHER:
            continue
        first, size = (int(x, 16) for x in row[:2])
        if first < end or not size or size > 1 << 20 or (first | size) & 3:
            raise ValueError(f'unexpected instruction range {line}')
        end = first + size
        yield row[3], first, end


def prepare_count(path, functions):
    """A fresh table for count-card.c, including after a retry on a busy host."""
    if not functions or len(functions) > 128:
        raise ValueError('check the linked kernel symbols')
    with path.open('wb') as f:
        f.write(struct.pack('=Q', len(functions)))
        for _, first, end in functions:
            f.write(struct.pack('=QQ', first, end))
        f.truncate(f.tell() + sum((end - first) // 4 * 8 for _, first, end in functions))


def report_count(path, functions):
    """First instruction hits are a cross-check, not necessarily the number of calls."""
    data = path.read_bytes()
    offset = 8 + len(functions) * 16
    used = set()
    rows = []
    for name, first, end in functions:
        n = (end - first) // 4
        hits = struct.unpack_from(f'={n}Q', data, offset)
        offset += n * 8
        base = name.split('.')[0]
        if any(hits):
            used.add(base)
        rows.append(('guard' if base in GUARD else 'other', name, n, hits[0], sum(hits)))
    if offset != len(data) or not {'mmc_rescan', 'sunxi_mmc_request', 'bird_late_background'} <= used:
        raise ValueError('no instruction counts for this split link')
    print('   group function linked_instructions first_instruction_hits instructions_executed')
    for row in sorted(rows):
        print('  ', *row)
