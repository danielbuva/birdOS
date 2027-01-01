# SPDX-License-Identifier: GPL-2.0-or-later
"""card-session replays: the linked SPL against a card as the boot ROM may leave it.

The card here has a state, unlike the script in spl_waits: each command is
answered only if a real card would answer it in that state, and data moves only
when both ends agree on the number of lines and the clock is one the card is in.
The ROM's two words in SRAM are written before the first instruction, and so are
the counter readings it leaves on its stack. What the stage notes of all this
for bird-boot is checked after every case.
All time here is synthetic.
"""
import random
import struct

OCR, RCA = 0x55198, 0x551a4      # where the ROM leaves them
MEDIA = 0x20028                  # eGON header: which card slot and copy
TICKS = 0x54e14, 0x54ea4, 0x54fec, 0x5505c        # the ROM's counter readings
SEEDS = 0x2a000, 0x31000, 0x3f000, 0x61000        # synthetic ones
NOTE, MAGIC = 0x200a0, 0x31534342                  # include/bird_card_note.h
UNFINISHED = 0x07000118          # bird-boot's and U-Boot's count: "BSF", then the number
BEGUN = 0x42435301               # there while a session has not led to bird-boot
# stage-watchdog: starts in a row that ended in the first stage or BL31, in a word of their own.
STAGE_WORD, STAGE_BEGUN, STAGE_TRIES = 0x07000104, 0x42435300, 3
LIGHT = 0x0300b120               # port I: the power light is pin 12
WATCHDOG = {0x030090b0: 0x14af, 0x030090b4: 1, 0x030090b8: 0xb1}     # 16 s, whole system
UNCLAIMED, CLOCK, STATUS, LINES, DESELECT, SETUP, TAKEN = range(1, 8)
GOOD_OCR, GOOD_RCA = 0xc0ff8000, 0x59b4
IDLE, READY, IDENT, STBY, TRAN, DATA, RCV, PRG = range(8)
FAST_DEFAULT, FAST_HIGH = 0x8100010b, 0x8100000b     # 25 and 50 MHz
SECOND = 512 - 16                # sectors from the first copy to the second
# Everything the first stage says to a card it takes over, up to the first read.
SCRIPT = (13, 55, 6, 7, 10, 9, 7, 55, 51, 6, 55, 6, 6)
FIRST_DATA = SCRIPT.index(51) + 1


class Card:
    """What the case says about the hand-over. Defaults are what the dump's ROM does."""

    def __init__(self, ocr=GOOD_OCR, rca=GOOD_RCA, state=TRAN, width=4, high=False, media=0,
                 status=0, not_ready=False, csd_v1=False, at=0, kind="", gone=False,
                 count=0, begun=0, stuck=False, retry=None):
        self.words = ocr, rca
        self.retry = retry    # expected status bits on a second CMD13, None for no retry
        self.state, self.width, self.high, self.media = state, width, high, media
        self.status, self.not_ready, self.csd_v1 = status, not_ready, csd_v1
        self.at, self.kind, self.gone = at, kind, gone
        self.count, self.begun, self.stuck = count, begun, stuck      # stuck: the clock chip takes no word


def untouched(**args):
    """The words or the boot source rule the session out: not one command differs."""
    return "claims", Card(**args)


def taken(**args):
    return "taken", Card(**args)


def refused(**args):
    """The claims look right and the card does not bear them out."""
    return "refused", Card(**args)


