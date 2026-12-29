#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The small player against RetroArch, on a computer: the same cores, games and saves.

usage: check-player.py --retroarch FILE --cores FOLDER [--run "qemu-aarch64 -L ..."]
                       [--cc "cc FLAGS"] [CORE...]
       check-player.py --open-all --cores FOLDER [--run "..."] [--cc "cc FLAGS"]

--open-all needs every core supported by the player. It starts each with its
own small program, with no RetroArch to fall back to, and checks for pictures
and a state. For PlayStation, a new start also has to read the memory card
from the last one. Two more SNES programs check the SA-1, wide pictures and
MSU-1 files. The longer comparison below uses the six counting games.

FILE is birdOS's RetroArch with its null drivers (for snes9x its null video driver must
say that it draws, RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE, or that run never ends), FOLDER holds *_libretro.so for the
same machine. The games are those of save-count/rom.py: each picture changes battery
memory in a way that only the count explains, so a file alone says how far a game got
and whether any of it is old or torn. Every check goes both ways: what one program
leaves, the other goes on from, through the claim that the card's writer takes over.
"""
import argparse
import os
import re
import runpy
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "save-count"))
import rom  # noqa: E402

GAMES = {  # core: platform, game, folder under ROMS, its library's name
    "gambatte": ("gb", "gb", "GB", "Gambatte"), "mgba": ("gba", "gba", "GBA", "mGBA"),
    "nestopia": ("famicom", "nes", "FC", "Nestopia"), "snes9x": ("snes", "sfc", "SNES", "Snes9x"),
    "genesis_plus_gx": ("megadrive", "md", "MD", "Genesis Plus GX"),
    "gearsystem": ("mastersystem", "sms", "MS", "Gearsystem"),
}
CONFIG = dict(video_driver="null", audio_driver="null", input_driver="null", input_joypad_driver="null",
              video_threaded=False, video_vsync=False, config_save_on_exit=False, menu_driver="rgui",
              history_list_enable=False, content_runtime_log=False, content_runtime_log_aggregate=False,
              sort_savefiles_enable=False, sort_savestates_enable=False, savefiles_in_content_dir=False,
              savestates_in_content_dir=False, savestate_thumbnail_enable=False, savestate_auto_index=False,
              savestate_file_compression=True, save_file_compression=False, autosave_interval=10,
              auto_overrides_enable=False, auto_remaps_enable=False, vrr_runloop_enable=False,
              stdin_cmd_enable=False, network_cmd_enable=False)


def unpacked(path):
    data = path.read_bytes()
    if not data.startswith(b"#RZIPv"):
        return data
    total, = struct.unpack_from("<Q", data, 12)
    out, at = b"", 20
    while len(out) < total:
        size, = struct.unpack_from("<I", data, at)
        out += zlib.decompress(data[at + 4:at + 4 + size])
        at += 4 + size
    return out


def parts(state):
    """What a state is made of: {tag: bytes}."""
    assert state[:8] == b"RASTATE\1"
    out, at = {}, 8
    while state[at:at + 4] != b"END ":
        tag, size = state[at:at + 4], struct.unpack_from("<I", state, at + 4)[0]
        out[tag] = state[at + 8:at + 8 + size]
        at += 8 + (size + 7 & ~7)
    return out


class Card:
    def __init__(self, tmp, ask, core, zipped=False):
        self.tmp, self.ask, self.core = tmp / core / "card", ask, core
        self.platform, ending, folder, library = ask.games[core]
        self.run = self.tmp / "run"
        self.saves, self.states = self.tmp / "Saves/game", self.tmp / "States/game"
        self.root = self.tmp / "root"
        config = self.root / "storage/.config"
        for p in (self.run, self.saves, self.states, config / "retroarch/config", config / "system/configs",
                  self.root / "storage/roms/bios", self.tmp / folder):
            p.mkdir(parents=True)
        (config / "system/configs/system.cfg").write_text(
            "system.autohotkeys=1\nglobal.autosave=1\nglobal.incrementalsavestates=0\nglobal.analogue=1\n")
        (self.root / "storage/bird-data/Bird/dev").mkdir(parents=True)
        (self.root / "storage/bird-data/Bird/dev/small-player").write_text("log\n")
        text = "".join(f'{k} = "{str(v).lower() if isinstance(v, bool) else v}"\n' for k, v in dict(
            CONFIG, savefile_directory=self.saves, savestate_directory=self.states, savestate_auto_save=True,
            savestate_auto_load=True, libretro_info_path=self.tmp, system_directory=self.root / "storage/roms/bios",
            rgui_config_directory=config / "retroarch/config").items())
        (self.tmp / "ra.cfg").write_text(text)
        (config / "retroarch/retroarch.cfg").write_text(
            'savestate_file_compression = "true"\nsave_file_compression = "false"\naspect_ratio_index = "22"\n')
        rom_file = next(p for p in (tmp / "games").iterdir() if p.suffix == "." + ending)
        self.game = self.tmp / folder / rom_file.name
        self.game.write_bytes(rom_file.read_bytes())
        if zipped:
            with zipfile.ZipFile(self.game.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
                z.write(self.game, self.game.name)
            self.game.unlink()
            self.game = self.game.with_suffix(".zip")
        self.srm = self.saves / (self.game.stem + ".srm")
        self.auto = self.states / (self.game.stem + ".state.auto")
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.tmp), LANG="C", BIRD_PROVIDER_DIR=str(ask.cores),
                        BIRD_PROVIDER_CORE=core, BIRD_PROVIDER_ID="0" * 64 + "_" + "0" * 64,
                        BIRD_PROVIDER_SAVES=str(self.saves), BIRD_PROVIDER_STATES=str(self.states),
                        ASAN_OPTIONS="detect_leaks=0")

    def start(self, writer=True):
        env = dict(self.env, INVOCATION_ID=uuid.uuid4().hex)
        if writer:
            env["BIRD_SAVE_WRITER"] = "1"
        return env

    def player(self, *steps, writer=True, status=0, **more):
        """Our player runs these steps and leaves."""
        env = dict(self.start(writer), **more)
        script = self.tmp / "steps"
        script.write_text("\n".join(steps) + "\n")
        env["PLAY_SCRIPT"] = str(script)
        p = subprocess.run([*self.ask.run, self.ask.player, "--bird-session", self.platform, self.core, self.game,
                            self.saves, self.states], env=env, capture_output=True, text=True, timeout=300,
                           cwd=self.tmp if self.ask.open_all else None)
        self.log = p.stdout + p.stderr
        assert p.returncode == status, (self.core, p.returncode, self.log[-3000:])
        return self.settle(env, writer)

    def retroarch(self, frames, writer=True, extra=()):
        env = self.start(writer)
        p = subprocess.run([*self.ask.run, self.ask.retroarch, "-v", f"--max-frames={frames}", "--config",
                            self.tmp / "ra.cfg", *extra, "-L", self.ask.cores / f"{self.core}_libretro.so", self.game],
                           env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        self.log = p.stdout + p.stderr
        assert p.returncode == 0, (self.core, p.returncode, self.log[-3000:])
        return self.settle(env, writer)

    def settle(self, env, writer):
        """The card's writer, which bird-scope starts behind the menu."""
        claim = (self.run if self.ask.open_all else Path("/run/bird")) / f"unsaved-{env['INVOCATION_ID']}"
        self.claim = sorted(p.name for p in claim.iterdir()) if claim.exists() else []
        if writer and self.claim:
            subprocess.run([*self.ask.run, self.ask.retroarch, "--bird-write-save", env["INVOCATION_ID"]],
                           env=self.env, check=True, capture_output=True, timeout=120)
        assert not claim.exists(), sorted(claim.iterdir())
        return self

    def count(self):
        """(pictures, power-ons) in the battery file, which has to be whole."""
        pictures, starts, wrong = rom.read(self.srm.read_bytes())
        assert not wrong, (self.core, wrong)
        return pictures, starts


