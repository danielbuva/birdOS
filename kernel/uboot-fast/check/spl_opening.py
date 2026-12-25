# SPDX-License-Identifier: GPL-2.0-or-later
"""opening replays: the linked SPL when the clock chip says that a system sleeps.

A small card answers the wake's own reads. Until the stage gives the wake up, an
access to RAM, its controller or the power chip fails the case. Then the usual
models take over, and the start has to end as one after an unfinished one does.
All time here is synthetic.
"""
import binascii
import struct

import spl_session

WAKE, SECTOR = 0x4b415742, 0x07000108       # in the word where starts are counted, and where the program lies
PLACE, MOST = 0x2c000, 0x18000
FIRST = 1_234_567                            # its sector here
RET, STAY = 0xd65f03c0, 0x14000000


def program(size=20 * 512, magic=b"BWP1", bytes_=None, code=RET):
    body = struct.pack("<4sIQI", magic, size if bytes_ is None else bytes_, 0, code)
    body += bytes(i * 7 & 255 for i in range(size - 4 - len(body)))
    return body + struct.pack("<I", binascii.crc32(body))


def flipped(at):
    data = bytearray(program())
    data[at] ^= 0x10
    return bytes(data)


# name: what the card and the clock chip hold. Without "commands" all that a whole wake sends.
RUNS = {
    "runs": dict(code=program(code=STAY)),
    "one sector": dict(code=program(512, code=STAY), commands=(13, 17)),
    "the largest": dict(code=program(MOST, code=STAY)),
    "after an unfinished start": dict(code=program(code=STAY), count=0x42534601),
}
ORDINARY = {
    "gives up by itself": dict(code=program(), enters=True),
    "no program": dict(code=bytes(512), commands=(13, 17)),
    "another magic": dict(code=program(magic=b"BWP2"), commands=(13, 17)),
    "no length": dict(code=program(bytes_=0), commands=(13, 17)),
    "not whole sectors": dict(code=program(bytes_=20 * 512 + 4), commands=(13, 17)),
    "too long": dict(code=program(bytes_=MOST + 512), commands=(13, 17)),
    "all ones": dict(code=b"\xff" * 512, commands=(13, 17)),
    "shorter than it says": dict(code=program()[:-512] + bytes(512)),
    **{f"a bit at {at}": dict(code=flipped(at)) for at in (8, 16, 511, 512, 5000, 20 * 512 - 1)},
    "behind the card's end": dict(code=program(), fault=(17, "none"), commands=(13, 17)),
    **{f"{kind} at CMD{index}": dict(code=program(), fault=(index, kind), commands=(13, 17, 18)[:n])
       for n, index in enumerate((13, 17, 18), 1) for kind in ("crc", "none", "silent") + ("no-data",) * (n > 1)},
    "standby": dict(code=program(), status=0x700, commands=(13,)),
    "locked": dict(code=program(), status=0x900 | 1 << 25, commands=(13,)),
    "no address": dict(code=program(), rca=0, commands=()),
    "byte addressed": dict(code=program(), ocr=0x80ff8000, commands=()),
    "clock chip keeps nothing": dict(code=program(), stuck=True, commands=()),
    "controller stays in reset": dict(code=program(), reset=True, commands=()),
    "nearly the word": dict(code=program(), word=WAKE ^ 0x01, commands=()),
    "a count": dict(code=program(), word=spl_session.STAGE_BEGUN + 1, commands=()),
    "started over USB": dict(code=program(), fel=True, commands=()),
}


class Entered(Exception):
    """The program has the CPU."""


