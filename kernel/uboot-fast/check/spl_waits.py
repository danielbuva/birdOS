# SPDX-License-Identifier: GPL-2.0-or-later
"""Card setup scripts for the linked legacy SPL. All time here is synthetic."""
from dataclasses import dataclass, field
import random

READY = (0, 8, 55, 41, 2, 3, 9, 7, 55, 51, 6, 55, 6, 6)
# How much of the high-speed script has been issued when the fault
# occurs. CMD55 and CMD6 have distinct jobs at different points.
FAULTS = {f"cmd-{i}": i for i in range(1, len(READY) + 1)}
FAULTS.update({f"clock-{i}": n for i, n in enumerate((0, 0, 13, 13, 14, 14), 1)})
NEVER = ("silent", "never-ready", "reset-stuck")
FIRST_FAIL = (*NEVER, "reset-retry", "needs-full", "last-poll")
SLOW, FAST = 0x8000020e, 0x8100010b     # 24 MHz / 4 / 15 and 600 MHz / 2 / 12
ADDRESS = READY.index(3) + 1            # the card has its address
MODE = len(READY) - 1                   # up to here nothing else changes the clock
ANSWER = {"crc": 0x40, "none": 0x100, "end": 0x8000}
DATA = {"data-crc": 0x80, "data-start": 0x2000, "data-end": 0x8000, "data-none": 0}


def faults(fast):
    """Where the first setup breaks off. At 25 MHz every kind of wrong answer, after each command there."""
    if not fast:
        return FAULTS
    found = {name: n for name, n in FAULTS.items() if name.startswith("cmd-")}
    found.update({f"clock-{i}": n for i, n in enumerate((0, 0, ADDRESS, ADDRESS, 13, 13, 14, 14), 1)})
    for n in range(ADDRESS + 1, len(READY) + 1):
        kinds = [*ANSWER, *(DATA if n in (10, 11, 14) else ())]
        found.update({f"{kind}@{n}": n for kind in kinds})
    return found


@dataclass
class Attempt:
    full: bool
    waits: list = field(default_factory=list)
    commands: list = field(default_factory=list)
    polls: list = field(default_factory=list)
    pulses: list = field(default_factory=list)
    reset: int = None

    def check(self, reset_polls=1, reset_failed=False, idle_failed=False):
        assert self.reset is not None
        waits = [2000, 1000] if self.full else [50] + [1] * reset_polls
        if reset_failed:
            assert not self.pulses and not self.commands
        else:
            # Reset, release, then program the normal H616 threshold.
            n = len(waits)
            assert self.pulses == [(0x78, 0, n), (0x78, 1, n + 1), (0x100, 0x2000005, n + 2)]
            waits.extend((10, 300, 1000 if self.full else 50))
            if not idle_failed:
                waits.append(2000 if self.full else 50)
        if self.polls:
            waits.extend([1000 if self.full else 50] * (len(self.polls) - 1))
        assert self.waits == waits, (self.waits[:12], waits[:12], len(self.waits), len(waits))


