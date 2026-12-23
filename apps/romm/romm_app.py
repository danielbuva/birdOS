#!/usr/bin/env python3
"""RomM: sign in to a person's own server, keep saves in step, fetch games."""
import os
from pathlib import Path
import time

from sync_screen import App, Trouble, handheld, in_background, start  # noqa: F401 (bin/romm* use two)

LETTERS_FROM = 300              # a longer list opens by first letter


def size_of(count):
    if count >= 1 << 30:
        return f"{count / (1 << 30):.1f} GB"
    return f"{round(count / (1 << 20))} MB" if count >= 1 << 20 else f"{max(1, count >> 10)} KB"


class Romm(App):
    TITLE = "ROMM"
    SERVER = "ROMM"

    def store(self):
        import sync_romm
        return sync_romm.Romm(self.state["origin"], self.state["token"], self.state["device"], self.home)

    # -- signing in
    def address(self):
        old = self.state.get("origin", "")
        while True:
            pick = self.screen.list("CONNECT TO ROMM", [("TYPE THE ADDRESS HERE", ""), ("TYPE IT ON YOUR PHONE", "")])
            if pick is None:
                return None
            if pick[0] != "row":
                continue
            if pick[1] == 0:
                typed = self.screen.text("ADDRESS OF YOUR ROMM", "192.168.1.20:8080", old)
            else:
                typed = (self.on_phone("ROMM", ("text", "address", "Address of your RomM", old)) or {}).get("address")
            if typed and typed.strip():
                return typed

    def sign_in(self):
        typed = self.address()
        if typed is None:
            return False
        self.online()

        def look(note):
            import sync_romm
            note("Looking for RomM")
            origin, version = sync_romm.find_server(typed)
            return origin, version, sync_romm.exposed(origin)
        origin, version, exposed = self.work(look)
        if exposed and not self.screen.confirm(
                "NOT ENCRYPTED", "This address is on the internet and has no https. Others on the way could read your sign-in.",
                "CONNECT ANYWAY", "BACK"):
            return self.sign_in()
        name = handheld(self.home)
        got = self.approve(origin, name) if version >= (5, 0) else self.pair(origin, name)
        if got is None:
            return self.sign_in()
        self.remember(origin=origin, last=0, waiting=0, **got)
        return True

    def approve(self, origin, name):
        def begin(note):
            import sync_romm
            note("Asking for a code")
            sign = sync_romm.SignIn(origin, name)
            sign.web.close()
            return sign
        sign = self.work(begin)

        def until(note):
            from sync_romm import Offline, ServerError
            end = time.monotonic() + sign.ends
            while time.monotonic() < end:
                time.sleep(sign.wait)
                try:
                    if got := sign.poll():
                        return got
                except Offline:
                    pass                # a phone and a server may both nap
                except ServerError as error:
                    if error.status >= 500:
                        continue
                    raise Trouble("RomM said no to this handheld." if error.detail == "access_denied" else
                                  "That code is no longer valid. Try again.") from None
            raise Trouble("Nobody said yes in time. Try again.")
        return self.work(until, "qr", "SAY YES ON YOUR PHONE", sign.link, sign.code,
                         "Scan this, sign in to RomM and allow this handheld. No password is typed or kept here.")

    def pair(self, origin, name):
        code = self.screen.text("PAIRING CODE", "Make one on your RomM: Client API tokens")
        if not code:
            return None

        def job(note):
            import sync_romm
            return sync_romm.pair(origin, code, name)
        return self.work(job)

    def leave(self):
        if not self.screen.confirm("SIGN OUT", "Your saves and games stay here and on RomM. Only this sign-in ends.",
                                   "SIGN OUT", "NO"):
            return
        store = self.store()
        self.online()
        there = self.work(lambda note: store.sign_out())
        self.remember(token=None, device=None)
        if not there:
            self.screen.message("SIGNED OUT", "RomM couldn't be told. You can remove birdOS from its list of devices there.")

    # -- games
    def rows(self):
        rows = super().rows()
        return rows[:1] + [("GET GAMES", "", self.systems)] + rows[1:]

    def systems(self):
        self.online()
        shelves = self.work(lambda note: self.store().shelves(self.card()))
        if not shelves:
            raise Trouble("RomM has no games for a system that birdOS plays.")
        at = 0
        while got := self.screen.list("GET GAMES", [(name, count) for _, name, _, count in shelves], at, "A OPEN   B BACK"):
            at = got[1]
            platform, name, folder, _ = shelves[at]
            self.shelf(platform, name, folder)

    def shelf(self, platform, name, folder):
        games = self.work(lambda note: self.store().games(self.card(), platform))
        first = lambda g: g[1][:1].upper() if g[1][:1].isalpha() else "0-9"
        if len(games) <= LETTERS_FROM:
            return self.pick(name, games, folder)
        at = 0
        while True:
            letters = {}
            for game in games:
                letters.setdefault(first(game), []).append(game)
            order = sorted(letters)
            got = self.screen.list(name, [(c, len(letters[c])) for c in order], at, "A OPEN   Y FIND   B BACK")
            if got is None:
                return
            at = got[1]
            if got[0] == "y":
                word = self.screen.text("FIND", "Part of the name")
                found = [g for g in games if word and word.casefold() in g[1].casefold()]
                if found:
                    self.pick(f"{name}: {word}", found[:LETTERS_FROM * 3], folder)
                elif word:
                    self.screen.message("FIND", f"Nothing with \"{word}\" on this shelf.")
            elif got[0] == "row":
                self.pick(f"{name}: {order[at]}", letters[order[at]][:LETTERS_FROM * 3], folder)

    def pick(self, title, games, folder):
        at = 0
        while got := self.screen.list(title, [(g[1], "HERE" if g[3] else size_of(g[2])) for g in games], at,
                                      "A GET IT   B BACK"):
            at = got[1]
            number, name, size, here = games[at]
            if got[0] != "row" or here:
                continue
            self.online()

            def job(note):
                card, store = self.card(), self.store()
                title = store.download(card, number, folder, note)
                if changed := os.environ.get("BIRD_CHANGED"):
                    Path(changed).touch()       # the menu reads its lists again
                note("Getting its save", 1, 1)
                try:            # the game counts, its save comes with the next sync too
                    from sync_engine import Sync
                    Sync(card, store, self.home).run([title])
                except (OSError, ValueError):
                    pass
                return title
            try:
                games[at] = (number, name, size, self.work(job, title=name))
            except Trouble as trouble:
                self.screen.message(name, trouble)
