"""Run the real source frontend in the disposable guest with synthetic data."""
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile


def cartridge():
    # Original MBC1 fixture. No boot ROM or graphics. Enable cartridge RAM
    # and keep incrementing one byte so every run exercises persistence.
    rom = bytearray(32768)
    rom[0x100:0x104] = bytes.fromhex("00 c3 50 01")
    rom[0x134:0x13c] = b"BIRDSAVE"
    rom[0x147:0x14a] = bytes((3, 0, 2))
    rom[0x14d] = -sum(rom[0x134:0x14d]) - 25 & 255
    program = bytes.fromhex("f3 3e 0a ea 00 00 21 00 a0 34 18 fd")
    rom[0x150:0x150 + len(program)] = program
    rom[0x14e:0x150] = (sum(rom) & 65535).to_bytes(2, "big")
    return rom


def pce_cartridge():
    # Original 8 KiB HuCard; no commercial ROM or BIOS.
    code = bytearray()
    marks = {}
    fixups = []
    def emit(*values):
        code.extend(values)
    def lda(value):
        emit(0xA9, value)
    def sta(address):
        emit(0x8D, address & 255, address >> 8)
    def write(address, value):
        lda(value)
        sta(address)
    def label(name):
        marks[name] = len(code)
    def branch(op, target):
        emit(op, 0)
        fixups.append((len(code) - 1, target))

    emit(0x78, 0xD8, 0xD4) # SEI / CLD / CSH
    lda(0xFF); emit(0x53, 1) # TAM #$01: bank 0 maps I/O
    lda(0xF8); emit(0x53, 2) # TAM #$02: bank 1 maps work RAM
    lda(0xF7); emit(0x53, 4) # TAM #$04: bank 2 maps backup RAM
    write(0x2000, 0) # previous pad bit
    write(0x2001, 0) # volatile frame counter
    write(0x0000, 5); write(0x0002, 8) # observe vblank via VDC status
    write(0x0800, 0) # PSG channel 0
    write(0x0801, 0xFF) # master left/right balance
    write(0x0804, 0) # channel stopped, waveform writes allowed
    for sample in [5]*16 + [26]*16:
        write(0x0806, sample)
    write(0x0802, 0)
    write(0x0803, 1) # period $100
    write(0x0805, 0xFF)
    write(0x0804, 0x9F)

    label('loop')
    emit(0xAD, 0, 0, 0x29, 0x20) # LDA VDC status; AND #vblank
    branch(0xF0, 'read_pad')
    emit(0xEE, 0x41, 0x40) # increment persistent frame counter
    emit(0xEE, 0x01, 0x20, 0xAD, 0x01, 0x20) # increment/load volatile counter
    sta(0x4042) # mirror volatile progress onto battery for external check
    label('read_pad')
    write(0x1000, 3)
    write(0x1000, 0)
    emit(0xAD, 0, 0x10, 0x29, 1) # LDA $1000; AND #1 (I, active-low)
    branch(0xD0, 'up')
    emit(0xAD, 0, 0x20) # LDA $2000; already held?
    branch(0xD0, 'held')
    write(0x2000, 1)
    emit(0xEE, 0x40, 0x40) # INC $4040, one per observed press
    label('held')
    lda(0x38)
    branch(0x80, 'draw')
    label('up')
    write(0x2000, 0)
    lda(0x07)
    label('draw')
    emit(0xAA) # TAX, hold color while resetting palette address
    write(0x0402, 0)
    write(0x0403, 1)
    emit(0x8A) # TXA
    sta(0x0404)
    write(0x0405, 0)
    branch(0x80, 'loop')

    for offset, target in fixups:
        displacement = marks[target] - (offset + 1)
        assert -128 <= displacement <= 127
        code[offset] = displacement & 255
    rom = bytearray(8192)
    rom[:len(code)] = code
    rom[-2:] = b'\x00\xe0' # reset runs from bank 0 mapped at $e000
    return rom


