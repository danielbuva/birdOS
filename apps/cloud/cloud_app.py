#!/usr/bin/env python3
"""Own cloud: saves in a folder on a person's Nextcloud, NAS or WebDAV server."""
from sync_screen import App, in_background, start  # noqa: F401 (bin/cloud* use two)


class Cloud(App):
    TITLE = "OWN CLOUD"
    SERVER = "YOUR CLOUD"
    ALONE = "TWO GAMES, ONE NAME"
    HINT = "cloud.example.org"

    def server(self):
        return self.state.get("token") and self.state["base"]

    def store(self):
        import sync_dav
        return sync_dav.Dav(self.state["base"], self.state["user"], self.state["token"], self.home)

    def sign_in(self):
        import sync_dav
        typed = self.address()
        if typed is None:
            return False
        self.online()

        def look(note):
            note("Looking for your cloud")
            origin, kind = sync_dav.find(typed)
            return origin, kind, sync_dav.exposed(origin)
        origin, kind, exposed = self.work(look)
        if not self.safe_enough(exposed):
            return self.sign_in()
        if kind == "nextcloud":
            got = self.by_phone(lambda: sync_dav.SignIn(origin), lambda sign: sign.link, lambda sign: "",
                                "Scan this and allow the handheld. It gets a password of its own, which you can take back there.")
        else:
            words = self.typed(None, ("user", "Name", self.state.get("user", ""), "text"), ("password", "Password", "", "secret"))
            if not words:
                return self.sign_in()
            self.online()
            got = self.work(lambda note: sync_dav.check(origin, words["user"], words["password"]))
        self.remember(origin=typed, last=0, waiting=0, **got)
        return True

    def leave(self):
        if not self.screen.confirm("SIGN OUT", "Your saves stay here and on your cloud. Only this sign-in ends.", "SIGN OUT", "NO"):
            return
        store = self.store()
        self.online()
        there = self.work(lambda note: store.sign_out())
        self.remember(token=None)
        if not there:
            self.screen.message("SIGNED OUT", "Your cloud couldn't be told. You can remove this handheld from its list of devices there.")