def good(what):
    print(f"  ok {what}", flush=True)


def blocks(state):
    """The parts of a state, with what names the run or the clock left out."""
    found = parts(state)
    assert set(found) <= {b"MEM ", b"BIRD"}, set(found)
    return found


def check_same(make):
    """The same pictures from the start give the same files, byte for byte."""
    a, b = make(), make()
    a.player("run 240")
    b.retroarch(240)
    mine, theirs = blocks(unpacked(a.auto)), blocks(unpacked(b.auto))
    assert a.srm.read_bytes() == b.srm.read_bytes()
    assert mine[b"MEM "] == theirs[b"MEM "], (len(mine[b"MEM "]), len(theirs[b"MEM "]))
    assert mine[b"BIRD"] == theirs[b"BIRD"], (mine[b"BIRD"][:200].hex(), theirs[b"BIRD"][:200].hex())
    assert sorted(p.name for p in a.saves.iterdir()) == sorted(p.name for p in b.saves.iterdir())
    assert a.auto.read_bytes()[:20] == b.auto.read_bytes()[:20]
    good(f"240 pictures: battery file and state are RetroArch's, byte for byte ({len(mine[b'MEM '])} bytes)")


def check_ways(make):
    """Through the claim in RAM and its writer, and without one."""
    for writer in (True, False):
        card = make()
        card.player("run 300", writer=writer)
        assert bool(card.claim) == writer, card.claim
        n = card.count()[0]
        for i in range(2):
            card.retroarch(120, writer=writer)
            assert "Resume applied" in card.log, card.log[-2000:]
            m, starts = card.count()
            assert starts == 1 and n < m <= n + 120, (n, m, starts)
            card.player("run 120", writer=writer)
            assert "resume 0" in card.log
            n, starts = card.count()
            assert starts == 1 and m < n <= m + 121, (m, n, starts)
    good("goes on where RetroArch was left, and RetroArch where it was left, four times each way")


