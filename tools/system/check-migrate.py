"""Move cartridge progress from one managed core to a rebuilt one.
check-migrate.py [--armhf] OLD_CORES NEW_CORES FRONTEND... with check-stop.c preloaded
Runs the real cores with authored cartridges. Nothing here is user data."""
import hashlib
from importlib import import_module
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "kernel/rocknix/provision"))
from import_save import import_save
pairs = runpy.run_path(str(HERE / "check-pairs.py"))
Game, plain, MIXED, RESUMED = (pairs[k] for k in ("Game", "plain", "MIXED", "RESUMED"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gba():
    # Read a total from cartridge SRAM once. Then count it and a register
    # up together and store both, so progress of either kind is visible.
    code = [0xe3a0040e, 0xe5d04000]                     # r0 = cartridge, r4 = byte 0
    for i in (1, 2, 3):
        code += [0xe5d01000 | i, 0xe1844001 | i * 8 << 7]   # r4 |= byte i << 8i
    code += [0xe3a05000]
    loop = len(code)
    code += [0xe2844001, 0xe2855001]
    for reg, at in ((4, 0), (5, 4)):
        for i in range(4):
            code += [0xe1a06020 | i * 8 << 7 | reg if i else 0xe1a06000 | reg, 0xe5c06000 | at + i]
    code += [0xe3a07a01, 0xe2577001, 0x1afffffd]        # wait
    code += [0xea000000 | (loop - len(code) - 2 & 0xffffff)]
    rom = bytearray(0x40000)
    struct.pack_into("<I", rom, 0, 0xea00002e)          # b 0xc0
    rom[0xa0:0xb0] = b"BIRDMIGRATEBIRD0"
    rom[0xb2] = 0x96
    rom[0xbd] = -sum(rom[0xa0:0xbd]) - 25 & 255
    struct.pack_into(f"<{len(code)}I", rom, 0xc0, *code)
    rom[0x1000:0x1009] = b"SRAM_V113"
    return bytes(rom)


def counts(srm):
    total, session = struct.unpack_from("<II", plain(srm))
    return total + 1 & 0xffffffff, session


def ngp():
    rom = bytearray(0x200000)
    rom[0x1c:0x1f] = b"\x40\0\x20"
    rom[0x24:0x30] = b"Flash Check "
    return bytes(rom)


def lynx():
    head = bytearray(b"LYNX".ljust(64, b"\0"))
    head[5], head[8], head[60] = 2, 1, 1                # 128 KiB, version, 93C46
    head[10:14] = b"test"
    return bytes(head) + bytes(0x20000)


def flash(page):
    block = struct.pack("<IHxx", 0x201000, 256) + bytes([page]) * 256
    return struct.pack("<HHI", 0x53, 1, 8 + len(block)) + block


class Session(Game):
    """Game's runner on a v1 card layout."""
    def __init__(self, root, title, command, core):
        self.folder, self.command, self.core, self.zipped = root, command, core, False
        self.title, self.rom, self.stem = title, root / "ROMS" / title, Path(title).stem
        self.steps = root / "steps"
        self.owner = core.name.removesuffix("_libretro.so") + f"_p1_{sha(core)}_{sha(core.with_suffix('.info'))}"
        self.save = root / "Saves" / self.owner / title
        self.states = root / "States" / self.owner / title
        for folder in (self.save, self.states):
            folder.mkdir(parents=True)
        self.auto = self.states / (self.stem + ".state.auto")
        self.srm = self.save / (self.stem + ".srm")

    def play(self):
        return self.run(extra=self.paths())

    def paths(self):
        extra = self.folder / "paths.cfg"
        extra.write_text(f'savestate_directory = "{self.states}"\nsavefile_directory = "{self.save}"\n')
        return "--appendconfig", extra

    def take(self, old):
        """Copy every save and state of an older owner. Keep the originals."""
        files = [p for folder in (old.save, old.states) for p in folder.iterdir() if p.suffix != ".png"]
        before = {p: p.read_bytes() for p in files}
        for source in files:
            args = (self.folder, self.title, source, sha(self.rom), sha(source))
            pins = dict(core_file=self.core, core_sha=sha(self.core), info_sha=sha(self.core.with_suffix(".info")))
            copy = import_save(*args, **pins, apply=True)
            assert copy.read_bytes() == before[source] and copy.parent in (self.save, self.states)
        assert files and {p: p.read_bytes() for p in files} == before
        return before


def migrate(command, old_core, new_core, title, rom, check):
    with tempfile.TemporaryDirectory(prefix="bird-migrate.") as tmp:
        root = Path(tmp)
        for folder in ("ROMS/" + title.split("/")[0], "Bird/state", "Saves", "States"):
            (root / folder).mkdir(parents=True)
        (root / "Bird/state/save-profile").write_bytes(b"bird-saves-v1\n")
        (root / "ROMS" / title).write_bytes(rom)
        check(Session(root, title, command, old_core), Session(root, title, command, new_core))


def check_gba(old, new):
    old.play()
    total, session = counts(old.srm)
    assert total > 9 and abs(total - session) < 2
    # An old core can lose the battery write of a resumed session. Its state
    # still has that progress.
    old.play()
    assert counts(old.srm)[0] >= total
    before = new.take(old)
    log = new.play()
    assert RESUMED in log, log[-2000:]
    after = counts(new.srm)
    assert after[0] > total * 2 and abs(after[0] - after[1]) < 2
    kept = new.states / (new.stem + ".state1")
    if b"BIRD" not in before[old.auto]:
        assert kept.read_bytes() == before[old.auto]
    assert RESUMED in new.play()
    assert all(p.read_bytes() == data for p, data in before.items())


def check_gba_mixed(old, new):
    old.play()
    state = old.auto.read_bytes()
    old.auto.unlink()
    old.play()
    old.auto.write_bytes(state)
    total = counts(old.srm)[0]
    new.take(old)
    assert MIXED in new.play() and counts(new.srm)[0] > total
    assert (new.states / (new.stem + ".state1")).read_bytes() == state


def check_ngp(old, new):
    file, name = flash(0x5a), old.stem + ".flash"
    (old.save / name).write_bytes(file)
    old.play()
    assert (old.save / name).read_bytes() == file and b"\x5a" * 256 in plain(old.auto)
    new.take(old)
    log = new.play()
    assert RESUMED in log, log[-2000:]
    assert (new.save / name).read_bytes() == file and b"\x5a" * 256 in plain(new.auto)
    # A newer cartridge file wins over the state, which stays available.
    state = new.auto.read_bytes()
    (new.save / name).write_bytes(flash(0x66))
    assert RESUMED not in new.play()
    assert (new.save / name).read_bytes() == flash(0x66) and b"\x66" * 256 in plain(new.auto)
    assert state in [p.read_bytes() for p in new.states.iterdir()]
    assert RESUMED in new.play()


def check_ngp_mixed(old, new):
    name = old.stem + ".flash"
    (old.save / name).write_bytes(flash(0x5a))
    old.play()
    (old.save / name).write_bytes(flash(0x66))
    state = old.auto.read_bytes()
    new.take(old)
    assert RESUMED not in new.play()
    assert (new.save / name).read_bytes() == flash(0x66) and b"\x66" * 256 in plain(new.auto)
    assert state in [p.read_bytes() for p in new.states.iterdir()]


def check_private(old, new):
    """These two cores used to write the cartridge themselves at close."""
    name, size = (".eep", 8192) if "pokemini" in old.owner else (".eeprom", 128)
    # PokeMini keeps the host's clock in its last ten bytes.
    body = lambda: new_file.read_bytes()[:size - 10 * (size == 8192)].strip(b"\x23\x44")
    new_file = new.save / (new.stem + name)
    (old.save / new_file.name).write_bytes(b"\x23" * size)
    old.play()
    state = old.auto.read_bytes()
    assert b"\x23" * 128 in state
    new.take(old)
    new.play()
    assert new_file.stat().st_size == size and new_file.read_bytes()[0] == 0x23 and not body()
    assert state in [p.read_bytes() for p in new.states.iterdir()]
    assert RESUMED in new.play(), new.log[-2000:]
    # An older slot, then quit. Then resume and quit again.
    new.auto.unlink()
    new_file.write_bytes(b"\x44" * size)
    (new.states / (new.stem + ".state5")).write_bytes(state)
    new.run(extra=new.paths(), commands="20 LOAD_STATE_SLOT 5", frames=60)
    for _ in range(2):
        assert b"\x23" * 128 in plain(new.auto) and new_file.read_bytes()[0] == 0x44 and not body()
        assert RESUMED in new.play(), new.log[-2000:]


def check_ds(old, new):
    ds = import_module("check-ds")
    backup, progress = ds.backup, ds.progress
    (old.save / "Move.dsv").write_bytes(backup(82))
    old.play()
    assert progress(plain(old.auto)) == (32, 82)
    originals = new.take(old)
    data = new.save / "Move.dsv"
    assert data.read_bytes() == backup(83)
    assert RESUMED in new.play() and progress(plain(new.auto)) == (62, 82)
    assert RESUMED in new.play() and progress(plain(new.auto)) == (92, 83)
    assert data.read_bytes() == backup(84)
    new.auto.write_bytes(originals[old.auto])
    assert MIXED in new.play() and progress(plain(new.auto)) == (32, 84)
    assert data.read_bytes() == backup(85)
    assert originals[old.auto] in [p.read_bytes() for p in new.states.glob("Move.state[0-9]*")]
    assert all(p.read_bytes() == b for p, b in originals.items())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if sys.argv[1] == "--armhf":
        old, new = map(Path, sys.argv[2:4])
        file = "core-desmume/usr/lib32/libretro/desmume_libretro.so"
        ds = import_module("check-ds")
        migrate(sys.argv[4:], old / file, new / file, "NDS/Move.nds", ds.cartridge(), check_ds)
        print("PASS desmume check_ds")
        raise SystemExit(0)
    old, new = map(Path, sys.argv[1:3])
    for core, title, rom, checks in (
            ("mgba", "GBA/Move.gba", gba(), (check_gba, check_gba_mixed)),
            ("beetle_ngp", "NGP/Move.ngc", ngp(), (check_ngp, check_ngp_mixed)),
            ("pokemini", "PokeMini/Move.min", bytes(0x20000), (check_private,)),
            ("handy", "LYNX/Move.lnx", lynx(), (check_private,))):
        file = f"core-{core.replace('_', '-')}/usr/lib/libretro/{core}_libretro.so"
        for check in checks:
            migrate(sys.argv[3:], old / file, new / file, title, rom, check)
            print("PASS", core, check.__name__, flush=True)
