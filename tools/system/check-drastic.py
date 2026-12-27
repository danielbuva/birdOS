"""Run the source starter with a fake program, mapper and disposable storage."""
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def executable(path, text):
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)


def check(root, starter):
    profile = root / "storage/.config/drastic"
    roms = root / "storage/roms"
    game = roms / "NDS/A (1) [x] & B = it's here.zip"
    game.parent.mkdir(parents=True)
    game.write_bytes(b"test")
    profile.parent.mkdir(parents=True)
    defaults = root / "defaults/drastic"
    (defaults / "config").mkdir(parents=True)
    (defaults / "drastic.gptk").write_text("controls")
    (defaults / "config/drastic.cfg").write_text(
        "hires_3d = 1\nthreaded_3d = 1\nfix_main_2d_screen = 0\nbackup_in_savestates = 1\n"
        "firmware.language = 1\n")
    # The person's copy on the card (bird-drastic.h).
    own = root / "storage/bird-data/DraStic"
    (own / "system").mkdir(parents=True)
    for name in ("game_database.xml", "drastic_logo_0.raw", "drastic_logo_1.raw",
                 "system/drastic_bios_arm7.bin", "system/drastic_bios_arm9.bin"):
        (own / name).write_text("theirs " + name)
    executable(own / "drastic", """
[[ -d backup && -d savestates && -f "$1" && $SDL_TOUCH_MOUSE_EVENTS == 0 ]] || exit 2
if [[ -f $LAB/system.cfg ]]; then
    [[ $DSHOOK_SHADER == lcd && $DSHOOK_MIC_THRESH == 2 ]] || exit 3
else
    [[ $DSHOOK_SHADER == none && -z $DSHOOK_MIC_THRESH ]] || exit 4
fi
printf '%s' "$1" >"$LAB/ran"
if [[ -f $LAB/hold ]]; then exec sleep 20; fi
exit 17
""")
    executable(root / "mapper", """
# It must not find what it would end DraStic with.
[[ $PATH == /none && $# == 4 && $1 == -sudokill && $2 == drastic && $3 == -c && $4 == drastic.gptk &&
   $SDL_GAMECONTROLLERCONFIG_FILE == "$LAB/defaults/SDL-GameControllerDB/gamecontrollerdb.txt" ]] || exit 3
echo "$$" >"$LAB/pid"
exec /bin/sleep 20
""")
    settings = root / "system.cfg"
    base = ("global.hires_3d=1\nhires_3d=0\nthreaded_3d=0\nsystem.threaded_3d=1\n"
            "global.microphone_sensitivity=2\nsystem.shader=other\nnds.shader=lcd\n"
            "nds.follow_3d_renderer=1\n"
            f'nds["{game.name}"].follow_3d_renderer=0\n')
    settings.write_text(base)
    header = """
set_kill() { :; }
J_CONF=$LAB/system.cfg
"""
    if sys.platform == "darwin":
        # BSD utilities on the host. The provider check runs Linux as well.
        header += """
ln() { [[ $1 == -sT ]] || exit 3; command ln -s "$2" "$3"; }
mv() { if [[ $1 == -nT ]]; then shift; set -- -n "$@"; fi; command mv "$@"; }
sed() { [[ $1 == -i ]] || exit 3; shift; command sed -i '' "$@"; }
"""
    script = starter.read_text()
    script = script.replace("/storage/", f"{root}/storage/").replace("/usr/config/", f"{root}/defaults/")
    script = script.replace("/usr/bin/gptokeyb", f"{root}/mapper").replace("/usr/lib/libdrastouch.so", "")
    script = script.replace("/run/bird/player", f"{root}/player")
    ran = root / "ran"
    env = dict(LAB=str(root), PATH=os.environ["PATH"])

    def launch(ok=True, before=""):
        ran.unlink(missing_ok=True)
        executable(root / "start", script.replace(". /etc/profile", header + before))
        result = subprocess.run(["bash", root / "start", game],
                                cwd=root, env=env,
                                capture_output=True, timeout=8)
        assert result.returncode == (17 if ok else 1), (result.returncode, result.stderr)
        assert ran.exists() == ok and (not ok or ran.read_text() == str(game))
        return result.stderr

    # The native owner supplies the settings path, so the starter must not read
    # the profile again. Everything else is the same.
    def native():
        ran.unlink(missing_ok=True)
        executable(root / "start", script.replace(". /etc/profile", "exit 9").replace(
            "\nprofile=", header.replace("J_CONF=", "unused=") + "profile=", 1))
        result = subprocess.run(["bash", root / "start", game], cwd=root, capture_output=True,
                                env=env | {"J_CONF": str(settings)}, timeout=8)
        assert result.returncode == 17 and ran.read_text() == str(game), result.stderr

    # Failed first copy must not leave a partial profile.
    launch(False, 'cp() { return 1; }')
    assert not profile.exists() and not list(profile.parent.glob("drastic.*"))
    launch()
    old = profile / "drastic"
    assert not old.exists() and not old.is_symlink()
    for name in ("game_database.xml", "drastic_logo_0.raw", "system/drastic_bios_arm9.bin"):
        copied = profile / name
        assert not copied.is_symlink() and copied.read_text() == "theirs " + name
    assert not (profile / "usrcheat.dat").exists()
    theirs_before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in own.rglob("*") if p.is_file()}
    (profile / "game_database.xml").write_text("changed here")
    old.write_text("prior executable")
    launch()
    assert (profile / "game_database.xml").read_text() == "changed here"
    # Power cut right after the copy: an empty file is copied again.
    for name in ("game_database.xml", "system/drastic_bios_arm7.bin"):
        (profile / name).write_bytes(b"")
    launch()
    for name in ("game_database.xml", "system/drastic_bios_arm7.bin"):
        assert (profile / name).read_text() == "theirs " + name
    assert old.read_text() == "prior executable"
    old.unlink()
    launch()
    assert theirs_before == {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in own.rglob("*") if p.is_file()}
    backup, slots = profile / "backup", profile / "savestates"
    assert backup.samefile(roms / "NDS") and slots.samefile(roms / "savestates/nds")
    cfg = profile / "config/drastic.cfg"
    first = ("hires_3d = 0\nthreaded_3d = 1\nfix_main_2d_screen = 0\n"
             "backup_in_savestates = 1\nfirmware.language = 1\n")
    assert cfg.read_text() == first
    expected = {path: path.lstat().st_ino for path in (backup, slots, cfg)}
    launch(before='sed() { exit 3; }')
    native()
    assert all(path.lstat().st_ino == ino for path, ino in expected.items())

    cfg.rename(cfg.with_suffix(".linked"))
    cfg.symlink_to("drastic.linked")
    settings.write_text(base + f'nds["{game.name}"].hires_3d=1\nnds.threaded_3d=0\n')
    launch(False, 'sed() { return 1; }')
    assert cfg.is_symlink() and cfg.read_text() == first
    launch()
    assert cfg.is_symlink() and cfg.read_text() == first.replace(
        "hires_3d = 0", "hires_3d = 1").replace("threaded_3d = 1", "threaded_3d = 0")
    settings.write_text(base + f'nds["{game.name}"].shader=\n')
    launch()
    assert cfg.is_symlink() and cfg.read_text() == first
    # Without a line in system.cfg the settings are the player's: whatever
    # DraStic's own menu left there stays.
    settings.unlink()
    quiet = "nds.shader=lcd\nnds.microphone_sensitivity=2\n"
    marker = profile / "own-3d-settings"
    assert marker.exists()
    for text in (None, quiet):
        if text:
            settings.write_text(text)
        for hires, threaded, follow in ((0, 0, 0), (0, 1, 1), (1, 0, 0), (1, 1, 1)):
            theirs = (f"hires_3d = {hires}\nthreaded_3d = {threaded}\n"
                      f"fix_main_2d_screen = {follow}\nbackup_in_savestates = 1\nfirmware.language = 1\n")
            cfg.write_text(theirs)
            launch(before='sed() { exit 3; }')
            assert cfg.read_text() == theirs
    # DraStic comes with ones. They go to 0 once: a card from before has zeros
    # already, unless no DS game was started on it.
    def shape(hires, threaded):
        return (f"hires_3d = {hires}\nthreaded_3d = {threaded}\nfix_main_2d_screen = 0\n"
                "backup_in_savestates = 1\nfirmware.language = 1\n")
    for before in (shape(0, 0), shape(1, 1), shape(0, 1)):
        marker.unlink()
        cfg.write_text(before)
        # A failure starts the game with the settings as they are, and tries again.
        assert b"the next start tries again" in launch(before='sed() { return 1; }')
        assert not marker.exists() and cfg.read_text() == before
        marker.symlink_to("missing/own-3d-settings")
        launch()
        assert not marker.exists() and cfg.read_text() == shape(0, 0)
        marker.unlink()
        cfg.write_text(before)
        launch()
        assert marker.exists() and cfg.read_text() == shape(0, 0)
        # From here on it is the player's, whatever they pick.
        for theirs in (shape(0, 0), shape(1, 1), shape(1, 0)):
            cfg.write_text(theirs)
            assert not launch()
            assert cfg.read_text() == theirs
    # The same way fast forward, save and load state get a button, unless they have one.
    marker = profile / "own-menu-buttons"
    assert marker.exists()
    def buttons(fast, save, load):
        return shape(0, 0) + "".join(f"controls_{kind}[CONTROL_INDEX_{name}] = {code}\n" for kind, codes in (
            ("a", (65535, 65535, 65535)), ("b", (fast, save, load)))
            for name, code in zip(("FAST_FORWARD", "SAVE_STATE", "LOAD_STATE"), codes))
    for theirs, after in (((65535,) * 3, (1048, 1049, 1050)), ((1030, 65535, 1036), (1030, 1049, 1036))):
        marker.unlink()
        cfg.write_text(buttons(*theirs))
        assert b"the next start tries again" in launch(before='sed() { return 1; }')
        assert not marker.exists() and cfg.read_text() == buttons(*theirs)
        for _ in range(2):
            launch()
            assert marker.exists() and cfg.read_text() == buttons(*after)
    cfg.write_text(buttons(65535, 65535, 65535))        # taken away again in DraStic
    assert not launch()
    assert cfg.read_text() == buttons(65535, 65535, 65535)
    marker = profile / "own-3d-settings"
    # Settings > Games > DS 3D: a change there is written once, and what they
    # pick in DraStic after that stays.
    row = root / "storage/bird-data/Bird/state/ds-3d"
    row.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(shape(0, 1))
    row.write_text("sharper\n")
    assert b"the next start tries again" in launch(before='sed() { return 1; }')
    assert cfg.read_text() == shape(0, 1)
    for _ in range(2):
        assert not launch()
        assert cfg.read_text() == shape(1, 1)
    cfg.write_text(shape(0, 1))
    launch()
    assert cfg.read_text() == shape(0, 1)
    row.unlink()
    cfg.write_text(shape(1, 0))
    for _ in range(2):
        launch()
        assert cfg.read_text() == shape(0, 0)
    cfg.write_text(shape(1, 0))
    launch()
    assert cfg.read_text() == shape(1, 0)
    # A line in system.cfg wins over that too.
    marker.unlink()
    settings.write_text(quiet + "nds.threaded_3d=0\nnds.hires_3d=1\n")
    launch()
    assert cfg.read_text() == shape(1, 0)
    zeros = shape(0, 0)
    # A failure leaves everything as it was.
    settings.write_text(base)
    cfg.write_text(zeros)
    launch(False, 'awk() { return 1; }')
    assert cfg.read_text() == zeros
    launch()
    assert cfg.read_text() == first

    # The menu's language, until the player picks one in DraStic.
    menu = root / "storage/bird-data/Bird/state/language"
    menu.parent.mkdir(parents=True, exist_ok=True)
    for code, before, after in ((None, 0, 0), ("es", 1, 5), ("es", 5, 5), ("fr", 5, 2), ("pt", 2, 1),
                                ("es", 1, 5), (None, 5, 1), ("de", 1, 3), ("de", 0, 0), ("it", 0, 0),
                                ("es", 1, 1), (None, 1, 1)):
        menu.unlink(missing_ok=True)
        if code:
            menu.write_text(code + "\n")
        cfg.write_text(first.replace("language = 1", f"language = {before}"))
        launch()
        assert cfg.read_text() == first.replace("language = 1", f"language = {after}"), (code, before)
        if before == after:
            launch(before='sed() { exit 3; }')
    (profile / "language-from-menu").unlink()
    launch()
    # Padded by the configurator, and switched off for games.
    menu.write_text("es      \n")
    cfg.write_text(first)
    launch()
    assert cfg.read_text() == first.replace("language = 1", "language = 5")
    menu.with_name("game-language").write_text("off\n")
    launch()
    assert cfg.read_text() == first
    menu.with_name("game-language").unlink()
    menu.write_text("        \n")
    launch(before='sed() { exit 3; }')
    assert cfg.read_text() == first

    # A second directory is possible on case-sensitive storage.
    if not (roms / "nds").exists():
        (roms / "nds").mkdir()
        backup.unlink()
        cart = roms / "NDS" / (game.stem + ".dsv")
        cart.write_bytes(b"keep")
        launch(False)
        assert not backup.exists() and cart.read_bytes() == b"keep"
        backup.symlink_to(roms / "nds")
        launch(False)
        assert backup.samefile(roms / "nds") and cart.read_bytes() == b"keep"
        cart.unlink()
        launch()
        (roms / "nds").rmdir()

    for path in (backup, slots):
        path.unlink()
        path.mkdir()
        (path / ".keep").write_bytes(b"personal")
        (path / "other").mkdir()
        (path / "other/title").write_bytes(b"other")
    data = backup / (game.stem + ".dsv")
    state = slots / (game.stem + "_0.dss")
    data.write_bytes(b"cartridge")
    state.write_bytes(b"point")
    saved = {p: p.read_bytes() for d in (backup, slots) for p in d.rglob("*") if p.is_file()}
    launch()
    for dest, source in ((roms / "NDS", data), (roms / "savestates/nds", state)):
        conflict = dest / source.name
        conflict.write_bytes(b"different")
        launch(False)
        assert conflict.read_bytes() == b"different"
        conflict.unlink()
    assert all(p.read_bytes() == blob for p, blob in saved.items())

    backup.rename(profile / "custom")
    backup.symlink_to("custom")
    launch()
    assert os.readlink(backup) == "custom" and data.read_bytes() == b"cartridge"
    slots.rename(profile / "old")
    slots.symlink_to("missing")
    launch(False)
    assert os.readlink(slots) == "missing" and (profile / "old" / state.name).read_bytes() == b"point"
    slots.unlink()
    slots.write_bytes(b"keep")
    launch(False)
    assert slots.read_bytes() == b"keep"
    slots.unlink()
    launch(False, 'ln() { return 1; }')
    assert not slots.exists()
    launch()
    assert slots.is_symlink() and data.read_bytes() == b"cartridge"

    # Someone else plays (docs/PLAYERS.md): the first person's settings, none of
    # their saves, and the same again at the next start.
    def tree():
        return {str(p): (p.lstat().st_ino, p.read_bytes()) for p in (roms / "NDS").rglob("*") if p.is_file()}
    before = tree()
    (root / "player").write_text("2\n")
    launch()
    theirs = root / "storage/.config/bird-players/2/drastic"
    kept = root / "storage/bird-data/Bird/players/2/nds"
    assert (theirs / "config/drastic.cfg").read_text() == cfg.read_text()
    assert (theirs / "backup").samefile(kept) and not any(kept.iterdir())
    assert (theirs / "savestates").samefile(roms / "savestates/nds")
    (kept / f"{game.stem}.dsv").write_bytes(b"theirs")
    (theirs / "config/drastic.cfg").write_text(cfg.read_text() + "own = 1\n")
    launch()
    assert "own = 1" in (theirs / "config/drastic.cfg").read_text() and "own" not in cfg.read_text()
    assert tree() == before and data.read_bytes() == b"cartridge"
    # A profile copied after the first person's 3D settings went to 0 stays as they
    # have them now. One copied before goes to 0 by itself, and only that one.
    settings.write_text(quiet)
    for number, done, mine, copied in (("3", True, shape(1, 1), shape(1, 1)), ("4", False, shape(1, 1), shape(0, 0))):
        if done:
            marker.touch()
        else:
            marker.unlink()
        cfg.write_text(mine)
        (root / "player").write_text(number + "\n")
        launch()
        another = root / f"storage/.config/bird-players/{number}/drastic"
        assert (another / "own-3d-settings").exists() and (another / "config/drastic.cfg").read_text() == copied
        assert cfg.read_text() == mine and marker.exists() == done
    (root / "player").unlink()
    launch()
    assert marker.exists() and cfg.read_text() == shape(0, 0)
    settings.write_text(base)
    launch()
    (root / "player").write_text("2\n")
    for text in ("", "../x\n"):        # never as the first person
        (root / "player").write_text(text)
        launch(False)
    (root / "player").unlink()
    launch()

    # Cancel the foreground group with an unrelated mapper still running.
    (root / "hold").touch()
    pid = root / "pid"
    pid.unlink(missing_ok=True)
    ran.unlink()
    with subprocess.Popen(["sleep", "20"]) as other:
        try:
            with subprocess.Popen(["bash", root / "start", game], cwd=root, env=env,
                                  start_new_session=True, stderr=subprocess.PIPE) as child:
                try:
                    for _ in range(300):
                        if ran.exists() and pid.exists() and pid.stat().st_size:
                            break
                        time.sleep(.01)
                    assert ran.exists() and pid.is_file()
                finally:
                    os.killpg(child.pid, signal.SIGTERM)
                    child.communicate(timeout=4)
                assert child.returncode != 0
            assert other.poll() is None and data.read_bytes() == b"cartridge"
            try:
                os.kill(int(pid.read_text()), 0)
            except ProcessLookupError:
                pass
            else:
                raise AssertionError("mapper outlived the cancelled session")
        finally:
            other.terminate()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    with TemporaryDirectory() as d:
        check(Path(d), Path(sys.argv[1]))
    print("PASS DraStic settings, saves, conflicts, setup failures, cancellation and exit status")
