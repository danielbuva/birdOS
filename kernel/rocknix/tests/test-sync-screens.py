#!/usr/bin/env python3
"""The RomM app's screens (apps/romm, tools/apps/sync/sync_screen.py), with a
script in place of a person and made-up games on a made-up server."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest

from host_words import run_words

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location("engine_tests", HERE/"test-sync-engine.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
sys.path.insert(0, str(ROOT/"apps/romm"))
import romm_app  # noqa: E402
import sync_screen as S  # noqa: E402

PHONE = """#!/bin/sh
case $1 in
online) echo x >>"$HOME/wifi"; [ ! -e "$HOME/no-wifi" ] || exit 78; echo "ready 10.0.0.2 locked"; cat >/dev/null ;;
ask) grep -q "^text.address.Address of ROMM" "$2" && printf "address\\t%s\\n" "$LAB" ;;
esac
"""


class Person(S.Screen):
    """Answers each question from a list. A tuple is (what is asked, answer)."""

    def __init__(self, case, *answers):
        self.answers, self.pages = list(answers), []
        self.out, self.typed = os.pipe()
        case.addCleanup(os.close, self.out)
        case.addCleanup(os.close, self.typed)
        self.waiting = b""
        self.process = self

    @property
    def stdout(self):
        return self

    def fileno(self):
        return self.out

    def open(self):
        pass

    def close(self):
        pass

    def show(self, *fields):
        self.pages.append(fields)
        if self.answers and self.answers[0][0] in map(str, fields):
            answer = self.answers.pop(0)[1]
            if callable(answer):
                answer = answer()
            if answer:
                os.write(self.typed, answer.encode() + b"\n")
            return
        if fields[0] in ("progress", "qr"):
            return
        raise AssertionError(f"nobody answers {fields}; left: {self.answers}")


def row(n):
    return f"row\t{n}"


class Screens(T.Server):
    # The engine's own tests have run in their file.
    locals().update({n: None for n in dir(T.Server) if n.startswith("test_")})

    def setUp(self):
        super().setUp()
        self.home = self.one.home
        (self.one.data/"Bird/state/saves-p2").touch()
        bin_ = self.one.data.parent/"bin"
        bin_.mkdir(exist_ok=True)
        (bin_/"bird-phone").write_text(PHONE)
        (bin_/"bird-phone").chmod(0o755)
        old = os.environ["HOME"]
        self.addCleanup(lambda: os.environ.update(HOME=old))
        os.environ["HOME"] = str(self.home)
        S.PHONE = str(bin_/"bird-phone")
        S.DATA, S.RUN = self.one.data, self.one.run
        S.ROUTES = (ROOT/"kernel/rocknix/stock-root/run-content.sh",)
        S.SHARED = self.top/"shared"

    def person(self, *answers, signed_in=True, **state):
        if signed_in:
            engine_state = {"origin": self.lab.address, "token": "secret", "device": "one", "after": True, **state}
            T.engine.write_state(self.home/"sign-in.json", engine_state)
        who = Person(self, *answers)
        app = romm_app.Romm(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        return who

    def state(self):
        return json.loads((self.home/"sign-in.json").read_text())

    def test_releasing_wifi(self):
        who = Person(self)
        app = S.App(who, self.home)
        self.addCleanup(app.offline)
        (self.home/"no-wifi").touch()
        with self.assertRaises(S.Trouble):
            app.online()
        failed = app.wifi
        (self.home/"no-wifi").unlink()
        for _ in range(3):
            app.online()
            self.assertTrue(failed.stdin.closed and failed.stdout.closed)
            phone = app.wifi
            app.online()
            self.assertIs(app.wifi, phone)
            app.offline()
            self.assertIsNone(app.wifi)
            self.assertTrue(phone.stdin.closed and phone.stdout.closed)
            self.assertEqual(phone.returncode, 0)

    def test_leaving_screen(self):
        program = self.home/"ask"
        program.write_text("#!/bin/sh\nexec cat >/dev/null\n")
        program.chmod(0o700)
        screens = []

        class Leave(S.App):
            def main(self):
                screens.append(self.screen)
                self.online()
                raise S.Left

        self.assertEqual(S.start(Leave, program), 0)
        screen, = screens
        self.addCleanup(screen.close)
        self.assertTrue(screen.process.stdin.closed and screen.process.stdout.closed)
        self.assertEqual(screen.process.returncode, 0)

    def test_cancel_join(self):
        # A keeper can still be shutting down. The helper is waiting for the lock
        # and cannot yet see the closed pipe.
        Path(S.PHONE).write_text("#!/bin/sh\nexec sleep 5\n")
        who = Person(self, ("Joining Wi-Fi", "back"))
        app = S.App(who, self.home)
        released = []

        def release():
            released.append(app.wifi)
            S.App.offline(app)

        app.offline = release
        with self.assertRaises(S.Stopped):
            app.online()
        phone, = released
        self.assertTrue(phone.stdin.closed and phone.stdout.closed)
        self.assertIsNotNone(phone.returncode)
        self.assertNotEqual(phone.returncode, 0)

    def wifi(self):
        try:
            return len((self.home/"wifi").read_text()) // 2
        except FileNotFoundError:
            return 0

    def test_first_time(self):
        self.put(self.one, T.GAME, T.save(1))
        self.lab.add(3, T.save(2), "phone", core="gambatte")

        os.environ["LAB"] = self.lab.address

        def allow():
            self.lab.allowed = True
        who = self.person(("CONNECT TO ROMM", row(0)), ("ADDRESS OF ROMM", "back"), ("CONNECT TO ROMM", row(1)),
                          ("ABCD-2345", allow), ("AFTER A GAME", "yes"), ("DONE", "back"), ("SYNC NOW", "back"),
                          signed_in=False)
        self.assertIn(("SENT", "1", "RECEIVED", "1"), [tuple(map(str, p[4:8])) for p in who.pages])
        self.assertEqual(self.path(self.one, T.CLOCKED).read_bytes(), T.save(2))
        state = self.state()
        self.assertTrue(state["after"] and (self.home/"auto").exists())
        self.assertEqual((self.home/"sign-in.json").stat().st_mode & 0o777, 0o600)
        self.assertNotIn("secret", str(who.pages))

    def both(self):
        self.put(self.one, T.GAME, T.save(1))
        self.put(self.one, T.OTHER, T.save(2))
        self.lab.add(1, T.save(3), "phone")
        self.lab.add(2, T.save(4), "phone")

    def test_the_person_chooses(self):
        self.both()
        who = self.person(("SYNC NOW", row(0)), ("WHICH SAVE IS RIGHT?", row(0)), ("THIS HANDHELD", row(1)),
                          ("WHICH SAVE IS RIGHT?", row(0)), ("THIS HANDHELD", row(0)), ("DONE", "back"), ("SYNC NOW", "back"))
        now = [self.path(self.one, t).read_bytes() for t in (T.GAME, T.OTHER)]
        there = [self.lab.bytes[max(s["id"] for s in self.lab.saves if s["rom_id"] == n)] for n in (1, 2)]
        self.assertEqual(now, there)
        self.assertEqual({T.save(1), T.save(2), T.save(3), T.save(4)} - set(now), set(self.kept(self.one)))
        self.assertEqual(self.state()["waiting"], 0)
        self.assertFalse([p for p in who.pages if "NOT DONE" in p])

    def test_later_changes_nothing(self):
        self.both()
        before = len(self.lab.saves)
        self.person(("SYNC NOW", row(0)), ("WHICH SAVE IS RIGHT?", row(1)), ("THIS HANDHELD", "back"),
                    ("WHICH SAVE IS RIGHT?", "back"), ("DONE", "back"), ("SYNC NOW", "back"))
        self.assertEqual(self.path(self.one, T.GAME).read_bytes(), T.save(1))
        self.assertEqual(len(self.lab.saves), before)
        self.assertEqual(self.state()["waiting"], 2)

    def test_same_for_all(self):
        self.both()
        self.person(("SYNC NOW", row(0)), ("WHICH SAVE IS RIGHT?", "x\t0"), ("ALL 2 GAMES", row(1)), ("DONE", "back"),
                    ("SYNC NOW", "back"))
        self.assertEqual(self.path(self.one, T.GAME).read_bytes(), T.save(3))
        self.assertEqual(self.path(self.one, T.OTHER).read_bytes(), T.save(4))

    def test_troubles_are_words(self):
        for name, prepare, words in (
                ("no Wi-Fi", lambda: (self.home/"no-wifi").touch(), "No Wi-Fi network is saved"),
                ("server away", lambda: setattr(self.lab, "drop", "."), "No answer from the server"),
                ("older saves", lambda: (self.one.data/"Bird/state/saves-p2").unlink(), "still bringing over saves")):
            with self.subTest(name):
                prepare()
                who = self.person(("SYNC NOW", row(0)), ("message", "ok"), ("SYNC NOW", "back"))
                said = next(p for p in who.pages if p[0] == "message")
                self.assertIn(words, str(said[2]))
                self.assertNotIn(self.lab.address, str(who.pages))
                (self.home/"no-wifi").unlink(missing_ok=True)
                self.lab.drop = None

    def test_stop_and_a_game_still_writing(self):
        job = self.one.run/"unsaved-1"
        job.mkdir()
        (job/"job").touch()
        self.person(("SYNC NOW", row(0)), ("Waiting for the last save", "back"), ("SYNC NOW", "back"))
        self.assertEqual(self.lab.calls, [])

    def test_get_a_game(self):
        number = self.lab.add_game(1, "New One.gba", {"New One.gba": T.save(5, 90000)})
        self.lab.add(number, T.save(6), "phone")
        os.environ["BIRD_CHANGED"] = str(self.home/"changed")
        self.addCleanup(os.environ.pop, "BIRD_CHANGED")
        who = self.person(("SYNC NOW", row(1)), ("GET GAMES", row(1)), ("Game Boy Advance", row(0)), ("Game Boy Advance", "back"),
                          ("GET GAMES", "back"), ("SYNC NOW", "back"))
        self.assertIn("HERE", [p for p in who.pages if "New One" in p][-1])
        self.assertTrue((self.home/"changed").exists())
        self.assertEqual((self.one.data/"ROMS/GBA/New One.gba").read_bytes(), T.save(5, 90000))
        self.assertEqual(self.path(self.one, "GBA/New One.gba").read_bytes(), T.save(6))

    def test_says_what_was_set_aside(self):
        """Found by a run without a screen, said once by the next app that has one."""
        self.put(self.one, T.GAME, T.save(1))
        (self.one.stage/"0-old").mkdir(parents=True)
        (self.one.stage/"0-old/DATA.BIN").write_bytes(b"hers")
        self.after("/storage/roms/" + T.GAME)
        kept, = (self.one.kept/"unfinished").glob("*/0-old/DATA.BIN")
        self.assertEqual(kept.read_bytes(), b"hers")
        who = self.person(("A SAVE WAS NOT FINISHED", "back"), ("SYNC NOW", "back"))
        self.assertIn(kept.parents[2].relative_to(self.one.data).as_posix() + ".", str(who.pages[0]))
        self.person(("SYNC NOW", "back"))

    def after(self, title, **state):
        T.engine.write_state(self.home/"sign-in.json", {
            "origin": self.lab.address, "token": "secret", "device": "one", "after": True, **state})
        before = self.wifi()
        self.assertEqual(S.in_background(romm_app.Romm, title), 0)
        return self.wifi() - before

    def test_after_a_game(self):
        address = "/storage/roms/" + T.GAME
        self.assertEqual(self.after(address), 0)            # no save, no Wi-Fi
        self.put(self.one, T.GAME, T.save(1))
        self.assertEqual(self.after(address, after=False), 0)
        self.assertEqual(self.after("app:romm"), 0)
        self.assertEqual(self.lab.saves, [])
        self.assertEqual(self.after(address), 1)
        self.assertEqual(len(self.lab.saves), 1)
        self.assertEqual(self.after(address), 0)            # not played on
        self.lab.add(1, T.save(2), "phone")
        self.put(self.one, T.GAME, T.save(3))
        self.assertEqual(self.after(address), 1)
        self.assertEqual(self.path(self.one, T.GAME).read_bytes(), T.save(3))
        self.assertEqual(self.state()["waiting"], 1)        # the app's first row says so
        self.lab.add(2, T.save(4), "phone")
        self.assertEqual(self.after(None), 1)               # Wi-Fi came on for something else
        self.assertEqual(self.path(self.one, T.OTHER).read_bytes(), T.save(4))
        self.assertEqual(self.path(self.one, T.GAME).read_bytes(), T.save(3))


class NetworkWords(unittest.TestCase):
    def test_network_words(self):
        status = run_words("tools/apps/sync/online-words-test.py")
        if status == 77:
            self.skipTest("native foreground message requires Linux and a C compiler")
        self.assertEqual(status, 0)


if __name__ == "__main__":
    unittest.main()