def check_slots(make):
    card = make()
    card.player("run 200", "slot 3", "save")
    state = card.states / (card.game.stem + ".state3")
    assert (card.states / (state.name + ".png")).read_bytes().startswith(b"\x89PNG")
    assert blocks(unpacked(state))[b"MEM "] == blocks(unpacked(card.auto))[b"MEM "]
    n = card.count()[0]
    state.replace(card.auto)
    card.retroarch(60)
    # The Mega Drive's states leave the cartridge out, and only the state of an exit gets
    # it beside them: a slot is no resume point there, in RetroArch neither.
    alone = "Started from your in-game save" in card.log
    assert alone == (card.core == "genesis_plus_gx"), card.log[-1500:]
    assert alone or n < card.count()[0] <= n + 60 and card.count()[1] == 1, card.log[-1500:]
    good("a chosen slot made here is what RetroArch reads")

    card = make()
    card.retroarch(200)
    card.auto.replace(card.states / (card.game.stem + ".state"))
    card.player("run 30", "load", "run 60", "sum", "unload", "sum", "save", "run 5", "save", "unsave", "slot 7", "load")
    assert "Failed to load state" in card.log and "Undid load state" in card.log and "Restored old save state" in card.log
    good("a slot from RetroArch opens here; undoing a load and a save works; an empty slot says so")

    card = make()
    config = card.root / "storage/.config/system/configs/system.cfg"
    config.write_text(config.read_text().replace("incrementalsavestates=0", "incrementalsavestates=1\nglobal.maxincrementalsaves=3"))
    card.player("run 40", *["save", "run 5"] * 6)
    names = sorted(p.name[len(card.game.stem):] for p in card.states.iterdir() if not p.name.endswith((".png", ".auto")))
    assert names == [".state", ".state1", ".state3"], names     # six saves in places 0 to 3, one of them kept free
    good("states with numbers of their own: the oldest goes after the newest is there")