CASES = {
    "as-the-rom-leaves-it": taken(),
    "already-high-speed": taken(high=True),
    "one-line": taken(width=1),
    "one-line-high-speed": taken(width=1, high=True),
    "second-copy-at-sector-512": taken(media=0x10),
    "count-cleared": taken(count=0x42534600),
    "one-start-unfinished": untouched(count=0x42534601),
    "three-starts-unfinished": untouched(count=0x42534603),
    "a-session-that-never-ended": untouched(count=BEGUN),
    "words-zero": untouched(ocr=0, rca=0),
    "rca-zero": untouched(rca=0),
    "byte-addressed": untouched(ocr=0x80ff8000),
    "card-was-busy": untouched(ocr=0x40ff8000),
    "words-garbage": untouched(ocr=0x1234abcd, rca=0x5a5a0000),
    "sram-all-ones": refused(ocr=0xffffffff, rca=0xffffffff),
    "another-address": refused(rca=GOOD_RCA ^ 1),
    "swapped-or-power-cycled": refused(state=IDLE, width=1),
    "left-ready": refused(state=READY, width=1),
    "left-identified": refused(state=IDENT, width=1),
    "deselected": refused(state=STBY),
    "mid-read": refused(state=DATA),
    "mid-write": refused(state=RCV),
    "programming": refused(state=PRG),
    "not-ready-for-data": refused(not_ready=True),
    "error-out-of-range": refused(status=1 << 31),
    "error-illegal-command": refused(status=1 << 22),
    "error-card-locked": refused(status=1 << 25),
    "sdsc-behind-sdhc-words": refused(csd_v1=True),
    "no-card": refused(gone=True),
    "cmd6-high-speed-refused": refused(kind="hs-refused", at=len(SCRIPT)),
}
# Each command of the script failing once, in each way it can.
for n, index in enumerate(SCRIPT, 1):
    kinds = ["crc", "none", "end"] + (["data-crc", "data-none"] if index == 51 or n in (10, 13) else [])
    if index == 7 and n == SCRIPT.index(7) + 1:
        kinds = []                 # deselect: the card gives no answer to lose
    for kind in kinds:
        CASES[f"{kind}@{n}-cmd{index}"] = refused(at=n, kind=kind)
# The controller's own clock update never finishing, at each one the session makes.
for n in (1, 2, 3):
    CASES[f"clock-stuck-{n}"] = refused(kind="clock", at=n)

# With stage-watchdog only.
STAGE_CASES = {
    "an-old-wake-word": taken(begun=0x57414b45),
    "ended-there-once": untouched(begun=STAGE_BEGUN + 1),
    "ended-there-twice": untouched(begun=STAGE_BEGUN + 2),
    "ended-there-three-times": untouched(begun=STAGE_BEGUN + 3),
    "ended-there-often": untouched(begun=STAGE_BEGUN + 255),
    "ended-there-after-an-unfinished-start": untouched(count=0x42534601, begun=STAGE_BEGUN + 1),
    "ended-there-three-times-and-the-word-stays": untouched(begun=STAGE_BEGUN + 3, stuck=True),
    "ended-there-three-times-after-an-unfinished-start": untouched(count=0x42534602, begun=STAGE_BEGUN + 3),
}


# The first CMD13 can report a damaged command from before this program.
# Only that bit alone earns one more question. Keep the original note.
CRC_ERROR = 1 << 23
RETRY_CASES = {
    "previous-command": taken(status=CRC_ERROR, retry=0),
    "crc-again": refused(status=CRC_ERROR, retry=CRC_ERROR),
    "error-on-recheck": refused(status=CRC_ERROR, retry=1 << 22),
    "no-recheck-reply": refused(status=CRC_ERROR, retry=0, kind="none", at=2),
    "crc-and-illegal": refused(status=CRC_ERROR | (1 << 22)),
}


