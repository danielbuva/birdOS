# SPDX-License-Identifier: GPL-2.0-or-later
"""Stream visits into a bounded per-PC histogram and exact transfer snapshots."""

import ctypes as c
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import unicorn as u
from unicorn.unicorn_py3.unicorn import uclib

WORK = Path(__file__).resolve().parents[2] / "kernel/work/loader-web"


class Point(c.Structure):
    _fields_ = [
        ("site", c.c_uint32),
        ("target", c.c_uint32),
        ("count", c.c_uint64),
        ("memory", c.c_uint64 * 6),
    ]

    def row(self, target=None):
        return (
            self.site,
            self.target if target is None else target,
            self.count,
            *self.memory,
        )


class Tape(c.Structure):
    _fields_ = [
        ("current", Point),
        ("events", c.POINTER(Point)),
        *(
            (name, c.c_uint64)
            for name in ("length", "capacity", "base", "end", "alias", "copy", "size")
        ),
        ("hits", c.POINTER(c.c_uint32)),
        ("owners", c.POINTER(c.c_uint32)),
        ("bad", c.c_uint32),
    ]

    @staticmethod
    def library():
        WORK.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=WORK) as tmp:
            path = Path(tmp) / "count.so"
            subprocess.run(
                [
                    os.getenv("CC", "cc"),
                    "-O3",
                    "-std=c11",
                    "-shared",
                    "-fPIC",
                    Path(__file__).with_name("count.c"),
                    "-o",
                    path,
                ],
                check=True,
            )
            return c.CDLL(str(path))

    def __init__(self, cpu, text, log):
        super().__init__()
        self.log = log is True
        self.lib = self.library()
        self.base = text.base
        self.end = text.end
        self.alias, self.copy, self.size = text.copy
        entries = (self.end - self.base) // 4
        self.hits = (c.c_uint32 * entries)()
        self.owners = (c.c_uint32 * entries)()
        for pc, (op, _) in text.ins.items():
            if self.base <= pc < self.end:
                self.owners[(pc - self.base) // 4] = text.index[text.owner[pc]] | (
                    0x80000000 if op in ("bl", "blr", "br", "ret", "eret", "smc") else 0
                )
        assert (u.UC_MEM_READ, u.UC_MEM_WRITE) == (16, 17)
        self.hooks = []

        def hook(kind, callback):
            handle = c.c_size_t()
            err = uclib.uc_hook_add(
                cpu._uch, c.byref(handle), kind, callback, c.byref(self), 1, 0
            )
            if err:
                raise u.UcError(err)
            self.hooks.append(handle.value)

        hook(u.UC_HOOK_CODE, self.lib.visit if self.log else self.lib.count_only)
        if log:
            hook(u.UC_HOOK_MEM_READ | u.UC_HOOK_MEM_WRITE, self.lib.data_access)

    @property
    def count(self):
        return self.current.count

    def finish(self, cpu, last):
        for handle in self.hooks:
            # This callback was registered directly with the C API.
            if uclib.uc_hook_del(cpu._uch, handle):
                raise RuntimeError("could not remove visit hook")
        if self.bad:
            raise ValueError(f"unmapped visit or access ({self.bad})")
        if self.log:
            self.records = [self.events[i].row() for i in range(self.length)]
            self.records.append(self.current.row(last))
            self.lib.release_events(c.byref(self))
            self.histogram = {
                pc: self.hits[(pc - self.base) // 4]
                for pc in range(self.base, self.end, 4)
                if self.hits[(pc - self.base) // 4]
            }
            assert sum(self.histogram.values()) == self.count


NOTIFY = c.CFUNCTYPE(None, c.c_uint64, c.c_uint64)


class Filter(c.Structure):
    _fields_ = [
        *((name, c.c_uint64) for name in ("base", "end", "alias", "copy", "size")),
        ("selected", c.POINTER(c.c_uint8)),
        ("notify", NOTIFY),
    ]

    def __init__(self, board):
        super().__init__()
        tape = board.tape
        self.base, self.end = tape.base, tape.end
        self.alias, self.copy, self.size = board.text.copy
        self.selected = (c.c_uint8 * ((self.end - self.base) // 4))()
        for pc in board.ops:
            if self.base <= pc < self.end:
                self.selected[(pc - self.base) // 4] = 1
        self.error = None

        @NOTIFY
        def dispatch(pc, addr):
            try:
                if addr < self.base or addr >= self.end or addr & 3:
                    raise ValueError(f"unmapped PC {pc:#x}")
                for callback, data in board.ops.get(pc, board.ops.get(addr, ())):
                    callback(board.cpu, pc, 4, data)
            # ctypes discards exceptions crossing a C callback boundary.
            # Save even cancellation, stop the CPU and re-raise in Board.start.
            except BaseException as exc:  # noqa: BLE001
                self.error = exc
                board.cpu.emu_stop()

        self.notify = dispatch
        handle = c.c_size_t()
        err = uclib.uc_hook_add(
            board.cpu._uch,
            c.byref(handle),
            u.UC_HOOK_CODE,
            tape.lib.dispatch,
            c.byref(self),
            1,
            0,
        )
        if err:
            raise u.UcError(err)
        tape.hooks.append(handle.value)