def check(frontend, core, provider=None, pce=False):
    def run(zip_files, limited=False, append=False, state_support=True, resume=True):
        opts = dict(video_driver="null", audio_driver="null",
                    input_driver="null", input_joypad_driver="null",
                    video_threaded=False, video_vsync=False, config_save_on_exit=False,
                    menu_driver="rgui", menu_show_start_screen=False,
                    history_list_enable=False, content_runtime_log=False,
                    content_runtime_log_aggregate=False, libretro_info_path=core.parent,
                    system_directory=folder, savestate_directory=folder,
                    savefile_directory=folder, sort_savefiles_enable=False,
                    sort_savestates_enable=False, savefiles_in_content_dir=False,
                    savestates_in_content_dir=False, savestate_auto_save=True,
                    savestate_auto_load=resume, savestate_thumbnail_enable=True,
                    savestate_file_compression=zip_files, save_file_compression=zip_files,
                    auto_overrides_enable=False, auto_remaps_enable=False)
        if pce:
            actions = folder / "actions.json"
            actions.write_text(json.dumps([
                dict(frame=0, action=1, param_num=0, param_str="PCE fixture"),
                dict(frame=12, action=16, param_num=1 << 8),  # RetroPad A
                dict(frame=20, action=32, param_num=1 << 8),
            ]))
            opts.update(input_driver="test", input_joypad_driver="test",
                        test_input_file_joypad=actions, input_player1_a_btn=8)
        extra = []
        if provider:
            # Retained configuration points at an overlay and a legacy
            # state. Neither setting may redirect this managed request.
            opts.update(libretro_directory="/tmp/cores", libretro_info_path="/tmp/cores",
                        core_info_cache_enable=True, savestates_in_content_dir=True,
                        savefiles_in_content_dir=True, config_save_on_exit=True,
                        config_save_minimal=append)
            if append:
                overrides = folder / "retained.cfg"
                overrides.write_text(f'savestate_directory = "{folder}"\n'
                                     'core_info_cache_enable = "true"\n'
                                     'savestates_in_content_dir = "true"\n')
                extra = ["--appendconfig", overrides]
        cfg.write_text("".join(f'{k} = "{str(v).lower() if isinstance(v, bool) else v}"\n'
                               for k, v in opts.items()))

        def constrain():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (32, 32))

        p = subprocess.run([*frontend, "-v", "--max-frames=32", "--config", cfg,
                            *extra, "-L", core, rom], cwd=folder, timeout=35,
                           env=dict(PATH="/usr/bin:/bin", HOME=str(folder), LANG="C",
                                    XDG_CONFIG_HOME=str(folder), **(provider or {})),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           preexec_fn=constrain if limited else None)
        log = p.stdout.decode(errors="replace")
        if p.returncode or state_support != ("Auto save state to" in log or
                                             "Preserving previous automatic state" in log):
            raise ValueError((p.returncode, log[-2000:]))
        assert not list(folder.glob(".bird-save-*"))
        if provider:
            saved = cfg.read_text().splitlines()
            for name in ("libretro_directory", "libretro_info_path", "savefile_directory",
                         "savestate_directory", "savestates_in_content_dir",
                         "savefiles_in_content_dir", "core_info_cache_enable"):
                value = opts[name]
                value = str(value).lower() if isinstance(value, bool) else str(value)
                assert [s for s in saved if s.startswith(name + " ")] == [f'{name} = "{value}"'], name
        return log

    with tempfile.TemporaryDirectory(prefix="bird-saves.") as tmp:
        folder = Path(tmp)
        rom = folder / ("Save.pce" if pce else "Save.gb")
        cfg = folder / "test.cfg"
        rom.write_bytes(pce_cartridge() if pce else cartridge())
        if pce:
            state_dir = Path(provider["BIRD_PROVIDER_STATES"]) if provider else folder
            save_dir = Path(provider["BIRD_PROVIDER_SAVES"]) if provider else folder
            state, sram = state_dir / "Save.state.auto", save_dir / "Save.srm"
            assert not state.exists() and not sram.exists()
            legacy = folder / "Save.state.auto"
            if provider:
                legacy.write_bytes(b"unattributed state")
            first = run(False)
            assert "Resume applied." not in first
            good = sram.read_bytes()
            count, session = good[0x41:0x43]
            assert len(good) == 2048 and 10 < count < 64 and count == session and good[0x40] == 1
            assert state.read_bytes().startswith(b"RASTATE")
            assert "Resume applied." in run(False)
            next_count, next_session = sram.read_bytes()[0x41:0x43]
            assert count < next_count == next_session and sram.read_bytes()[0x40] == 2
            # A fresh session must read the battery, but not its old volatile counter.
            assert "Resume applied." not in run(False, resume=False)
            last_count, last_session = sram.read_bytes()[0x41:0x43]
            assert next_count < last_count and last_count - next_count == last_session
            assert sram.read_bytes()[0x40] == 3
            if provider:
                assert legacy.read_bytes() == b"unattributed state"
                assert not (folder / "Save.srm").exists()
            print("PASS PCE HuCard battery and automatic resume:", count, next_count, last_count, flush=True)
            return
        if provider:
            legacy = folder / "Save.state.auto"
            legacy.write_bytes(b"unattributed")
            current = Path(provider["BIRD_PROVIDER_STATES"]) / legacy.name
            assert not current.exists()
            first = run(False)
            assert "Resume applied." not in first and "Resume rejected" not in first, first[-900:]
            assert current.read_bytes().startswith(b"RASTATE")
            assert "Resume applied." in run(False, append=True)
            assert len((Path(provider["BIRD_PROVIDER_SAVES"]) / "Save.srm").read_bytes()) == 8192
            assert not (folder / "Save.srm").exists()
            assert legacy.read_bytes() == b"unattributed"
            # A positive run alone could also mean the frontend never
            # read metadata and assumed default support. Reverse the
            # test on a disposable copy, changing only the .info.
            original = current.read_bytes()
            disabled = folder / "disabled"
            disabled.mkdir()
            binary = disabled / core.name
            binary.write_bytes(core.read_bytes())
            binary.with_suffix(".info").write_text('savestate = "false"\n')
            core = binary
            provider = dict(provider, BIRD_PROVIDER_DIR=str(disabled),
                            LIBRETRO_DIRECTORY=str(disabled))
            log = run(False, state_support=False)
            assert "Resume applied." not in log and current.read_bytes() == original
            print("PASS verified pair, retained overlay, private automatic state and resume")
            return
        state, sram = folder / "Save.state.auto", folder / "Save.srm"
        thumb = folder / "Save.state.auto.png"
        for compressed in (False, True):
            existed = state.exists()
            log = run(compressed)
            assert ("Resume applied." in log) == existed, log[-900:]
            good = state.read_bytes(), sram.read_bytes(), thumb.read_bytes()
            assert good[2].startswith(b"\x89PNG\r\n\x1a\n") and good[2][-8:-4] == b"IEND"
            print("Published state and SRAM", compressed, *map(len, good), flush=True)
            assert good[0].startswith(b"#RZIP" if compressed else b"RASTATE")
            assert (good[1].startswith(b"#RZIP") if compressed else len(good[1]) == 8192)
            log = run(compressed, limited=True)
            assert "Resume applied." in log and "failed." in log, log[-900:]
            assert (state.read_bytes(), sram.read_bytes(), thumb.read_bytes()) == good
        # A bad thumbnail destination must not crash the encoder or lose
        # a successful state. The next run must still resume and save.
        thumb.unlink()
        thumb.mkdir()
        log = run(True)
        assert "Resume applied." in log and "Unable to save thumbnail" in log
        thumb.rmdir()
        assert "Resume applied." in run(False)
        state.write_bytes(b"RASTATE\x01MEM \xff\xff\xff\xff")
        before = state.read_bytes(), thumb.read_bytes()
        log = run(True)
        # The damaged state moves to a slot with its thumbnail. Play and
        # saving continue from the battery.
        kept = folder / "Save.state999"
        assert "is kept in state slot 999" in log, log[-900:]
        assert (kept.read_bytes(), (folder / "Save.state999.png").read_bytes()) == before
        assert "Resume applied." in run(True)
        print("PASS raw and RZIP states, SRAM, thumbnails, failed writes and rejected input")