class Session:
    def __init__(self, boot, name):
        self.b, self.name = boot, name
        self.expect, self.card = {**CASES, **STAGE_CASES, **RETRY_CASES}[name]
        c = self.card
        self.state, self.width, self.high = c.state, c.width, c.high
        self.rca, self.status = GOOD_RCA, c.status
        self.script = SCRIPT if c.retry is None else (13, *SCRIPT)
        self.app = False
        self.sent = []             # before the first CMD0
        self.all = []
        self.clocks = 0
        self.cmd0 = 0
        self.injected = False
        self.started = None        # synthetic time of the fault
        self.gave_up = None        # synthetic time of the first CMD0

    def words(self):
        ocr, rca = self.card.words
        self.b.uc.mem_write(OCR, ocr.to_bytes(4, "little"))
        self.b.uc.mem_write(RCA, rca.to_bytes(4, "little"))
        self.b.uc.mem_write(MEDIA, bytes([self.card.media]))
        for at, value in zip(TICKS, SEEDS):
            self.b.uc.mem_write(at, value.to_bytes(4, "little"))
        self.b.host[0xc] = 0
        self.b.regs[UNFINISHED] = self.card.count
        self.b.regs[STAGE_WORD] = self.card.begun
        if self.card.media == 0x10:
            # The ROM took the copy at sector 512, so the images are read from there on too.
            self.b.base += SECOND
            self.b.expected = [(lba + SECOND, n) for lba, n in self.b.expected]

    def outcome(self):
        """How far the note should say the session got."""
        c = self.card
        if self.expect != "refused":
            return TAKEN if self.expect == "taken" else UNCLAIMED
        if c.retry is not None:
            return STATUS
        if c.kind == "clock":
            return CLOCK if c.at <= 2 else SETUP
        if c.kind:
            return STATUS if c.at == 1 else LINES if c.at <= 3 else DESELECT if c.at == 4 else SETUP
        return SETUP if c.csd_v1 else STATUS

    def note(self):
        magic, outcome, ocr, rca, status, *ticks = struct.unpack("<9I", self.b.uc.mem_read(NOTE, 36))
        assert (magic, ocr, rca, tuple(ticks)) == (MAGIC, *self.card.words, SEEDS), (self.name, hex(magic), ticks)
        assert outcome == self.outcome(), (self.name, outcome, self.outcome())
        # The card's own status word, or zero if CMD13 was never answered.
        if self.name in RETRY_CASES:
            assert status == 0x900 | self.card.status, (self.name, hex(status))
        elif outcome > STATUS:
            assert status == 0x900, (self.name, hex(status))
        elif outcome < STATUS or self.card.kind or self.card.gone:
            assert not status, (self.name, hex(status))
        elif status:
            assert status & 0xfff99f08 != 0x900, (self.name, hex(status))

    def clock(self):
        """A clock-only controller command. True makes it hang."""
        # Updates before the card is taken over are today's, so only the session's count.
        if self.card.kind != "clock" or not self.b.uc.mem_read(self.b.sym["bird_session"], 1)[0]:
            return False
        self.clocks += 1
        if self.clocks != self.card.at:
            return False
        self.injected, self.started = True, self.b.now
        return True

    def answer(self, rint, words=()):
        self.b.host[0x38] = rint
        for i, value in enumerate(words):
            self.b.host[0x20 + 4 * i] = value
        return True

    def command(self, index, cmd):
        """True when the card state decides the outcome, False to let the usual model answer."""
        arg, data = self.b.host[0x1c], bool(cmd & (1 << 9))
        self.all.append(index)
        app, self.app = self.app, index == 55
        if index == 0:
            if not self.cmd0:
                self.gave_up = self.b.now
            self.cmd0 += 1
            if self.card.gone:
                return self.answer(4)      # CMD0 has no answer to miss
            self.state, self.width, self.high, self.rca, self.status = IDLE, 1, False, GOOD_RCA, 0
            return False
        if not self.cmd0:
            self.sent.append(index)
            if self.expect != "claims" and len(self.sent) <= len(self.script):
                # 25 MHz until the card has confirmed high speed.
                assert self.b.regs[0x03001830] == FAST_DEFAULT, (self.name, index)
        if self.card.gone:
            return self.answer(0x100)
        mine = arg >> 16 == self.rca
        legal = {8: self.state == IDLE,
                 55: self.state == IDLE and not arg or self.state >= STBY and mine,
                 41: app and self.state in (IDLE, READY),
                 2: self.state == READY,
                 3: self.state in (IDENT, STBY),
                 9: self.state == STBY and mine,
                 10: self.state == STBY and mine,
                 7: self.state in (STBY, TRAN, DATA),
                 13: self.state >= STBY and mine,
                 6: self.state == TRAN,
                 51: self.state == TRAN and app,
                 16: self.state == TRAN,
                 17: self.state == TRAN,
                 18: self.state == TRAN}.get(index, True)
        if not legal:
            return self.answer(0x100)
        fault = not self.cmd0 and self.card.at == len(self.sent) and self.card.kind not in ("", "clock")
        if fault:
            self.injected, self.started = True, self.b.now
            kind = self.card.kind
            if kind in ("crc", "none", "end"):
                return self.answer({"crc": 0x40, "none": 0x100, "end": 0x8000}[kind])
            if kind == "data-none":
                return self.answer(4)
            if kind == "data-crc":
                self.b.fifo = [0x5a5a5a5a] * (self.b.host[0x14] // 4)
                return self.answer(4 | 8 | 0x80)
        # The card moves on.
        if index == 8:
            return False
        if index == 41:
            self.state = READY
        elif index == 2:
            self.state = IDENT
        elif index == 3:
            self.state, self.rca = STBY, 1     # the address the usual model hands out
            return False
        elif index == 7:
            if mine:
                self.state = TRAN
            elif self.state >= TRAN:
                self.state = STBY
        elif index == 13:
            value = self.state << 9 | (0 if self.card.not_ready else 0x100) | self.status
            if not self.cmd0 and self.card.retry is not None:
                self.status = self.card.retry
            return self.answer(4, [value])
        elif index == 10:
            cid = self.b.dma.cid() if self.b.dma else [0x11223344, 0x55667788, 0xabcdef01, 0x12345678]
            return self.answer(4, list(reversed(cid)))
        elif index == 9 and self.card.csd_v1 and not self.cmd0:
            return self.answer(4, list(reversed([0x002e0032, 0x5b5a83c8, 0x3bf6dbff, 0x92800001])))
        elif index == 6 and app:
            self.width = 4 if arg == 2 else 1
        if data:
            # Both ends must agree, or a real card's blocks arrive as noise.
            assert (1, 4, 8)[self.b.host[0xc]] == self.width, (self.name, index, self.width)
            clock = self.b.regs[0x03001830]
            assert clock != FAST_HIGH or self.high, (self.name, index, "50 MHz to a default speed card")
        if index == 6 and not app and data:
            if fault and self.card.kind == "hs-refused":
                status = bytearray(64)
                status[13], status[16] = 3, 0x0f
                self.b.fifo = [int.from_bytes(status[i:i + 4], "little") for i in range(60, -1, -4)]
                return self.answer(4 | 8)
            if arg >> 31 and arg & 15 == 1:
                self.high = True
        return False

    def blinks(self, uc, address):
        """Every write outside the card's controller. True: the clock chip doesn't take it."""
        if address == LIGHT + 0x10:
            self.lights = getattr(self, "lights", 0) + 1
            if self.lights == 3:
                self.b.result = "blinks"
                uc.emu_stop()
        return self.card.stuck and address == STAGE_WORD

    def check(self):
        b, c = self.b, self.card
        if 0 <= c.begun - STAGE_BEGUN - STAGE_TRIES < 256 and "bird_first" in b.sym and not c.stuck:
            # Three ended there: the light, no card and no RAM, no watchdog, and all tries for the next switch-on.
            assert b.result == "blinks" and b.regs[LIGHT + 4] >> 16 & 15 == 1, self.name
            assert b.regs[STAGE_WORD] == 0 and b.regs.get(UNFINISHED) == c.count, self.name
            assert not self.all and not any(b.regs.get(at) for at in WATCHDOG), self.name
            return
        self.note()
        assert b.pc == (b.sym["hang"] if c.gone else b.sym_atf), (self.name, hex(b.pc))
        assert b.uc.mem_read(b.sym["bird_session"], 1) == b"\0", self.name
        assert b.uc.mem_read(b.sym["bird_full_waits"], 1) == b"\1", self.name
        # Whatever is believed runs under the watchdog, and the next start would know.
        begun = self.expect != "claims"
        if "bird_first" in b.sym:
            # stage-watchdog: at every start, and bird-boot's count is never touched.
            before = c.begun - STAGE_BEGUN if 0 < c.begun - STAGE_BEGUN < 256 else 0
            begun = before < STAGE_TRIES
            assert b.regs.get(UNFINISHED) == c.count, (self.name, hex(b.regs.get(UNFINISHED)))
            assert b.regs.get(STAGE_WORD) == (STAGE_BEGUN + before + 1 if begun else c.begun), (self.name, hex(b.regs.get(STAGE_WORD)))
            assert b.uc.mem_read(b.sym["bird_last"], 1)[0] == (not begun), self.name
        else:
            assert b.regs.get(UNFINISHED) == (BEGUN if begun else c.count), (self.name, hex(b.regs.get(UNFINISHED)))
        for at, value in WATCHDOG.items():
            assert b.regs.get(at, 0) == (value if begun else 0), (self.name, hex(at), b.regs.get(at))
        if self.expect == "claims":
            # Today's first command is the first thing the card hears.
            assert not self.sent and self.all[0] == 0 and self.cmd0 == 1, (self.name, self.all[:4])
        elif self.expect == "taken":
            assert not self.cmd0 and not b.inits and not b.polls, (self.name, self.all)
            assert tuple(self.sent[:len(self.script)]) == self.script, (self.name, self.sent)
            assert self.width == 4 and self.high
        else:
            assert self.cmd0 >= 1, (self.name, "kept a doubtful session")
            if c.kind:
                assert self.injected, (self.name, self.sent)
            assert tuple(self.sent) == self.script[:len(self.sent)], (self.name, self.sent)
            if self.name in RETRY_CASES:
                assert self.sent == [13] * (1 if c.retry is None else 2), (self.name, self.sent)
            if c.gone:
                assert not b.transfers and b.now < 5_000_000
                return
            # One full setup follows, with today's first short waits.
            assert self.cmd0 == 1 and b.inits == 1, (self.name, self.cmd0)
            assert self.width == 4 and self.high
        assert b.transfers == b.expected and not b.fifo, (self.name, b.transfers)
        b.check_images()


def replays(Boot, pkg, sd, *, status_retry=False):
    worst, where, times = 0, "", {}
    base = Boot(pkg, sd.BOTH, session="words-zero").session.gave_up   # today's first CMD0
    cases = {**CASES, **(STAGE_CASES if "bird_first" in pkg.sym else {})}
    if status_retry:
        cases.update(RETRY_CASES)
    for i, name in enumerate(cases):
        try:
            b = Boot(pkg, sd.BOTH, low=bool(i % 2), session=name)
            b.session.check()
        except Exception as e:
            raise AssertionError(f"card session case={name!r}") from e
        s = b.session
        if s.expect == "refused" and not s.card.gone:
            lost = times[name] = s.gave_up - base      # synthetic time added before CMD0
            if lost > worst:
                worst, where = lost, name
    # A read going wrong after an adopted setup: the recovery identifies the
    # same card from CMD0 and must recognise what the session said of it.
    dma = getattr(b, "dma", None)
    if dma:
        for part, *_ in dma.tables:
            for mode in ("crc", "stuck", "cid", "capacity"):
                boot = Boot(pkg, sd.BOTH, fail=part if mode in ("cid", "capacity") else 0,
                            fault=(part, mode), session="as-the-rom-leaves-it")
                try:
                    assert boot.session.cmd0 == 1 and boot.inits == 1
                    if mode in ("cid", "capacity") and part < 5:
                        assert boot.pc == boot.sym["hang"]
                    elif mode in ("cid", "capacity"):
                        assert boot.pc == boot.sym_atf     # SPL goes on without the tree, as today
                    else:
                        assert boot.pc == boot.sym_atf
                        boot.check_images()
                except Exception as e:
                    raise AssertionError(f"card session then IDMA {mode=}, {part=}") from e
    # Waits of a refused session, on the synthetic clock: what a timeout can add.
    assert worst <= 45_000, (where, worst)
    if "bird_first" in pkg.sym:
        gives_up(Boot, pkg, sd)
    print(f"PASS {len(cases)} card session replays and {4 * len(dma.tables) if dma else 0} read faults after one. "
          "Every doubt ends in today's setup from CMD0, and no failed wait in the session passes its 20 ms limit.")


def gives_up(Boot, pkg, sd):
    """panic(), as a failed memory set-up ends: a restart after half a second, but none if nobody can count them."""
    import unicorn
    for name, restarts in (("as-the-rom-leaves-it", True), ("ended-there-three-times-and-the-word-stays", False)):
        b = Boot(pkg, sd.BOTH, session=name)
        before = {at: b.regs.get(at, 0) for at in WATCHDOG}
        where = []
        b.uc.hook_add(unicorn.UC_HOOK_CODE, lambda cpu, pc, *_: where.append(pc), begin=pkg.sym["reset_cpu"], end=pkg.sym["reset_cpu"] + 256)
        b.uc.emu_start(pkg.sym["panic_finish"], 0, count=100_000)
        after = {at: b.regs.get(at, 0) for at in WATCHDOG}
        assert where and where[-1] in where[-50:-1], (name, "reset_cpu ends")
        assert (after[0x030090b8] == 1) == restarts, (name, after)
        assert restarts or after == before, (name, after)
    boot = Boot(pkg, sd.BOTH, fel=True)
    assert not boot.regs.get(STAGE_WORD) and not any(boot.regs.get(at) for at in WATCHDOG), "a start over USB is not watched"
    print("PASS a first stage that gives up: a restart, but a stop if nobody can count. A start over USB is not watched.")