def model(Boot):
    class Wake(Boot):
        def __init__(self, pkg, name, case, caps):
            self.name = name
            self.wake = {"count": 0, "status": 0x900, "fault": (0, ""), "ocr": spl_session.GOOD_OCR,
                         "rca": spl_session.GOOD_RCA, "word": WAKE, "stuck": False, "reset": False, "fel": False, **case}
            self.asleep = True
            self.commands = []
            fel = self.wake["fel"]
            super().__init__(pkg, caps, fel=fel, session=None if fel else "as-the-rom-leaves-it")

        def instrument(self):
            import unicorn
            super().instrument()
            w = self.wake
            if self.session:
                self.session.expect = "taken" if w["word"] == WAKE ^ 1 else "claims"
                self.session.card = spl_session.Card(ocr=w["ocr"], rca=w["rca"], count=w["count"], begun=w["word"])
                self.session.words()
            self.regs[spl_session.STAGE_WORD], self.regs[SECTOR] = w["word"], FIRST
            self.calls[self.sym["get_timer"]] = self.timer
            for name, then in (("spl_init", self.given_up), ("bird_opening", self.opened)):
                self.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_, then=then: then(), begin=self.sym[name], end=self.sym[name])
            self.uc.hook_add(unicorn.UC_HOOK_CODE, self.entered, begin=PLACE + 16, end=PLACE + 16)

        def opened(self):
            self.commands.append("opened")
            self.since = self.now

        def given_up(self):
            if self.asleep:
                self.asleep = False
                assert self.commands[:1] != ["opened"] or self.now - self.since < 5_000_000, "within the watchdog's 16 s"
                self.fifo = []
                self.host.clear()
                self.calls[self.sym["get_timer"]] = self.zero

        def entered(self, *_):
            assert self.asleep and self.name in RUNS or self.wake.get("enters"), "a program that must not run"
            assert (self.x(0), self.x(1), self.x(2)) == (PLACE, FIRST, self.wake["rca"])
            assert bytes(self.uc.mem_read(PLACE, len(self.wake["code"]))) == self.wake["code"]
            assert self.regs[spl_session.STAGE_WORD] == spl_session.STAGE_BEGUN + 1, "one try"
            assert all(self.regs[at] == value for at, value in spl_session.WATCHDOG.items())
            assert not self.fifo and not self.host[0x38] and not self.host[0] & 0x27
            if self.wake["code"][16:20] == STAY.to_bytes(4, "little"):
                raise Entered

        def ram_read(self, *args):
            assert not self.asleep, "RAM read while it sleeps"
            return super().ram_read(*args)

        def ram_write(self, *args):
            assert not self.asleep, "RAM written while it sleeps"
            return super().ram_write(*args)

        def read(self, uc, offset, size, data):
            address = offset + 0x01000000
            if not self.asleep or not 0x04020000 <= address < 0x04021000:
                return super().read(uc, offset, size, data)
            r = address - 0x04020000
            if r == 0 and self.wake["reset"]:
                return self.host[0] | 1
            if r == 0x3c:
                return min(32, len(self.fifo)) << 17 if self.fifo else 4
            if r == 0x200:
                assert self.host[0] & 1 << 31
                return self.fifo.pop()
            return self.host[r]

        def write(self, uc, offset, size, value, data):
            address = offset + 0x01000000
            if not self.asleep:
                return super().write(uc, offset, size, value, data)
            assert not 0x047f0000 <= address < 0x04810000 and not 0x07081400 <= address < 0x07081800, "RAM or the power chip"
            if address == spl_session.STAGE_WORD and self.wake["stuck"]:
                return None
            if not 0x04020000 <= address < 0x04021000:
                return super().write(uc, offset, size, value, data)
            r = address - 0x04020000
            if r == 0:
                self.host[0] = value & ~7
            elif r == 0x38:
                self.host[r] &= ~value
            elif r == 0x18:
                self.host[r] = value & 0x7fffffff
                if not value & 1 << 21:
                    self.answer(value)
            else:
                self.host[r] = value
            return None

        def answer(self, cmd):
            w, index, arg = self.wake, cmd & 63, self.host[0x1c]
            self.commands.append(index)
            assert self.regs[0x0300184c] == 0x10001 and self.regs[0x03001830] == spl_session.FAST_DEFAULT and self.host[0xc] == 1
            assert self.regs[0x0300b0b4] & 0xffffff == 0x222222, "the card's pins"
            assert not cmd & 1 << 10, "card write"
            at, kind = w["fault"]
            if at == index and kind in ("crc", "none", "silent"):
                self.host[0x38] = {"crc": 0x40, "none": 0x100, "silent": 0}[kind]
                return
            self.host[0x38] = 4
            if index == 13:
                assert arg == w["rca"] << 16
                self.host[0x20] = w["status"]
                return
            n = self.host[0x14] // 512
            assert (index, arg) == ((17, FIRST) if n == 1 and arg == FIRST else (18, FIRST + 1)) and self.host[0x10] == 512
            if at == index:
                return
            data = w["code"][(arg - FIRST) * 512:][:n * 512].ljust(n * 512, b"\0")
            self.fifo = list(reversed(struct.unpack(f"<{n * 128}I", data)))
            self.host[0x38] |= 1 << (14 if cmd & 1 << 12 else 3)

    return Wake


def replays(Boot, pkg, sd):
    Wake = model(Boot)
    usual = Boot(pkg, sd.BOTH, session="ended-there-once")
    for name, case in {**RUNS, **ORDINARY}.items():
        boot = Wake.__new__(Wake)
        try:
            try:
                boot.__init__(pkg, name, case, sd.BOTH)
                assert name in ORDINARY
                ran = False
            except Entered:
                assert name in RUNS
                ran = True
            asked = case.get("commands", (13, 17, 18))
            opens = "word" not in case and "stuck" not in case and "fel" not in case
            assert boot.commands == (["opened"] if opens else []) + list(asked), boot.commands
            if ran:
                assert boot.asleep and not boot.ram and not boot.pmic
            elif not case.get("stuck") and not case.get("fel"):
                boot.session.check()
                if opens and "ocr" not in case and "rca" not in case:
                    # The RAM's set-up is the ordinary one, write for write.
                    writes = [[e for e in b.trace if isinstance(e[0], int) and 0x047f0000 <= e[0] < 0x04c00000]
                              for b in (boot, usual)]
                    assert writes[0] == writes[1] and writes[0]
            elif case.get("fel"):
                boot.check()
            else:
                assert boot.uc.mem_read(boot.sym["bird_last"], 1) == b"\1"
                boot.check_images()
        except Exception as e:
            raise AssertionError(f"opening case={name!r}") from e
    print(f"PASS {len(RUNS) + len(ORDINARY)} openings: {len(RUNS)} reach a whole wake program with RAM and power chip untouched, and "
          f"{len(ORDINARY)} end in an ordinary start, with the same RAM set-up.")
