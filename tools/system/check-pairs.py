"""Stop the source frontend at every save write, then check what it resumes."""
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import zlib


def cartridge(clock=False, finite=False):
    # Count in cartridge RAM for the battery save. Count in work RAM for the
    # live session and copy it beside the first, so both show in the .srm.
    rom = bytearray(32768)
    rom[0x100:0x104] = bytes.fromhex("00 c3 50 01")
    rom[0x134:0x13c] = b"BIRDPAIR"
    rom[0x147:0x14a] = bytes((0x10 if clock else 3, 0, 2))
    rom[0x14d] = -sum(rom[0x134:0x14d]) - 25 & 255
    count = bytes.fromhex("34 20 06 23 34 20 02 23 34")
    start = bytes.fromhex("f3 3e 0a ea 00 00 af ea 00 c0 ea 01 c0 ea 02 c0")
    loop = b"\x21\x00\xa0" + count + b"\x21\x00\xc0" + count
    for i in range(3):
        loop += bytes((0xfa, i, 0xc0, 0xea, 4 + i, 0xa0))
    if finite:
        # Save 4096 times in a session, then leave the cartridge alone.
        loop += bytes.fromhex("fa 01 c0 fe 10 38 02 18 fe")
    program = start + loop + bytes((0x18, 256 - len(loop) - 2))
    rom[0x150:0x150 + len(program)] = program
    rom[0x14e:0x150] = (sum(rom) & 65535).to_bytes(2, "big")
    return rom


def plain(path):
    data = path.read_bytes()
    if not data.startswith(b"#RZIPv"):
        return data
    chunk, total = struct.unpack_from("<IQ", data, 8)
    out, at = b"", 20
    while len(out) < total:
        size, = struct.unpack_from("<I", data, at)
        out += zlib.decompress(data[at + 4:at + 4 + size])
        at += 4 + size
    return out


def counters(data):
    """(all progress ever saved in the cartridge, progress of this session)"""
    # Fresh cartridge RAM is all ones, so the first increment makes zero.
    return int.from_bytes(data[:3], "little") + 1, int.from_bytes(data[4:7], "little")


def same(pair):
    # A snapshot can land between the two increments of one loop.
    return abs(pair[0] - pair[1]) < 2


def battery(state):
    """The cartridge RAM a new automatic state says it belongs with."""
    at = state.index(b"BIRD", 24)
    kind, size, _, inside = struct.unpack_from("<4I", state, at + 88)
    assert kind == 0 and size == 8192
    if inside:
        assert 24 <= inside and inside + size <= at
        return state[inside:inside + size]
    return state[at + 176:at + 176 + size]


def without_pair(state):
    return state[:state.index(b"BIRD", 24)] + b"END \0\0\0\0"


def version_one(state):
    """The prior layout copied each part and kept the offset word zero."""
    start = state.index(b"BIRD", 24)
    out = bytearray(state[:start + 88])
    version, parts = struct.unpack_from("<II", state, start + 8)
    assert version == 2
    pos = len(out)
    for _ in range(parts):
        kind, size, flags, inside = struct.unpack_from("<4I", state, pos)
        assert kind in (0, 1)
        out += struct.pack("<4I", kind, size, flags, 0) + state[pos + 16:pos + 88]
        pos += 88
        at = inside or pos
        out += state[at:at + size] + bytes(-size % 8)
        if not inside:
            pos += size + (-size % 8)
    assert pos == len(state) - 16
    struct.pack_into("<II", out, start + 4, len(out) - start, 1)
    return bytes(out) + struct.pack("<II", zlib.crc32(out), 0) + state[-8:]


