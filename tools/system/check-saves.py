"""Run the real source frontend in the disposable guest, without any devices."""
import os
from pathlib import Path
import resource
import signal
import subprocess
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


def check(frontend, core, provider=None):
    def run(zip_files, limited=False, append=False, state_support=True):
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
                    savestate_auto_load=True, savestate_thumbnail_enable=True,
                    savestate_file_compression=zip_files, save_file_compression=zip_files,
                    auto_overrides_enable=False, auto_remaps_enable=False)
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
        rom = folder / "Save.gb"
        cfg = folder / "test.cfg"
        rom.write_bytes(cartridge())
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


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if "BIRD_PROVIDER_DIR" in os.environ:
        import hashlib
        provider = {k: os.environ[k] for k in ("BIRD_PROVIDER_DIR", "BIRD_PROVIDER_STATES",
                    "BIRD_PROVIDER_SAVES", "LIBRETRO_DIRECTORY", "BIRD_PROVIDER_ID", "BIRD_PROVIDER_CORE")}
        assert provider["LIBRETRO_DIRECTORY"] == provider["BIRD_PROVIDER_DIR"]
        core = Path(provider["BIRD_PROVIDER_DIR"]) / "gambatte_libretro.so"
        key = "_".join(hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (core, core.with_suffix(".info")))
        assert provider["BIRD_PROVIDER_ID"] == key
        assert provider["BIRD_PROVIDER_STATES"].endswith(f"/States/gambatte_p1_{key}/GB/Save.gb")
        assert provider["BIRD_PROVIDER_SAVES"].endswith(f"/Saves/gambatte_p1_{key}/GB/Save.gb")
        check(["/usr/bin/retroarch"], core, provider)
    else:
        check(["/usr/bin/retroarch"], Path("/tmp/cores/gambatte_libretro.so"))
