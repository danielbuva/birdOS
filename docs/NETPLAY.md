# Playing together

State: on `main`, in no build, on no unit. Tried off a handheld only.

**Play > Together** links two handhelds directly over Wi-Fi. No router, account or
internet. One hosts and shows a four-digit code, the other enters it. Both pick
the same game from their recent games.

## What works with what

| Kind | Systems (core) | How |
| --- | --- | --- |
| Two players | FC (nestopia), SNES (snes9x), MD (genesis_plus_gx), MS and SG-1000 (gearsystem), PCE (beetle_pce_fast), 2600 (stella), Neo Geo, CPS1/2 and FBNeo (fbneo) | RetroArch netplay. The host's game runs on both |
| Link cable | GB, GBC (gambatte) | Gambatte's network link. Each plays its own game and save |

Not offered:

| System | Why |
| --- | --- |
| GBA | The mGBA core has no link. gpSP has one (RFU and serial) but is no longer shipped |
| PSP | PPSSPP has ad hoc play. Later, on PPSSPP 2.0.2, with the gaming work |
| DS | DraStic has no local wireless |
| N64, PlayStation, Dreamcast, Saturn | Netplay re-runs frames after a late press. These cores are too heavy for that here (judged, not measured) |
| PICO-8, ports, DOS | No shared link in what we ship |

Whether two units keep full speed in netplay is not measured. NEOGEO, CPS and
SNES are the likeliest to fall short.

## How it goes together

- `tools/system/bird-together.c` is the screen (`/usr/bin/bird-together`). It
  lists recent games of the systems above, then writes an ordinary launch request.
- `tools/system/bird-link.sh` (`/usr/bin/bird-link`) is the network and the
  session. The host makes an access point with iwd (`birdOS-link`, password
  `birdlink-CODE`, address 10.42.42.1). The guest is 10.42.42.2. Power saving is
  off while linked. NetworkManager and the other network services are not started.
- `/run/bird/netplay` holds the session, in RAM. `run-content.sh` adds it to the
  one game named there. Linked games use the script runner, not `bird-scope`, so
  RetroArch needs no change.
- Leaving the game turns everything off (`bird-link stop`).
- Both sides need the same build: netplay needs the same core and options.
  Resume, rewind, run-ahead and preemptive frames are off while linked.

Nothing of this runs at start-up or in a game played alone. The extra cost there
is one file test at each launch. No port is open unless a session is running.

## Saves

- **Two players, guest:** RetroArch sends the host's save to the guest. The
  guest's save and state folders are swapped for empty ones in RAM and the game
  starts with `--sram-mode noload-nosave`. Its own saves are never opened.
- **Everyone else** (host, both sides of a cable) plays on the real save. A copy
  from just before is kept in `Bird/link-backup/CORE/SYSTEM/GAME`, one level,
  replaced by the next linked session of that game.
- **Resume point:** it holds the cartridge's memory, so loading it later would
  undo what the link saved, such as a trade. It is moved aside for the session
  and returned only if the save did not change. If it did, the next start boots
  the game from its save. After a power cut it stays in `GAME.resume`.
- A launch that cannot say where the saves are is refused.

## Who can reach it

The password is four digits. Someone nearby who wants in can guess it. While a
session is open they could join the network: RetroArch then takes one player
only, and nothing else of ours listens (no SSH, no file sharing). Close to a
stranger's reach, not proof against one.

Another device can join by hand: network `birdOS-link`, password
`birdlink-CODE`, then RetroArch 1.22 with the same core and game, connecting to
10.42.42.1, port 55435. Not tried. The handheld as a guest joins only a birdOS host.

## The link cable patch

[gambatte-link.patch](../tools/system/gambatte-link.patch) fixes what stopped
Gambatte's link from working in RetroArch here:

- The retry clock counted processor time, so the host never took the connection.
- Small packets waited for each other, and a lost other side froze the game.
- A game that reads the port while a byte is still arriving got a wrong byte.

## Tried

- `kernel/rocknix/tests/test-netplay.py`: the link script against stand-in
  programs, what the runner adds, and the screen driven by the pad.
- Two RetroArch 1.22.2 on one x86 computer, no picture or sound, with the pinned
  Gambatte and a test ROM of ours: over the cable both bytes arrived, waiting by
  interrupt and by polling. Over netplay the guest joined, got the host's state
  and left its own save untouched.

## On a handheld

Two units, A and C, on the same build with this in it. Keep a copy of both
cards' saves first.

| Check | Do | Rejects it |
| --- | --- | --- |
| N1 | A hosts, C joins, a NES or Mega Drive game | No access point (the Wi-Fi chip's AP mode is untried), no join, or over 20 s to the game |
| N2 | Play ten minutes, both pads | Speed, sound breaks or felt delay worse than alone. Try SNES and Neo Geo too |
| N3 | After N1, compare C's save and resume with before | Any change on the guest |
| N4 | Pokémon or another link game on both: trade, leave, start each alone | No trade, or a trade undone at the next start |
| N5 | Pull the plug on one side: switch C off mid-game | A frozen game on A, or a damaged save |
| N6 | Leave the game, and cancel from each waiting screen | `rfkill` still unblocked, `iwd` still running, or ordinary Wi-Fi broken after |
| N7 | Boot and menu times with `bird-bench.py` | Any change |