class Game:
    root = None  # what to stop on, the save folder by default
    def __init__(self, folder, command, core, stop, clock, zipped):
        self.folder, self.command, self.core, self.stop = folder, command, core, stop
        self.zipped = zipped
        self.rom = folder / "Pair.gb"
        self.save = folder / "save"
        self.save.mkdir()
        self.clock = clock
        self.rom.write_bytes(cartridge(clock))
        self.srm, self.auto = self.save / "Pair.srm", self.save / "Pair.state.auto"
        self.steps = folder / "steps"

    def run(self, stop=None, commands="", interval=0, index=True, keep=0, frames=32,
            auto=True, extra=(), release="", limit=None, delay=False, threaded=None,
            owner=None, status=0, battery_sync=None, env=(), options=(), twice=None):
        more, options = options, dict(video_driver="null", audio_driver="null", input_driver="null",
                       input_joypad_driver="null", video_threaded=False, video_vsync=False,
                       config_save_on_exit=False, confirm_quit=False, menu_driver="rgui", history_list_enable=False,
                       menu_show_start_screen=False, content_runtime_log=False,
                       content_runtime_log_aggregate=False, libretro_info_path=self.core.parent,
                       system_directory=self.folder, savestate_directory=self.save,
                       savefile_directory=self.save, sort_savefiles_enable=False,
                       sort_savestates_enable=False, savefiles_in_content_dir=False,
                       savestates_in_content_dir=False, savestate_auto_save=auto,
                       savestate_auto_load=auto, savestate_thumbnail_enable=True,
                       savestate_auto_index=index, savestate_max_keep=keep, autosave_interval=interval,
                       savestate_file_compression=self.zipped, save_file_compression=self.zipped,
                       auto_overrides_enable=False, auto_remaps_enable=False,
                       vrr_runloop_enable=bool(interval), stdin_cmd_enable=bool(commands), network_cmd_enable=False)
        if threaded is not None:
            options["threaded_data_runloop_enable"] = threaded
        options.update(more)
        config = self.folder / "test.cfg"
        config.write_text("".join(f'{k} = "{str(v).lower() if isinstance(v, bool) else v}"\n'
                                  for k, v in options.items()))
        self.steps.unlink(missing_ok=True)
        env = dict(env, PATH="/usr/bin:/bin", HOME=str(self.folder), LANG="C",
                   XDG_CONFIG_HOME=str(self.folder), CHECK_ROOT=str(self.root or self.save),
                   CHECK_LOG=str(self.steps))
        if battery_sync:
            env["CHECK_BATTERY_SYNC"] = battery_sync
        if owner:
            env["INVOCATION_ID"] = owner
        if stop:
            env["CHECK_STOP"] = str(stop)
        if delay:
            env["CHECK_DELAY"] = str(delay)
        if commands:
            env["CHECK_COMMANDS"] = commands
        line = self.folder / "cmdline"
        line.write_text("quiet" + (release and f" bird_release={release}") + " panic=0\n")
        env["CHECK_CMDLINE"] = str(line)

        def constrain():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

        command = [*self.command, "-v", f"--max-frames={frames}", "--config", config,
                   *extra, "-L", self.core, self.rom]
        if twice:
            p = self.ask_twice(command, env, *twice)
        else:
            p = subprocess.run(command, cwd=self.folder, env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=60,
                               preexec_fn=constrain if limit is not None else None)
        self.log = p.stdout.decode(errors="replace")
        assert p.returncode == (-signal.SIGKILL if stop else status), (p.returncode, self.log[-3000:])
        return self.log

    def ask_twice(self, command, env, pause, delay):
        """TERM a running game. Then TERM it again, `delay` seconds into a
        stay at file change `pause` of its way out."""
        paused, out = Path(str(self.steps) + ".paused"), self.folder / "twice.log"
        paused.unlink(missing_ok=True)
        if pause:
            env = dict(env, CHECK_PAUSE=str(pause))
        with open(out, "wb") as log:
            p = subprocess.Popen(command, cwd=self.folder, env=env, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
            end = time.monotonic() + 30
            while b"Geometry:" not in out.read_bytes():
                assert p.poll() is None and time.monotonic() < end, out.read_bytes()[-3000:]
                time.sleep(.01)
            time.sleep(1)
            p.send_signal(signal.SIGTERM)
            if pause:
                while not paused.exists():
                    assert p.poll() is None and time.monotonic() < end, (pause, out.read_bytes()[-3000:])
                    time.sleep(.002)
                time.sleep(delay)
                assert p.poll() is None
                p.send_signal(signal.SIGTERM)
            p.wait(timeout=30)
        return subprocess.CompletedProcess(command, p.returncode, out.read_bytes())

    def files(self):
        return {p.name: p.read_bytes() for p in self.save.iterdir() if p.is_file()}

    def put(self, files):
        shutil.rmtree(self.save)
        self.save.mkdir()
        for name, data in files.items():
            (self.save / name).write_bytes(data)

    def count(self):
        return counters(plain(self.srm))

    def coherent(self):
        assert battery(plain(self.auto)) == plain(self.srm), self.log[-2000:]
        assert not [p for p in self.save.iterdir() if ".bird-" in p.name], list(self.save.iterdir())

    def slots(self):
        return sorted(p.name for p in self.save.iterdir()
                      if p.name.startswith("Pair.state") and p.name[10:].isdigit())


MIXED = "Started from your in-game save"
DAMAGED = "The resume point couldn't be loaded"
SHOWN = "Shown on screen"
RESUMED = "Resume applied."
NOT_STORED, STORED = "The card didn't store this game's save", "This game's save is on the card now"
# Set with a frontend whose VRR hotkey was rebuilt as undo.
UNDO = "CHECK_UNDO" in os.environ


def paused_snapshot(game):
    if game.clock:
        return
    # This cartridge finishes its save before we hold the game. No
    # further frame can confirm the last sector or trigger a flush.
    prior = bytes(range(256)) * 32
    game.rom.write_bytes(cartridge(finite=True))
    game.put({"Pair.srm": prior})
    written = 1700000000
    os.utime(game.srm, (written, written))
    game.run(commands="25 PAUSE_TOGGLE;35 PAUSE_THEN_CUT", interval=1, frames=88, status=-signal.SIGKILL)
    after = plain(game.srm)
    assert counters(after) == (counters(prior)[0] + 4096, 4096), counters(after)
    assert after[7:] == prior[7:]
    assert [plain(p) for p in game.save.glob("Pair.srm.paused-*")] == [prior]
    assert (game.save / "Pair.srm.paused-1").stat().st_mtime == written
    assert not list(game.save.glob("Pair.srm.before-*"))
    game.rom.write_bytes(cartridge())
    game.put({})
    print("PASS a paused game and its earlier cartridge save survive a cut", flush=True)


def retry_sync(game):
    if game.clock or "CHECK_DISPOSABLE_RUN" not in os.environ:
        return
    # The periodic writer changes the name, then loses the directory
    # sync. Nothing changes in the cartridge between that write and quit.
    game.rom.write_bytes(cartridge(finite=True))
    for mode, status in (("once", 0), ("always", 74)):
        game.put({})
        owner = os.urandom(16).hex()
        # Even at a one-second interval the writer needs 45 more
        # frames to confirm a quiet save. Stop before the next retry.
        log = game.run(owner=owner, interval=1, frames=132, battery_sync=mode, status=status)
        assert log.count("Failing battery directory sync") == (2 if status else 1), log[-1800:]
        assert "Autosave failed" in log
        pending = Path("/run/bird/unsaved-" + owner)
        if status:
            assert plain(pending / "1.data") == plain(game.srm)
            shutil.rmtree(pending)
        else:
            assert not pending.exists()
        game.coherent()
    # The person hears of it while the game goes on: once, however often it is tried, and once more when it got there.
    for mode, status, said in (("once", 0, [NOT_STORED, STORED]), ("always", 74, [NOT_STORED])):
        game.put({})
        owner = os.urandom(16).hex()
        log = game.run(owner=owner, interval=1, frames=240, battery_sync=mode, status=status)
        assert log.count("Autosave failed") >= (1 if mode == "once" else 3), log[-1800:]
        assert re.findall(f"{NOT_STORED}|{STORED}", log) == said, log[-1800:]
        shutil.rmtree(Path("/run/bird/unsaved-" + owner), ignore_errors=True)
    game.rom.write_bytes(cartridge())
    game.put({})
    print("PASS transient and persistent battery directory failure", flush=True)


def failed_close(game):
    # Only in the isolated build container. Never claim a real session.
    if "CHECK_DISPOSABLE_RUN" not in os.environ:
        return
    run = Path("/run/bird")
    game.put({})
    game.run()
    before = game.files()
    owner = os.urandom(16).hex()
    game.run(owner=owner, stop=1)
    pending = run / ("unsaved-" + owner)
    assert pending.is_dir()
    game.run(owner=owner, status=74)
    assert pending.is_dir()
    pending.rmdir()
    for blocked in ((1,), (0,), (0, 1)):
        game.put(before)
        files = [game.auto, game.srm]
        for i in blocked:
            files[i].chmod(0o444)
        owner = os.urandom(16).hex()
        pending = run / ("unsaved-" + owner)
        assert not pending.exists()
        log = game.run(owner=owner, status=74)
        assert str(pending) in log, log[-1000:]
        recovered = game.files()
        for i in blocked:
            assert files[i].read_bytes() == before[files[i].name]
            assert (pending / f"{i}.path").read_text() == str(files[i])
            recovered[files[i].name] = (pending / f"{i}.data").read_bytes()
        # A later healthy invocation may only release its own claim.
        game.put(recovered)
        game.coherent()
        total = game.count()[0]
        assert total > counters(plain_bytes(game, before["Pair.srm"]))[0]
        other = os.urandom(16).hex()
        assert RESUMED in game.run(owner=other) and game.count()[0] > total
        assert pending.is_dir() and not (run / ("unsaved-" + other)).exists()
        shutil.rmtree(pending)
    game.put({})
    print("PASS failed cartridge, state and both, retained pair and fresh owner", flush=True)


def check(game):
    paused_snapshot(game)
    retry_sync(game)
    failed_close(game)
    # One coherent session after another.
    assert RESUMED not in game.run()
    game.coherent()
    first, one = game.files(), game.count()
    assert same(one) and one[0] > 1000
    assert RESUMED in game.run()
    game.coherent()
    second, two = game.files(), game.count()
    assert same(two) and two[0] > one[0] * 1.8 and not game.slots()
    steps = game.steps.read_text().splitlines()

    # Stop before each write, sync and rename of that second session.
    for n in range(1, len(steps) + 1):
        game.put(first)
        game.run(stop=n)
        left = game.files()
        saved = counters(plain(game.srm))
        state = plain(game.auto)
        assert saved in (one, two), steps[n - 1]
        paired = counters(battery(state))
        assert paired in (one, two) and paired[0] <= saved[0], steps[n - 1]
        log = game.run()
        after = game.count()
        assert after[0] > saved[0], (steps[n - 1], saved, after)
        if paired == saved:
            assert RESUMED in log and same(after) and not game.slots()
        else:
            # Only the battery arrived. Start from it and keep the state.
            assert MIXED in log and after[1] < saved[1]
            kept, = game.slots()
            assert (game.save / kept).read_bytes() == left["Pair.state.auto"]
            assert battery(plain(game.auto)) == plain(game.srm)
            # The decision is not repeated.
            assert RESUMED in game.run() and game.slots() == [kept]
        assert battery(plain(game.auto)) == plain(game.srm)
    print("PASS", len(steps), "stops during publication", flush=True)

    # Stop inside the recovery itself. No arrival may vanish.
    mixed = dict(first, **{"Pair.srm": second["Pair.srm"]})
    game.put(mixed)
    assert MIXED in game.run()
    steps = game.steps.read_text().splitlines()
    for n in range(1, len(steps) + 1):
        game.put(mixed)
        game.run(stop=n)
        assert first["Pair.state.auto"] in game.files().values(), steps[n - 1]
        saved = counters(plain(game.srm))
        assert saved[0] >= two[0]
        game.run()
        assert first["Pair.state.auto"] in game.files().values(), steps[n - 1]
        assert game.count()[0] > saved[0]
    print("PASS", len(steps), "stops during recovery", flush=True)

    # A person put the save from before the last session back, from a backup
    # or a computer. It counts, and the later state is kept in a slot.
    game.put(dict(second, **{"Pair.srm": first["Pair.srm"]}))
    assert MIXED in game.run() and one[0] < game.count()[0]
    kept, = game.slots()
    assert (game.save / kept).read_bytes() == second["Pair.state.auto"]
    game.coherent()

    # The battery can't be replaced. The state still carries it forward.
    game.put(first)
    link = game.folder / "link"
    os.link(game.srm, link)
    game.run()
    assert plain(game.srm) == plain(link) and battery(plain(game.auto)) != plain(link)
    link.unlink()
    assert RESUMED in game.run() and game.count()[0] > two[0] and not game.slots()
    game.coherent()

    # The battery file is gone.
    game.put({k: v for k, v in second.items() if k != "Pair.srm"})
    assert RESUMED in game.run() and game.count()[0] > two[0]
    game.coherent()

    # States from before this format. Resume when the battery is inside,
    # and keep the original when a new state takes its place.
    legacy = without_pair(plain_bytes(game, second["Pair.state.auto"]))
    game.put({"Pair.state.auto": legacy, "Pair.srm": second["Pair.srm"]})
    assert RESUMED in game.run() and game.count()[0] > two[0]
    kept, = game.slots()
    assert (game.save / kept).read_bytes() == legacy
    game.coherent()
    assert RESUMED in game.run() and game.slots() == [kept]
    legacy = without_pair(plain_bytes(game, first["Pair.state.auto"]))
    game.put({"Pair.state.auto": legacy, "Pair.srm": second["Pair.srm"]})
    assert MIXED in game.run()
    kept, = game.slots()
    assert (game.save / kept).read_bytes() == legacy and game.count()[0] > two[0]

    good = plain_bytes(game, second["Pair.state.auto"])
    old = version_one(good)
    game.put(dict(second, **{"Pair.state.auto": old}))
    assert RESUMED in game.run() and game.count()[0] > two[0]
    kept, = game.slots()
    assert (game.save / kept).read_bytes() == old

    # Damage anywhere never reaches the core or disappears.
    start = good.index(b"BIRD", 24)
    for at in (4, 9, 40, len(good) // 2, start, start + 5, start + 8, len(good) - 12):
        bad = bytearray(good)
        bad[at] ^= 0x40
        game.put(dict(second, **{"Pair.state.auto": bytes(bad)}))
        log = game.run()
        assert DAMAGED in log and RESUMED not in log, at
        kept, = game.slots()
        assert (game.save / kept).read_bytes() == bad and game.count()[0] > two[0]
    for size in (0, 7, 16, len(good) // 2, len(good) - 8):
        game.put(dict(second, **{"Pair.state.auto": good[:size]}))
        assert RESUMED not in game.run(), size
        kept, = game.slots()
        assert (game.save / kept).read_bytes() == good[:size] and game.count()[0] > two[0]

    # A damaged battery is set aside. The state has a verified copy.
    broken = b"#RZIPv\x01#" + bytes(40)
    game.put(dict(second, **{"Pair.srm": broken}))
    log = game.run()
    assert "couldn't be read" in log and RESUMED in log and game.count()[0] > two[0]
    assert (game.save / "Pair.srm.bird-1").read_bytes() == broken

    # Only a test build shows a recovery. The result is the same.
    for release in ("dev-current", "source-test", "v7.0", "v7.0-dev-", "239f7e24c6d0-multilib", ""):
        for files, words in ((mixed, MIXED), (dict(second, **{"Pair.state.auto": good[:-8]}), DAMAGED)):
            game.put(files)
            log = game.run(release=release)
            assert words in log and (SHOWN in log) == release.startswith(("dev-", "source-")), release
            kept, = game.slots()
            assert (game.save / kept).read_bytes() == files["Pair.state.auto"]
            assert game.count()[0] > two[0] and RESUMED in game.run(release=release)
    print("PASS quiet recovery outside test builds", flush=True)

    # A fixed slot range keeps recovery away from the quick save slot.
    game.put(mixed)
    assert MIXED in game.run(index=False) and game.slots() == ["Pair.state999"]
    print("PASS mixed, legacy, damaged and missing files", flush=True)

    # Loading an older slot alone doesn't replace the newer battery, now or
    # on the next resume. A new save in the game does.
    game.put({})
    game.rom.write_bytes(cartridge(game.clock, finite=True))
    game.run()
    old = game.files()["Pair.state.auto"]
    game.auto.unlink()
    game.run()
    assert game.count() == (8192, 4096)
    game.auto.unlink()
    (game.save / "Pair.state1").write_bytes(old)
    assert RESUMED in game.run(extra=("-e", "1"))
    # Two frames ran, and saved, before the slot loaded.
    newer, total = game.srm.read_bytes(), game.count()[0]
    assert 8192 < total < 9500
    for _ in range(2):
        assert game.srm.read_bytes() == newer
        assert counters(battery(plain(game.auto))) == (4096, 4096)
        assert RESUMED in game.run() and game.slots() == ["Pair.state1"]
    # A periodic writer must start with the selected slot's bytes as its
    # comparison point. Restoring them isn't an in-game save.
    saved = game.files()
    assert RESUMED in game.run(interval=1, frames=132)
    assert game.srm.read_bytes() == newer, (total, game.count())
    assert counters(battery(plain(game.auto))) == (4096, 4096)

    # Same held state, valid envelope, but the core refuses its payload.
    # Restart from the player's newer cartridge, never the slot's battery.
    bad = bytearray(plain(game.auto))
    assert bad[8:12] == b"MEM "
    bad[16] = 0xff
    struct.pack_into("<I", bad, len(bad) - 16, zlib.crc32(bad[:-16]))
    game.auto.write_bytes(bad)
    assert DAMAGED in game.run() and game.count()[0] > total + 4000, (total, game.count())
    assert (game.save / "Pair.state2").read_bytes() == bad
    game.put(saved)

    game.rom.write_bytes(cartridge(game.clock))
    assert (game.save / "Pair.state1").read_bytes() == old
    # A later battery still wins over the state held back above.
    held = game.auto.read_bytes()
    game.run(auto=False)
    later = game.count()[0]
    assert later > total and game.auto.read_bytes() == held
    assert MIXED in game.run() and game.count()[0] > later
    print("PASS chosen slot", flush=True)

    # During play. A refused state must leave the session as it was, and a
    # chosen one must not lose the battery that was there.
    bad = bytearray(without_pair(plain_bytes(game, first["Pair.state.auto"])))
    struct.pack_into("<I", bad, 12, struct.unpack_from("<I", bad, 12)[0] // 16 * 8)
    size, = struct.unpack_from("<I", bad, 12)
    play = dict(second, **{"Pair.state1": first["Pair.state.auto"],
                           "Pair.state2": bytes(bad[:16 + size]) + b"END \0\0\0\0"})
    game.put(play)
    log = game.run(commands="20 LOAD_STATE_SLOT 2", frames=60)
    assert "Failed to load state" in log, log[-3000:]
    assert game.count()[0] > two[0] and same(game.count())
    game.coherent()
    game.put(play)
    game.run(commands="20 LOAD_STATE_SLOT 1", frames=60)
    assert one[0] < game.count()[0] and same(game.count())
    game.coherent()
    # The worker starts reading a slot, but may only finish after QUIT.
    # Apply the slot before exit capture. With no intervening game write,
    # the new automatic state still holds the older cartridge privately.
    game.put(play)
    log = game.run(commands="18 LOAD_STATE_SLOT 1;20 QUIT", frames=64,
                   threaded=True, interval=1, delay="slot")
    assert "Delaying state read" in log, log[-2000:]
    assert game.count()[0] > two[0]
    assert counters(battery(plain(game.auto))) == one
    assert (game.save / "Pair.state1").read_bytes() == play["Pair.state1"]
    assert not any(".bird-" in p.name for p in game.save.iterdir())
    assert RESUMED in game.run()
    game.coherent()
    if UNDO:
        game.put(play)
        game.run(commands="20 LOAD_STATE_SLOT 1;40 VRR_RUNLOOP_TOGGLE", frames=60)
        assert game.count()[0] > two[0] and same(game.count())
        game.coherent()
    # A limited slot range rotates without reaching a state set aside.
    game.put(mixed)
    assert MIXED in game.run(keep=3, frames=90, commands=";".join(
        f"{n} SAVE_STATE" for n in range(10, 80, 10)))
    assert (game.save / "Pair.state999").read_bytes() == first["Pair.state.auto"]
    assert len(game.slots()) <= 5, game.slots()
    # Pressed again at once: the state before, or its picture, is still being written.
    for threaded in (False, True):
        for keep, places in ((0, (1, 2, 3)), (3, ("", 1, 2))):
            game.put({})
            game.run(auto=False, keep=keep, frames=90, threaded=threaded,
                     commands="20 SAVE_STATE;24 SAVE_STATE;28 SAVE_STATE")
            states = [game.save / f"Pair.state{n}" for n in places]
            assert all(p.exists() for p in states), (threaded, keep, sorted(game.save.iterdir()))
            assert len({p.read_bytes() for p in states}) == 3
    print("PASS slots during play", flush=True)

    # Stop anywhere in the very first session. Whatever arrived is kept.
    game.put({})
    game.run()
    steps = game.steps.read_text().splitlines()
    for n in range(1, len(steps) + 1):
        game.put({})
        game.run(stop=n)
        saved = game.count()[0] if game.srm.exists() else 0
        game.run()
        assert game.count()[0] > saved and battery(plain(game.auto)) == plain(game.srm)
    print("PASS", len(steps), "stops in a first session", flush=True)

    # Periodic battery writes during play, with a power cut after each one. This game
    # never stops writing. Even with a one-second interval, each of
    # eight rechecks takes at least 45 frames (about 0.8 s here).
    # Leave time for all eight, then end during the following round.
    game.put(first)
    game.run(interval=1, frames=510)
    game.coherent()
    steps = game.steps.read_text().splitlines()
    # One publication during play and a later one at exit.
    assert sum(line.endswith("/Pair.srm") and " rename " in line for line in steps) == 2, steps
    for n in range(1, len(steps) + 1, 2):
        game.put(first)
        game.run(interval=1, frames=510, stop=n)
        saved = counters(plain(game.srm))[0]
        assert saved >= one[0]
        game.run()
        assert game.count()[0] > saved and battery(plain(game.auto)) == plain(game.srm)
        assert first["Pair.state.auto"] in game.files().values() or not game.slots()
    print("PASS", len(steps), "stops with periodic battery writes", flush=True)


def plain_bytes(game, data):
    path = game.folder / "decode"
    path.write_bytes(data)
    return plain(path)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    stop, core, *command = sys.argv[1:]
    for clock in (False, True):
        for zipped in (False, True):
            with tempfile.TemporaryDirectory(prefix="bird-pairs.") as tmp:
                print("clock", clock, "compressed", zipped, flush=True)
                check(Game(Path(tmp), command, Path(core), stop, clock, zipped))