def check_harm(make):
    card = make()
    card.player("run 200")
    n = card.count()[0]
    env = card.start()
    script = card.tmp / "steps"
    script.write_text("run 400\nbattery\nrun 100000000\n")
    p = subprocess.Popen([*card.ask.run, card.ask.player, "--bird-session", card.platform, card.core, card.game,
                          card.saves, card.states], env=dict(env, PLAY_SCRIPT=str(script)),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 60
    while card.count()[0] == n:
        assert p.poll() is None and time.monotonic() < end
        time.sleep(.05)
    time.sleep(.2)
    p.kill()
    p.wait()
    shutil.rmtree(Path("/run/bird") / f"unsaved-{env['INVOCATION_ID']}", ignore_errors=True)
    n, starts = card.count()
    card.player("run 60")
    m, starts = card.count()
    assert "Started from your in-game save" in card.log and m > n, (n, m, starts, card.log)
    good("killed in play: the battery file is whole and newer than the state, and it wins")

    p = subprocess.Popen([*card.ask.run, card.ask.player, "--bird-session", card.platform, card.core, card.game,
                          card.saves, card.states], env=dict(card.start(False), PLAY_SCRIPT=str(script)),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(1.5)
    for _ in range(3):
        p.send_signal(signal.SIGTERM)
        time.sleep(.002)
    out = p.communicate(timeout=60)[0].decode()
    assert p.returncode == 0, (p.returncode, out)
    n, starts = card.count()
    card.retroarch(60)
    assert "Resume applied" in card.log and card.count()[0] > n
    good("asked to end three times while playing: one whole save, and RetroArch goes on from it")

    data = card.srm.read_bytes()
    card.auto.write_bytes(card.auto.read_bytes()[:200])
    n = card.count()[0]
    card.player("run 30")
    assert card.count()[0] > n and "resume 0" in card.log, card.log
    good("a torn state: the game starts from its battery file, the state is kept")

    card.auto.unlink()
    card.srm.write_bytes(b"#RZIPv\1#" + bytes(40))
    card.player("run 30", "sum")
    kept = [p.name for p in card.saves.iterdir() if p != card.srm]
    assert kept and (card.saves / kept[0]).stat().st_size == 48, kept
    card.srm.write_bytes(data)
    good("a battery file that can't be read is put aside, not written over")

    card = make()
    card.player("run 100")
    n = card.count()
    before = card.auto.read_bytes()
    card.tmp.joinpath("States").rename(card.tmp / "gone")       # no folder: nothing can be written there
    env = card.start(False)
    card.tmp.joinpath("steps").write_text("run 50\n")
    p = subprocess.run([*card.ask.run, card.ask.player, "--bird-session", card.platform, card.core, card.game,
                        card.saves, card.states], env=dict(env, PLAY_SCRIPT=str(card.tmp / "steps")), capture_output=True)
    left = Path("/run/bird") / f"unsaved-{env['INVOCATION_ID']}"
    assert p.returncode == 74 and {"0.data", "0.path"} <= {f.name for f in left.iterdir()}, (p.returncode, p.stderr)
    shutil.rmtree(left)
    card.tmp.joinpath("gone").rename(card.tmp / "States")
    assert card.auto.read_bytes() == before and card.count()[0] >= n[0]
    good("the card takes nothing: status 74, and the state stays in memory for the rescue")


def check_leave(make):
    """RetroArch goes on from the same moment, with the same arguments: in the game when something
    was plugged in, with its menu open and the game still after ALL SETTINGS."""
    for step, least, most, how in (("over", 240, 262, "and it goes on there"), ("leave", 185, 205, "with all settings open")):
        over(make(), step, least, most)
        good(f"over to RetroArch in the middle of a game, {how}")


def over(card, step, least, most):
    other = card.tmp / "retroarch"
    other.write_text(f"""#!/bin/sh
[ "$1" = --bird-session ] && [ "$BIRD_SAVE_WRITER" = 1 ] || exit 9
echo "claims:" /run/bird/unsaved-$INVOCATION_ID*
exec {shlex.join(map(str, [*card.ask.run, card.ask.retroarch]))} -v --max-frames=60 --config {card.tmp}/ra.cfg \\
    -L {card.ask.cores}/"$3"_libretro.so "$4"
""")
    other.chmod(0o755)
    card.player("run 200", step)
    assert "Resume applied" in card.log and "claims: /run/bird/unsaved-" in card.log and "*" in card.log, card.log[-2000:]
    n, starts = card.count()
    assert starts == 1 and least <= n <= most, (step, n, starts)


def check_zip(make):
    card = make(zipped=True)
    card.player("run 100")
    card.retroarch(100)
    assert "Resume applied" in card.log and card.count()[1] == 1
    card.player("run 100")
    assert card.count()[0] >= 270 and card.count()[1] == 1
    good("the same from a .zip")


CHECKS = check_same, check_ways, check_slots, check_harm, check_leave, check_zip


def check_open(card):
    card.player("run 240", "sum", writer=False)
    drew = re.search(r"^pictures (\d+) of 240,", card.log, re.MULTILINE)
    if not drew or not int(drew[1]) or not re.search(r"^picture [1-9]\d* ", card.log, re.MULTILINE):
        raise SystemExit(f"{card.core}: expected a picture from the player\n{card.log[-2000:]}")
    if not card.auto.is_file() or not blocks(unpacked(card.auto)).get(b"MEM "):
        raise SystemExit(f"{card.core}: no automatic state")
    good(f"opened, pictures drawn: {drew[1]}, automatic state")


def check_snes(make):
    """One run, then another from its automatic state, changing width in both."""
    import snes_extra
    for sa1 in (True, False):
        card = make()
        snes_extra.write(card.game, sa1)
        last = mark = None
        for _ in range(2):
            card.player("run 32", "size", "run 64", "size", "run 144", writer=False)
            assert re.findall(r"^width (\d+)$", card.log, re.M) == ["256", "512"], card.log
            count, starts = card.count()
            # The first few pictures initialize battery memory. The second run
            # must resume the counter at once, without another power-on.
            assert starts == 1, (starts, card.log)
            if last is None:
                assert 224 <= count <= 240, count
            else:
                assert count == last + 240, (last, count)
            last = count
            saved = rom.plain(card.srm.read_bytes())[32:35]
            if sa1:
                assert saved[2] == 0x5a and saved[:2] != mark, saved
                mark = saved[:2]
            else:
                # 'S' from S-MSU1, playing and repeating, last byte of the data file
                assert saved[0] == ord("S") and saved[1] & 0x30 == 0x30 and saved[2] == (count - 1) % 256, saved
        good(("SA-1 counter" if sa1 else "MSU-1 data and track") + ", both widths across a resume")


def check_card(card):
    """A new process and no state each time. Only the memory card carries the count."""
    before = None
    for starts in range(1, 4):
        if before is not None:
            card.auto.unlink()
        check_open(card)
        data = unpacked(card.srm)
        if (len(data) != 128 * 1024 or data[:2] != b"MC" or data[128] != 0x51 or
                data[138:150] != b"BIRDOScount\0" or data[8192:8196] != b"SC\x11\x01" or
                data[8448:8468] != b"BIRD-CARD-COUNT!" + struct.pack("<I", starts)):
            raise SystemExit(f"{card.core}: wrong memory card on start {starts}")
        if before is not None and (data[:8464] != before[:8464] or data[8468:] != before[8468:]):
            raise SystemExit(f"{card.core}: something besides the count changed on start {starts}")
        before = data
    good("the memory card counted three starts")


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ask.add_mutually_exclusive_group(required=True)
    mode.add_argument("--retroarch", type=Path)
    mode.add_argument("--open-all", action="store_true")
    ask.add_argument("--cores", type=Path, required=True)
    ask.add_argument("--run", type=shlex.split, default=[])
    ask.add_argument("--cc", type=shlex.split, default=["cc", "-O1", "-g", "-fsanitize=address,undefined"])
    ask.add_argument("--keep", type=Path)
    ask.add_argument("core", nargs="*")
    ask = ask.parse_args()
    ask.cores = ask.cores.resolve()
    ask.games = dict(GAMES)
    if ask.open_all:
        if ask.core:
            raise SystemExit("--open-all does not accept a subset of cores")
        ask.games["pcsx_rearmed"] = ("psx", "exe", "PSX", "PCSX-ReARMed")
        missing = [c for c in ask.games if not (ask.cores / f"{c}_libretro.so").is_file()]
        if missing:
            raise SystemExit("missing cores: " + ", ".join(missing))
        ask.cc.append('-DBIRD_SAVE_RUN="run"')
    else:
        ask.retroarch = ask.retroarch.resolve()
        Path("/run/bird").mkdir(exist_ok=True)
    cores = ask.core or [c for c in ask.games if (ask.cores / f"{c}_libretro.so").is_file()]
    if not cores:
        raise SystemExit("no cores to check")
    if ask.keep:
        tmp = ask.keep.resolve()
        tmp.mkdir(parents=True)
    else:
        tmp = Path(tempfile.mkdtemp(prefix="check-player-"))
    try:
        subprocess.run([sys.executable, HERE / "save-count/rom.py", "write", tmp / "games"], check=True)
        if ask.open_all:
            psx = runpy.run_path(str(HERE / "check-pcsx.py"))
            (tmp / "games/count.exe").write_bytes(psx["card_program"]())
        for core in cores:
            print(core, flush=True)
            folder = tmp / core
            folder.mkdir()
            ask.player = folder / "bird-play"
            # Every card is made at the same place, which is built in.
            subprocess.run([HERE.parent.parent / "apps/player/build.sh", ask.player, *ask.cc, "-DPLAY_TEST",
                            "-DPLAY_GUEST", f'-DPLAY_ROOT="{folder}/card/root"',
                            f'-DPLAY_OTHER="{folder}/card/retroarch"'], check=True)

            def make(zipped=False):
                last = folder / "card"
                if last.exists():
                    last.rename(folder / f"card-{time.monotonic_ns()}")
                return Card(tmp, ask, core, zipped)
            if ask.open_all and core == "pcsx_rearmed":
                check_card(make())
            elif ask.open_all:
                check_open(make())
                if core == "snes9x":
                    check_snes(make)
            else:
                for check in CHECKS:
                    check(make)
    finally:
        if not ask.keep:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
