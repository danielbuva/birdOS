# Saves and games in step with a server

One set of rules, several ways to connect. Each way is an app of its own, added in the configurator or
the store, with a row under **Manage > Content > Saves**. Nothing runs unless a person opens it, or asked
for a sync after each game.

State, 2026-12-23: **RomM is written, for no build and on no handheld.** It ran against a real RomM 5.5.2 with
made-up games. **Own cloud is written too**, and ran against a real Nextcloud 35 and Apache 2.4. Older versions, NAS boxes and
https with a real certificate were not tried.
Both need base pieces that wait for build 16: app rows, `bird-phone` and the hooks.

| Way | For | State |
| --- | --- | --- |
| [RomM](#romm) | Saves and the game library on your own RomM server | Written |
| [Own cloud](#own-cloud) | Saves on your own Nextcloud, NAS or other WebDAV server | Written |
| [Tailscale](#tailscale) | Reaching a home server from outside | Written. Upstream 1.106.8 without a patch, and our screens |
| Syncthing | Your own devices, without a server | Planned. The same |

Google Drive, Dropbox and OneDrive would need dani to register birdOS with each of them. Not planned.

## The rules

[sync_engine.py](../tools/apps/sync/sync_engine.py) is the only place that decides. A way to connect lists,
fetches and sends.

- **Three facts decide**: the save here, the save there, and the one both last agreed on, each as an MD5.
  Never a clock, because a handheld's clock can be wrong. Dates are only shown.
- Only one side changed: the other side gets it. Both changed: the person picks, with date and device. Nothing
  is replaced until then.
- **Nothing is deleted, on either side.** A save removed on one side stays on the other.
- **A replaced save is kept** in `Bird/sync/kept/`, 20 for each game, and comes back with "Older saves".
- An empty save (all 00 or FF) counts as none, so a game opened once can't wipe real progress.
- A save written by another emulator is always asked about first.
- A power cut at any step leaves the old save or the new one. The new file is complete under another name
  and a note on ext4 says what goes where, before the first rename. The next run ends what was begun.
- Never beside a running game, and not before its save is on the card.

What syncs: the battery save of every RetroArch system (`.srm`, `.flash`, `.eep`, `.eeprom`), with its clock.
**Not yet:** save states (another build or emulator may not read them), DS, PSP, Dreamcast memory cards and ports.

## When it runs

By hand, and after a game if the person said yes. The hook first compares the save with the last agreed one, so a game
without new progress never turns Wi-Fi on. If both sides changed, the row says "1 TO CHOOSE" and nothing interrupts.

With the same yes, all saves are compared when Wi-Fi comes on for something else, such as the store or the radio.
Before going on with a game from another device, sync by hand. Forgetting it loses nothing, it only leads to the question.

## RomM

- **Signing in:** type the address, scan a QR code, say yes on the phone (RomM 5). No password on the handheld. Older
  servers use a pairing code made on their website. The token lies in the app's private folder, mode 0600.
- A redirect is never followed, so the token only reaches the address the person typed. An address on the internet
  without https is asked about. A certificate must be valid. One made at home is refused for now.
- **Saves** go to the slot `autosave`, as in [Grout](https://github.com/rommapp/grout) (MIT), so other
  handhelds with it see the same ones. Slots a person named are left alone. The clock goes to a slot of its own, `birdos-clock`.
- **Games** match by file name. A game that RomM doesn't have is listed, because its save stays only here.
- **Get games** shows the library by system. A download that stops goes on later. Size and hash are checked, then it
  gets its name. Several discs get one `.m3u`. The game's save comes along.
- RomM is AGPL. We speak its web interface and copied nothing.

## Own cloud

- Saves are plain files there, `birdOS/saves/GBA/Game.srm`, so a person can look at them, back them up or put one in by hand.
- **Nextcloud:** type the address, scan, allow. The handheld gets a password of its own, which "Sign out" ends and the
  person can take back on the website. **Others:** address, name and password, typed on the phone or here. On a home network without
  https the password travels readable, as with every such server.
- An unchanged file isn't read again: its ETag says so. A server without ETags is read each time.
- A new save is uploaded under another name and moved into place, so a cut upload never becomes somebody's save. If the file there changed
  meanwhile, the person is asked.
- Two games with one name in different folders stay on the handheld, because there both would be one file.
- Between two devices that write in the same instant, plain WebDAV has no lock that all servers honor. The save that loses is still on its own
  handheld, and in "Older saves" there after the next sync.

## Tailscale

A row of its own under **Manage > Network**. Not a way to sync, but a road: with it on, the address of a server at home works
anywhere, in every app that uses Wi-Fi.

- **Connect**, scan, sign in on the phone. A person's own Headscale server works too. "Devices" lists who is there, and A tries the way to it.
- The daemon runs only while Wi-Fi is on (`on wifi`), so never in the menu or a game that doesn't use it. Off, it costs nothing.
- Nobody can reach into the handheld (`--shields-up`). Upstream's logs to its makers are not compiled in.
- "Whole home network" also reaches devices without Tailscale, through one that shares its network. It is off at first, because at home it is a detour.
- Upstream's own switches for small devices cut the program from 23 MB to 17.6 MB, 6.7 MB to download. In a container on a PC
  it held 30 MB of memory, and the first page came 1 to 6 s after the start. Its server there was Headscale 0.29. **Tailscale's own service was not
  tried**, because this build machine can't reach it.
- It needs the kernel module `tun`, which birdOS has today and must keep with Wi-Fi.
- Right after Wi-Fi comes on, our sync apps wait up to 10 s for their server, so a road that is still opening isn't an error.

## For another way to connect

A store has `identity`, `attach`, `refresh`, `describe`, `get`, `get_clock`, `have` and `put`;
[sync_romm.py](../tools/apps/sync/sync_romm.py) is the example. The screens are in
[sync_screen.py](../tools/apps/sync/sync_screen.py). Work runs in a child process, so B answers at once,
and ending the child is as safe as a power cut. Each package carries its own copy of these files.

Tests: `./run-host-tests.sh sync`. One recipe, [build.sh](../tools/apps/sync/build.sh), makes every package.

## On a handheld

For Tailscale: a sign-in with Tailscale's own service, a sync over a phone's hotspot, its memory and the speed of a big download, and that
Wi-Fi off ends it.

1. Time from A on the row to the first screen, and the memory of Python with it. Both are unmeasured.
2. First sync, sync with nothing to do, and one after a game: seconds, and that Wi-Fi is off afterwards.
3. Start a game while the after-game sync runs: the game must not start later than without it.
4. Pull the power during a sync, ten times. Every save is the old or the new one, and "Older saves" has the old one.
5. Get a disc game of 500 MB or more, stop it with B, go on.
6. Play a game with a synced-in save and go on from its resume point.
