#!/usr/bin/env python3
"""Backup: saves and save states on a card in the second slot. No Wi-Fi."""
import sync_screen
from sync_screen import App, Stopped, Trouble, in_background, start  # noqa: F401 (bin/backup* use two)


def unread(names):
    first = names[0].split("/")[-1]
    return f"One save state can't be read and was left: {first}." if len(names) == 1 else \
        f"{len(names)} save states can't be read and were left, such as {first}."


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

    # -- everybody who shares the handheld, each in a folder of their own
    def people(self):
        import sync_people
        from sync_spare import write_on_card
        return sync_people.people(sync_screen.DATA, write_on_card)

    # -- a run
    def records(self, person=None):
        import sync_spare as spare
        card = self.state.get("card")
        place = self.home/"cards"/(card if isinstance(card, str) and spare.ID.fullmatch(card) else "none")
        return place/"players"/person.key if person and person.folder else place

    def before(self, note):
        self.backups = []

    def sync_of(self, card):
        import sync_people
        import sync_spare as spare
        if card.person and card.person.folder:
            sync_people.note_person(self.top/"birdOS/players", card.person, spare.write_on_card)
        self.backups.append(spare.Backup(card, spare.Spare(self.top, card.person), self.records(card.person)))
        return self.backups[-1]

    def after(self, note):
        """Everyone's states, after everyone's saves."""
        import sync_people
        import sync_spare as spare
        for backup in self.backups:
            backup.store.close()
        bad = []
        left = sum(spare.back_up_states(sync_screen.DATA, self.top, note, self.titles, b.card.person, bad)[1]
                   for b in self.backups)
        if left:
            return f"The card is full. {left} save states were not copied. All saves came first."
        if bad:
            return unread(bad)
        if self.titles is None and not self.state.get("last"):
            others = sync_people.strangers(self.top/"birdOS/players", self.people())
            if others:
                return ", ".join(p.name for p, _ in others[:3]) + (" and others" if others[3:] else "") + \
                    " can be restored from this card too. Pick RESTORE PROFILE."
        return None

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
            missing = self.work(lambda note: [(p, spare.missing_states(sync_screen.DATA, self.top, p)) for p in self.people()])
            count = sum(len(names) for _, names in missing)
            if not count:
                self.screen.message("SAVE STATES", "Every save state on the card is here too.")
            elif self.screen.confirm("RESTORE SAVE STATES?", f"{count} on the card are not on this handheld, also those you deleted. "
                                     "None here is replaced.", "RESTORE STATES", "CANCEL"):
                def job(note):
                    bad = []
                    return sum(spare.bring_states(sync_screen.DATA, self.top, names, note, p, bad)
                               for p, names in missing), bad
                done, bad = self.work(job)
                self.screen.message("SAVE STATES", f"{done} brought back." + (" " + unread(bad) if bad else ""))
        finally:
            self.offline()

    def bring_person(self):
        """Somebody from another birdOS card, with their saves and states."""
        import sync_people
        import sync_spare as spare
        data = sync_screen.DATA
        try:
            self.settled()
            self.online()
            others = self.work(lambda note: sync_people.strangers(self.top/"birdOS/players", self.people()))
            if not others:
                self.screen.message("PROFILES", "Everyone on this card is on this handheld too.")
                return
            got = self.screen.list("SELECT PROFILE TO RESTORE", [(p.name, sync_screen.day(when)) for p, when in others], 0,
                                   "A SELECT   B BACK")
            if not got or got[0] != "row":
                return
            person = others[got[1]][0]
            if why := sync_people.room_for(data, person):
                raise Trouble(why)
            if not self.screen.confirm(person.name, "They get a place of their own on this handheld, with their saves and "
                                       "save states. Nobody else's change.", "RESTORE PROFILE", "CANCEL"):
                return

            def job(note):
                self.before(note)
                here = sync_people.bring(data, person, spare.write_on_card)
                result = self.sync_of(self.card(here)).run(None, lambda action, n=0, all=0, name="":
                                                           note("Bringing back saves", max(0, n - 1), all))
                self.backups[0].store.close()
                names = spare.missing_states(data, self.top, here)
                bad = []
                return (len(result.fetched), spare.bring_states(data, self.top, names, note, here, bad),
                        len(result.failed) + len(result.asked) + len(bad))
            try:
                saves, states, left = self.work(job)
            except Stopped:
                self.work(self.finish)
                raise
            self.screen.message(person.name, f"{saves} saves and {states} save states are here."
                                + (f" {left} need a look: pick BACK UP NOW." if left else ""))
        finally:
            self.offline()

    def rows(self):
        rows = super().rows()
        return rows[:3] + [("RESTORE SAVE STATES", "", self.bring), ("RESTORE PROFILE", "", self.bring_person)] + rows[3:]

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