def check_buttons(frontend, core):
    """Use an existing fixed slot. A load publishes battery RAM before restore."""
    import fcntl
    import struct
    import time

    # Only the diskless source guest has this combination. Never create a
    # keyboard on the host or inject a chord into an installed session.
    assert "rootfstype=ramfs" in Path("/proc/cmdline").read_text()
    assert Path("/flash/bird/check").is_file()
    Path("/dev/input").mkdir(exist_ok=True)

    def device(fd, name, keys, pad=False):
        fcntl.ioctl(fd, 0x405c5503, struct.pack("<HHHH80sI", 25 if pad else 3, 18507 if pad else 3,
                                                5343 if pad else 3, 256, name, 0))
        fcntl.ioctl(fd, 0x40045564, 1)
        for key in keys:
            fcntl.ioctl(fd, 0x40045565, key)
        if pad:
            fcntl.ioctl(fd, 0x40045564, 3)
            for axis in (0, 1, 3, 4):
                fcntl.ioctl(fd, 0x40045567, axis)
                fcntl.ioctl(fd, 0x401c5504, struct.pack("<H2x6i", axis, 0, -32767, 32767, 0, 0, 0))
        fcntl.ioctl(fd, 0x5501)

    def press(key):
        for code, down in ((316, 1), (key, 1), (key, 0), (316, 0)):
            pad.write(struct.pack("<qqHHi", 0, 0, 1, code, down) + bytes(24))
            time.sleep(.12)

    def wait_for(test):
        end = time.monotonic() + 6
        while not test():
            if time.monotonic() > end or app.poll() is not None:
                raise AssertionError(log.read_text(errors="replace")[-2400:])
            time.sleep(.04)

    with tempfile.TemporaryDirectory() as tmp, open("/dev/uinput", "wb", buffering=0) as keyboard, \
            open("/dev/uinput", "wb", buffering=0) as pad:
        folder = Path(tmp)
        device(keyboard, b"Test keyboard", range(1, 100))
        device(pad, b"H700 Gamepad", (304, 305, 307, 308, *range(310, 319), *range(544, 548)), True)
        maps = folder / "pads"
        maps.mkdir()
        profile = maps / "H700 Gamepad.cfg"
        original = (Path("/tmp/joypads") / profile.name).read_text()
        swapped = original.replace('input_l_btn = "4"', 'input_l_btn = "5"').replace(
            'input_r_btn = "5"', 'input_r_btn = "4"')
        assert swapped != original
        rom, cfg, log = folder / "Slot.gb", folder / "test.cfg", folder / "log"
        slot, battery = folder / "Slot.state", folder / "Slot.srm"
        rom.write_bytes(cartridge())
        settings = dict(video_driver="null", audio_driver="null", input_driver="udev",
                        input_joypad_driver="udev", joypad_autoconfig_dir=maps, input_autodetect_enable="true",
                        config_save_on_exit="false", auto_overrides_enable="false", auto_remaps_enable="false",
                        libretro_info_path=core.parent, savefile_directory=folder, savestate_directory=folder,
                        sort_savefiles_enable="false", sort_savestates_enable="false", savestate_auto_index="false",
                        autosave_interval=0, state_slot=0, vrr_runloop_enable="true", menu_driver="rgui",
                        input_save_state_btn=5, input_load_state_btn=4, input_enable_hotkey_btn=19,
                        bird_auto_hotkeys="true")
        cfg.write_text("".join(f'{k} = "{v}"\n' for k, v in settings.items()))
        # Wait for the synthetic event nodes to acquire udev properties.
        # The virtual machine has no built-in keyboard for the udev input driver.
        for _ in range(200):
            properties = set()
            for path in Path("/run/udev/data").glob("c13:*"):
                try:
                    properties.update(path.read_text(errors="replace").splitlines())
                except FileNotFoundError:
                    continue
            if {"E:ID_INPUT_KEYBOARD=1", "E:ID_INPUT_JOYSTICK=1"} <= properties:
                break
            time.sleep(.04)
        else:
            raise AssertionError("virtual pad or keyboard unavailable")
        for text in (original, swapped):
            profile.write_text(text)
            battery.unlink(missing_ok=True)
            with log.open("wb") as output, subprocess.Popen(
                    [*frontend, "-v", "--config", cfg, "-L", core, rom], cwd=folder, stdout=output,
                    stderr=subprocess.STDOUT, env=dict(PATH="/usr/bin:/bin", LANG="C", HOME=tmp,
                                                        XDG_CONFIG_HOME=tmp)) as app:
                try:
                    wait_for(lambda: "configured in port 1" in log.read_text(errors="replace"))
                    time.sleep(.25)
                    assert not battery.exists()
                    press(311)
                    if text == original:
                        wait_for(slot.is_file)
                        first = slot.read_bytes()
                        assert first
                    else:
                        wait_for(battery.is_file)
                        assert slot.read_bytes() == first
                        press(310)
                        wait_for(lambda: slot.read_bytes() != first)
                finally:
                    app.terminate()
                    if app.wait(timeout=7):
                        raise AssertionError(log.read_text(errors="replace")[-2400:])
    print("PASS effective pad load preserved the selected slot and save replaced it")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if sys.argv[1:] == ["--buttons"]:
        check_buttons(["/usr/bin/retroarch"], Path("/tmp/cores/gambatte_libretro.so"))
        sys.exit(0)
    pce = sys.argv[1:2] == ["--pce"]
    frontend = sys.argv[2:] if pce and len(sys.argv) > 2 else ["/usr/bin/retroarch"]
    core_name, title = ("beetle_pce_fast", "PCE/Save.pce") if pce else ("gambatte", "GB/Save.gb")
    if "BIRD_PROVIDER_DIR" in os.environ:
        import hashlib
        provider = {k: os.environ[k] for k in ("BIRD_PROVIDER_DIR", "BIRD_PROVIDER_STATES",
                    "BIRD_PROVIDER_SAVES", "LIBRETRO_DIRECTORY", "BIRD_PROVIDER_ID", "BIRD_PROVIDER_CORE")}
        assert provider["LIBRETRO_DIRECTORY"] == provider["BIRD_PROVIDER_DIR"]
        core = Path(provider["BIRD_PROVIDER_DIR"]) / f"{core_name}_libretro.so"
        key = "_".join(hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (core, core.with_suffix(".info")))
        assert provider["BIRD_PROVIDER_ID"] == key and provider["BIRD_PROVIDER_CORE"] == core_name
        assert provider["BIRD_PROVIDER_STATES"].endswith(f"/States/{core_name}_p1_{key}/{title}")
        assert provider["BIRD_PROVIDER_SAVES"].endswith(f"/Saves/{core_name}_p1_{key}/{title}")
        check(frontend, core, provider, pce=pce)
    else:
        check(frontend, Path(f"/tmp/cores/{core_name}_libretro.so"), pce=pce)
