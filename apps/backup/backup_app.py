#!/usr/bin/env python3
"""Backup: saves and save states on a card in the second slot. No Wi-Fi."""
import sync_screen
from sync_screen import App, Stopped, Trouble, in_background, start  # noqa: F401 (bin/backup* use two)


class Backup(App):
    TITLE = "BACKUP"
    SERVER = "THE CARD"
    ALONE = "TWO GAMES, ONE NAME"
    LEAVE = "STOP BACKING UP"
    NOW, AFTER = "BACK UP NOW", "AFTER EACH GAME"
    AFTER_ASK = "Copy its save when you leave a game, if the card is in? It happens in the background."
    SENT, GOT = "COPIED TO THE CARD", "BROUGHT BACK"
    WORDS = {"send": "Copying", "fetch": "Bringing back"}
    top = None
    private = stopped = False

    # -- the card, in place of Wi-Fi
    def look(self):
        """(place, has a backup) of the partition to use, mounted read-only, or None."""
        import sync_spare as spare
        if not self.private:
            spare.alone()
            self.private = True
        found = []
        for n, device in enumerate(spare.partitions()):
            place = spare.MOUNTS/str(n)
            if spare.mount(device, place):
                found.append((bool(spare.Spare(place).id), spare.shutil.disk_usage(place).total, place))
        found.sort(key=lambda f: f[:2])
        for _, _, place in found[:-1]:
            spare.unmount(place)
        return (found[-1][2], found[-1][0]) if found else None

    def take(self, place):
        import sync_spare as spare
        if not spare.writable(place):
            spare.unmount(place)
            raise Trouble("Nothing can be written on this card. Is its lock switch on?")
        self.top = place
        store = spare.Spare(place)
        store.begin()
        if self.state.get("card") != store.id:
            self.remember(card=store.id)

    def online(self):
        if self.top:
            return
        import sync_spare as spare
        self.screen.show("progress", self.TITLE, "Looking for the card", 0, 0)
        got = self.look()
        if not got:
            raise Trouble("No card found in the second slot. It has to be exFAT or FAT32, as most cards are when you buy them.")
        place, known = got
        if not known and not self.screen.confirm(
                "USE THIS CARD?", "It gets a folder called birdOS. Everything else on it stays as it is.", "USE IT", "NO"):
            spare.unmount(place)
            raise Stopped
        self.take(place)

    def join(self):
        got = self.look()
        if got and got[1]:
            self.take(got[0])
        return bool(self.top)

    def offline(self):
        if self.top:
            import sync_spare as spare
            spare.unmount(self.top)
            self.top = None

    # -- a run
    def records(self):
        return self.home/"cards"/self.state.get("card", "none")

    def sync_of(self, card):
        import sync_spare as spare
        self.backup = spare.Backup(card, spare.Spare(self.top), self.records())
        return self.backup

    def after(self, note):
        import sync_spare as spare
        self.backup.store.close()
        _, left = spare.back_up_states(sync_screen.DATA, self.top, note, self.titles)
        return f"The card is full. {left} save states were not copied. All saves came first." if left else None

    def sync(self, titles=None):
        try:
            return super().sync(titles)
        finally:
            self.offline()

    def report(self, result):
        self.offline()              # it can be pulled out while this is read
        super().report(result)

    def bring(self):
        import sync_spare as spare
        try:
            self.settled()
            self.online()
            names = self.work(lambda note: spare.missing_states(sync_screen.DATA, self.top))
            if not names:
                self.screen.message("SAVE STATES", "Every save state on the card is here too.")
            elif self.screen.confirm("SAVE STATES", f"{len(names)} on the card are not on this handheld, also those you deleted. "
                                     "None here is replaced.", "BRING BACK", "NO"):
                done = self.work(lambda note: spare.bring_states(sync_screen.DATA, self.top, names, note))
                self.screen.message("SAVE STATES", f"{done} brought back.")
        finally:
            self.offline()

    def rows(self):
        rows = super().rows()
        return rows[:3] + [("BRING BACK SAVE STATES", "", self.bring)] + rows[3:]

    def worth(self, card, title):
        """The state changes with every game, and no Wi-Fi has to come on."""
        return True

    # -- setting up
    def sign_in(self):
        """False ends the app: without a card there is nothing else to do."""
        if self.stopped:
            return False
        try:
            self.online()
        except Stopped:
            return False
        except Trouble as trouble:
            self.screen.message(self.TITLE, trouble)
            return False
        self.remember(token=True, last=0, waiting=0)
        return True

    def leave(self):
        if self.screen.confirm(self.LEAVE, "What is on the card stays there, and so does everything here.", "STOP", "NO"):
            self.remember(token=None)
            self.stopped = True