class Setup:
    """Observe real attempts, including any nested recovery from a DMA error."""

    def __init__(self, boot, case):
        import unicorn
        self.b, self.case = boot, case
        self.fast = getattr(boot.pkg, "fast", False)
        self.faults = faults(self.fast)
        self.attempts = []
        self.live = None
        self.injected = False
        self.clocks = 0
        address = boot.sym["mmc_start_init"]
        boot.uc.hook_add(unicorn.UC_HOOK_CODE, self.begin, begin=address, end=address)

    def begin(self, uc, pc, size, data):
        full = bool(uc.mem_read(self.b.sym["bird_full_waits"], 1)[0])
        assert full == bool(self.attempts), "only the first setup may use short waits"
        self.live = Attempt(full)
        self.attempts.append(self.live)

    def delay(self, us):
        if self.live:
            self.live.waits.append(us)

    def write(self, reg, value):
        a = self.live
        if a and reg == 0 and value == 7 and a.reset is None:
            assert a.waits == [2000 if a.full else 50]
            a.reset = self.b.now
        if a and reg in (0x78, 0x100):
            a.pulses.append((reg, value, len(a.waits)))
        if a and not a.full and reg == 0x18 and value & (1 << 21):
            self.clocks += 1
            if self.case == f"clock-{self.clocks}":
                self.injected = True
                self.b.host[reg] = value  # clock update never retires
                return True
        return False

    def resetting(self):
        a = self.live
        if not a or a.reset is None:
            return False
        if self.case == "reset-stuck" or (not a.full and self.case == "reset-retry"):
            return True
        return self.case == "reset-slow" and self.b.now - a.reset < 75

    def intercept(self, index):
        if index in (16, 17, 18):
            self.live = None
        if not self.live:
            return False
        a = self.live
        a.commands.append(index)
        n = len(a.commands)
        since = n - 1 - a.commands.index(3) if 3 in a.commands else 0     # CMD41 may be asked often
        if since <= MODE - ADDRESS:
            clock = FAST if self.fast and not a.full and since else SLOW
            assert self.b.settings[1] == clock, (index, a.full, hex(self.b.settings[1]))
        if self.case == "silent":
            assert index == 0
            self.b.host[0x38] = 0
            return True
        if not a.full and self.case == f"cmd-{len(a.commands)}":
            self.injected = True
            self.b.host[0x38] = 0x40
            return True
        kind, _, at = self.case.partition("@")
        if not a.full and at and int(at) == n:
            # The wrong bits are there to be taken: an answer and data of noise.
            self.injected = True
            noise = random.Random(self.case)
            for r in range(0x20, 0x30, 4):
                self.b.host[r] = noise.getrandbits(32)
            self.b.host[0x38] = ANSWER.get(kind, 4 | DATA.get(kind, 0))
            if kind in DATA and kind != "data-none":
                self.b.host[0x38] |= 8
                self.b.fifo = [noise.getrandbits(32) for _ in range(self.b.host[0x14] // 4)]
            return True
        return False

    def ready(self):
        a = self.live
        a.polls.append(self.b.now)
        if self.case == "never-ready":
            return False
        if self.case in ("needs-full", "last-poll"):
            busy = 1000 if self.case == "last-poll" else 3
            return a.full and len(a.polls) > busy
        return len(a.polls) > (self.b.busy if len(self.attempts) == 1 else 0)

    def check(self, refused):
        b = self.b
        retry = self.case in FIRST_FAIL or self.case in self.faults
        if self.case in self.faults:
            assert self.injected and len(self.attempts) == 2
            assert tuple(self.attempts[0].commands) == READY[:self.faults[self.case]]
            assert tuple(self.attempts[1].commands) == READY
        if self.case == "inherited":
            assert tuple(self.attempts[0].commands) == READY
        # An advertised mode that fails to negotiate also gets one full
        # attempt. Only that attempt may continue to the next slower mode.
        refused_first = bool(refused and not retry)
        retry |= refused_first
        recovery = bool(b.transfers and b.inits > b.first_inits)
        assert len(self.attempts) == 1 + retry + recovery
        assert b.inits == sum(a.commands.count(0) for a in self.attempts)
        assert b.polls == sum(len(a.polls) for a in self.attempts)
        assert b.uc.mem_read(b.sym["bird_full_waits"], 1) == b"\x01"
        for i, a in enumerate(self.attempts):
            reset_fail = self.case == "reset-stuck" or (not i and self.case == "reset-retry")
            polls = 1000 if reset_fail else 75 if self.case == "reset-slow" else 1
            lost = b.dma and b.dma.changed("lost-card") and i == len(self.attempts) - 1
            no_idle = lost or self.case == "silent" or (not i and self.faults.get(self.case, 2) <= 1)
            a.check(polls, reset_fail, no_idle)
        if self.case in ("never-ready", "needs-full", "last-poll"):
            first, second = self.attempts[:2]
            assert 998000 <= first.polls[-1] - first.polls[0] <= 1001000
            assert len(second.polls) == (4 if self.case == "needs-full" else 1001)
        if self.case in NEVER:
            assert not b.transfers and not b.attempts and not b.fifo
            assert b.pc == b.sym["hang"] and not b.dma.tables
            assert not b.dma.may_write and not b.host[0x80]
            assert b.now < 5_000_000  # modeled hangs must terminate
            return False
        before_cmd0 = self.case == "reset-retry" or self.faults.get(self.case) == 0
        assert b.first_inits == 1 + retry - int(before_cmd0)
        assert b.refusals == (refused[:1] if refused_first else []) + refused * (1 + recovery)
        if self.case == "slow":
            assert len(self.attempts[0].polls) == b.busy + 1
        return True


def scripts(Boot, pkg, sd):
    cases = [(case, caps) for case in ("slow", "needs-full", "silent") for caps in sd.MODES]
    cases += [(case, sd.BOTH) for case in ("last-poll", "never-ready", "reset-slow", "reset-retry",
                                         "reset-stuck", "inherited", *faults(pkg.fast))]
    for i, (case, caps) in enumerate(cases):
        try:
            b = Boot(pkg, caps, busy=400 if case == "slow" else 0, low=bool(i % 2), setup_case=case)
            b.check()
        except Exception as e:
            raise AssertionError(f"card setup {case=}, {caps=}") from e
    print(f"PASS {len(cases)} card setup replays. Reset, slow, full retry, late refusal and no response."
          + (" 25 MHz only in the first setup and only after CMD3, and each wrong answer there gets the full one."
             if pkg.fast else ""))
