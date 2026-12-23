#!/usr/bin/env python3
"""Tailscale: sign in by QR code, on or off, and who is there.

Upstream's daemon and command line do the work. The daemon runs while Wi-Fi is
on (bin/tailscale-wifi), or while this app is open when there was none.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from sync_screen import App, Stopped, Trouble, start  # noqa: F401 (bin/tailscale-app uses start)

HERE = Path(os.environ.get("BIRD_APP") or Path(__file__).resolve().parents[1])


class Tailscale(App):
    TITLE = "TAILSCALE"
    SERVER = "YOUR SERVER"
    HINT = "https://headscale.example.org"
    daemon = None

    # -- upstream's program
    def command(self, *words):
        return [str(HERE/"bin/tailscale"), f"--socket={self.home/'socket'}", *words]

    def call(self, *words, timeout=20):
        try:
            got = subprocess.run(self.command(*words), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Trouble("Tailscale didn't answer. Try again.") from None
        if got.returncode:
            raise Trouble("Tailscale couldn't do that. Try again.")
        return got.stdout

    def status(self):
        try:
            return json.loads(self.call("status", "--json"))
        except (Trouble, ValueError):
            return {}

    def connect(self):
        """Wi-Fi and a daemon that answers. Its state, or "" when it is silent."""
        self.online()

        def job(note):
            note("Starting Tailscale")
            end = time.monotonic() + 15
            while time.monotonic() < end:
                # The first answers come before it has read who we are.
                if (state := self.status().get("BackendState", "")) not in ("", "NoState", "Starting"):
                    return state
                time.sleep(0.2)
            return ""
        if not self.status():
            self.daemon = subprocess.Popen([str(HERE/"bin/tailscale-wifi")], stdin=subprocess.DEVNULL,
                                           env={**os.environ, "BIRD_APP": str(HERE)})
        return self.work(job)

    def offline(self):
        if self.daemon:
            self.daemon.terminate()         # it takes its routes and names along
            try:
                self.daemon.wait(3)
            except subprocess.TimeoutExpired:
                self.daemon.kill()
                self.daemon.wait()
            self.daemon = None
        super().offline()

    def switch(self, on):
        """The hook starts the daemon only while this file exists."""
        self.remember(on=on)
        if on:
            (self.home/"on").touch()
        else:
            (self.home/"on").unlink(missing_ok=True)

    # -- signing in
    def join(self, server=None):
        self.connect()
        words = ["up", "--reset", "--hostname=birdos", "--netfilter-mode=off", "--shields-up", "--accept-dns"]
        if server:
            words.append("--login-server=" + server)
        up = subprocess.Popen(self.command(*words), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def link(note):
                note("Asking for a code")
                end = time.monotonic() + 30
                while time.monotonic() < end:
                    now = self.status()
                    if now.get("BackendState") == "Running":
                        return ""
                    if url := now.get("AuthURL"):
                        return url
                    time.sleep(0.3)
                raise Trouble("No answer from Tailscale's server.")
            url = self.work(link)

            def allowed(note):
                end = time.monotonic() + 900
                while time.monotonic() < end:
                    if self.status().get("BackendState") == "Running":
                        return
                    time.sleep(1)
                raise Trouble("Nobody said yes in time. Try again.")
            if url:
                self.work(allowed, "qr", "SIGN IN ON YOUR PHONE", url, "",
                          "Scan this and sign in. This handheld joins your private network. Nobody there can reach into it.")
        finally:
            up.terminate()
            up.wait()
        self.remember(signed=True, routes=False, server=server or "")
        self.switch(True)

    def leave(self):
        if not self.screen.confirm("SIGN OUT", "This handheld leaves your private network. Joining again needs your phone.",
                                   "SIGN OUT", "NO"):
            return
        told = True
        try:
            self.connect()
            self.work(lambda note: self.call("logout"))
        except Trouble:
            told = False
        self.switch(False)
        self.remember(signed=False)
        self.offline()
        shutil.rmtree(self.home/"state", ignore_errors=True)
        if not told:
            self.screen.message("SIGNED OUT", "Tailscale couldn't be told. You can remove birdos from your devices on its website.")

    # -- once in
    def devices(self):
        if self.connect() == "NeedsLogin":
            self.remember(signed=False)
            raise Trouble("This sign-in has run out. Connect again.")
        at = 0
        while True:
            now = self.work(lambda note: self.status())
            peers = sorted((now.get("Peer") or {}).values(), key=lambda p: (not p.get("Online"), p.get("HostName", "").casefold()))
            rows = [((p.get("DNSName") or p.get("HostName", "?")).split(".")[0],
                     (p.get("TailscaleIPs") or ["?"])[0] if p.get("Online") else "OFFLINE") for p in peers]
            if not rows:
                self.screen.message("DEVICES", "Nobody else is there yet. Install Tailscale on your server and sign in with the same account.")
                return
            got = self.screen.list("DEVICES", rows, min(at, len(rows) - 1), "A TRY IT   B BACK")
            if got is None:
                return
            at = got[1]
            if got[0] == "row":
                name, address = rows[at][0], (peers[at].get("TailscaleIPs") or [""])[0]
                self.screen.message(name, self.work(lambda note: self.ping(name, address)))

    def ping(self, name, address):
        try:
            said = self.call("ping", "--c=5", "--timeout=3s", address)
        except Trouble:
            return f"{name} doesn't answer. Is it switched on, with Tailscale running?"
        last = said.strip().splitlines()[-1]
        speed = last.rpartition(" in ")[2].removesuffix("s").removesuffix("m") if " in " in last else "?"
        way = "over a relay, which is slower" if "DERP" in last else "directly"
        return f"{name} answers {way}, in {speed} ms. Use the name {name} or {address} in other apps."

    def routes(self):
        on = not self.state.get("routes")
        if on and not self.screen.confirm(
                "WHOLE HOME NETWORK", "If a device at home shares its network, reach everything there, not only devices with Tailscale. "
                "Turn it off at home, where it takes a detour.", "TURN ON", "NO"):
            return
        self.connect()
        self.work(lambda note: self.call("set", f"--accept-routes={str(on).lower()}"))
        self.remember(routes=on)

    def main(self):
        at = 0
        while True:
            try:
                if not self.state.get("signed"):
                    got = self.screen.list(self.TITLE, [("CONNECT", ""), ("USE MY OWN HEADSCALE", "")], 0)
                    if got is None:
                        return
                    server = self.address() if got[1] else None
                    if got[0] == "row" and (server or not got[1]):
                        self.state["origin"] = server or ""
                        self.join(server)
                    continue
                on = self.state.get("on")
                rows = [("DEVICES", "", self.devices),
                        ("ON WITH WI-FI", "ON" if on else "OFF", lambda: self.switch(not on)),
                        ("WHOLE HOME NETWORK", "ON" if self.state.get("routes") else "OFF", self.routes),
                        ("SIGN OUT", "", self.leave)]
                got = self.screen.list(self.TITLE, [r[:2] for r in rows], at)
                if got is None:
                    return
                if got[0] == "row":
                    at = got[1]
                    rows[at][2]()
            except Stopped:
                pass
            except Trouble as trouble:
                self.screen.message(self.TITLE, trouble)
