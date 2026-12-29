# Playing together

State: on `main`, in no build. The Wi-Fi link's radio half ran on A and C
([measured](#measured-on-a-and-c)); the menu, the games and Bluetooth have not
run on a handheld.

**Play > Multiplayer** links two handhelds directly over Wi-Fi. No router, account or
internet. It lists your own games that can be played together, by system. Both pick
the same game, then one hosts and shows a four-digit code, and the other joins and enters it.
A library without such a game says so.

## What works with what

| Kind | Systems (core) | How |
| --- | --- | --- |
| Two players | FC (nestopia), SNES (snes9x), MD (genesis_plus_gx), MS and SG-1000 (gearsystem), PCE (beetle_pce_fast), 2600 (stella), Neo Geo, CPS1/2 and FBNeo (fbneo) | RetroArch netplay. The host's game runs on both |
| Link cable | GB, GBC (gambatte) | Gambatte's network link. Each plays its own game and save |
| Ad hoc | PSP (PPSSPP) | PPSSPP's own local play. Each plays its own game and save; multiplayer is chosen in the game |

Not offered:

| System | Why |
| --- | --- |
| GBA | [Possible, not added](#game-boy-advance): needs a second core |
| DS | DraStic has no local wireless |
| N64, PlayStation, Dreamcast, Saturn | Netplay re-runs frames after a late press, and these cores have no time to spare for that here (judged, not measured). PlayStation two-player is the likeliest to work: try it on two units before deciding |
| PICO-8, ports, DOS | No shared link in what we ship |

Whether two units keep full speed is not measured, for any kind. NEOGEO, CPS and
SNES are the likeliest to fall short in netplay. In PSP ad hoc each handheld
runs only its own game, so a game that is at full speed alone should stay near it.

### Game Boy Advance

The gpSP libretro core can do it: read at `6d362f60`, it offers the wireless
adapter, Pokémon's third-generation cable and Advance Wars 1 and 2, through the
same RetroArch host and connect that netplay uses here. It is GPL-2.0, has an
ARM64 recompiler and is far lighter than mGBA, so speed is not expected to be
the problem. Other link games would not work. In the way:

1. gpSP left the build on 2026-12-22. It would come back beside mGBA, used only
   for linked games, built and listed like any core.
2. A linked game must use the mGBA save and hand it back. Both cores keep a raw
   copy of the cartridge's memory, but that they read each other's Pokémon saves
   is not proven. Nothing may be written back before it is.
3. Only the real games can test the link.

## How it goes together

- The menu lists the games ([Multiplayer](MENU.md#multiplayer)) and names the chosen one in `/run/bird/together-game`.
- `tools/system/bird-together.c` (`/usr/bin/bird-together page`) is
  [the page behind it](MENU.md#pages-with-a-program-behind-them): Host, Join, the code and the wait, then an ordinary launch request.
  Leaving the page takes the link down. Without `page` it is a screen of its own for any other menu, which
  lists recent games of the systems above.
- `tools/system/bird-link.sh` (`/usr/bin/bird-link`) is the network and the
  session. The host makes an access point with iwd (`birdOS-link`, password
  `birdlink-CODE`, address 10.42.42.1). The guest is 10.42.42.2.
  NetworkManager and the other network services are not started. The image has no
  `iw`, so [bird-linkd](../tools/system/bird-linkd.c) asks the kernel itself who
  knocks.
- A guest waits until the host has answered 40 times in a row (about 2 s, giving
  up on the wait after 20 s) before its game starts.
- `/run/bird/netplay` holds the session, in RAM. `run-content.sh` adds it to the
  one game named there. Linked games use the script runner, not `bird-scope`, so
  RetroArch needs no change.
- Leaving the game turns everything off (`bird-link stop`).
- **Shared Wi-Fi** (Host or Join on shared Wi-Fi) is the fallback if the radio
  cannot host: both use the network saved under Settings > Network > Wi-Fi, a
  router's or a phone's hotspot. The guest broadcasts the code and the host
  answers. A hotspot that keeps its clients apart will not do.
- **PSP** changes four lines in `ppsspp.ini` (WLAN on, who serves, the server's
  address, a fixed address for each side) and puts the old ones back after the
  game. After a power cut they come back at the next start.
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
  undo what the link saved, such as a trade. It is put aside for the session, copied and synced
  before the first one goes, both ways,
  and returned only if the save did not change. If it did, the next start boots
  the game from its save. After a power cut or a kill, `bird-link tidy` does the same behind the
  next start's menu (`Bird/state/link-resume` names the game).
  If that record is missing or damaged, the resume point and its matching save stay together.
  The next link uses a numbered folder under `link-backup` if necessary. Only a completed link
  can leave a `.settled` folder to say that a newer save or state took the older one's place.
  If listing the folders or comparing saves fails, the record stays in place for another try.
  In either direction only the files copied and synced can be removed.
  Another [player](PLAYERS.md) has that record and `link-backup` in `Bird/players/ID/`, and gets the resume point back once chosen. It also puts Bluetooth and PPSSPP's lines back.
- **The last game's progress** may still be on its way from memory to the card. A linked game waits for
  it. If the card refused it, the link refuses that game: open it from Play first.
- **A link nobody owns**, after a supervisor that died, is ended before any other game starts. A guest's game
  would otherwise run alone with its saves off.
- A launch that cannot say where the saves are is refused.

## Who can reach it

Each session has a new four-digit code, which on the direct link is the Wi-Fi
password. After five tries with nobody let in, the host takes the link down and
asks for A, which opens it under a new code. A guest of ours tries twice.

That stops guessing, not listening: someone who records the guest's join can
work the code out afterward, and join while that session is still open.
RetroArch and the cable take one player only, and nothing else of ours listens
(no SSH, no file sharing). RetroArch's own command port takes commands only
from the handheld itself ([bird-local.patch](../tools/system/bird-local.patch), builds from 20 on).

On shared Wi-Fi the five tries cover finding the host. The game's own port has
no password (RetroArch asks the player to type one), so anyone on that network
who is quicker than the friend can take the second seat. Use a network you trust.

Another device can join by hand: network `birdOS-link`, password
`birdlink-CODE`, then RetroArch 1.22 with the same core and game, connecting to
10.42.42.1, port 55435. Not tried. The handheld as a guest joins only a birdOS host.

## Measured on A and C

2026-12-24, A hosting, 64 bytes a frame for 30 s a run, five runs.

| | Result |
| --- | --- |
| Can the chip host | Yes: host and join both succeeded |
| Round trip, settled | Median 1.9 ms, 95 % 3.0 to 3.2 ms, 99 % about 5 ms, longest 15 to 38 ms |
| Right after joining (both joins) | About 230 of 1,800 lost, others up to 4 s. Cause unknown |
| Power saving | Left on (no `iw`). The settled figures are with it |
| Bluetooth | Did not connect: seven tries, "Host is down". No kernel error |

The same run found that `stop` left the address server running, fixed since.
The likeliest reason for Bluetooth is that the adapter was not answering pages:
the probe did not ask it to. The relay does, and the probe now does too and
prints the state. Not confirmed.

## Bluetooth

The second link; Wi-Fi stays first. **Host** and **Join on Bluetooth**, for every
kind but PSP, whose local play needs a real network. It connects on A and C (below);
no game has run over it on a radio.

- [bird-linkd](../tools/system/bird-linkd.c) carries the game's connection over
  one L2CAP channel: the guest's game connects to its own handheld, the relay
  takes it across, the host's relay connects to the host's game. The games and
  RetroArch are unchanged. No kernel option or network stack.
- Gambatte hangs up after two silent seconds and connects again. Bytes still in the air from before would
  put every later one a place too late, in a trade too. So the guest's relay numbers its connections and drops
  everything until the host has answered the last one.
- Checked over every order of messages by the [model](../tools/game-model/README.md).
- The host becomes findable only while it waits, named `birdOS-link`, and takes
  its own name back. The guest offers the code only to handhelds of that name,
  never to other people's devices. Five wrong codes close it, one guest ends the
  search, and each side says linked only after the other has confirmed.
- A guest that leaves or is lost before the games meet can come again with the
  same code. The other side is told as soon as the radio reports the loss, not after 2 minutes.
- A host that refuses the code may belong to two other players nearby, so the
  guest asks it once and searches on. The price: a code that is really wrong is
  called wrong after the 12 s search, not at once.
- Wi-Fi stays off. Bluetooth is switched on for the session and off again if it
  was off (`Bird/state/link-bt-was-off` covers a power cut).
- A card without the Bluetooth part says it did not start.

The two connect without pairing, and on A and C they found each other by the
name.

A network over Bluetooth (PAN) would need `CONFIG_BT_BNEP`, `CONFIG_BRIDGE`,
BlueZ's network profile and pairing, for the same radio, so it is not used.

Slower and less even than Wi-Fi (measured below, without a pad), which the line
under the choice says: "Bluetooth: slower to join, a bit more lag". That line is to be
fitted to what two units measure. One radio serves Wi-Fi, a pad and headphones.
Netplay takes a late press back and replays, so light consoles should bear 30 to
60 ms of round trip. The cable waits for the other side at every byte, so it
wants well under one frame (16 ms) to keep full speed. The first state of a big
arcade game would take seconds to send.

### Measure first

[bird-linkprobe](../tools/system/bird-linkprobe.c) sends one small packet a
frame and reports the round trip. It is in no build. Build it static:
`aarch64-linux-gnu-gcc -static -O2 -mcpu=cortex-a53 -o bird-linkprobe tools/system/bird-linkprobe.c`.
It needs no new build of birdOS on the units: copy it and
[bird-link.sh](../tools/system/bird-link.sh) to `/storage`, and drive A and C over
USB, since Wi-Fi is the thing under test.

| Step | A | C | Note |
| --- | --- | --- | --- |
| 1. Wi-Fi | `bash bird-link.sh host 1234`, then `./bird-linkprobe serve udp` | `bash bird-link.sh join 1234`, then `./bird-linkprobe ping udp 10.42.42.1` | This also answers whether the chip can host. Then `bash bird-link.sh stop` on both |
| 2. Bluetooth | `bird-bluetooth on`, `./bird-linkprobe serve bt` (prints its address; `page_scan` and `inquiry_scan` must be 1) | `bird-bluetooth on`, `timeout 30 bird-bluetooth scan 12`, then `./bird-linkprobe ping bt ADDRESS` | If it cannot connect, note the error, both state lines and whether the scan saw A |
| 3. Under load | 2 again | with a pad connected to C | |
| 4. | 2 again, with headphones playing on A | | |

Each run is 30 s; do three. Keep Bluetooth if, in step 3, p95 is under 50 ms and
under 1 in 100 packets take over two frames. Keep it for the cable only if p50
is under 16 ms.

### Measured on A and C, Bluetooth

2026-12-24, main 6f20d05a, C to A by address, three runs of 1,800 packets, no pad
or headphones.

| | Result |
| --- | --- |
| Connect | 0.8 s with the first answer |
| Lost | None |
| Round trip | Median 11.4 ms, 95 % about 28 ms, 99 % about 31 ms, longest 34 ms |
| Over two frames | 1, 0, 0 |

Netplay can carry this with two frames of delay. The cable wants p50 under 16 ms,
which it has, and waits at every byte, so p99 will show. Step 3 (a pad connected)
decides whether Bluetooth stays.

A fourth try the same day (A on build 18, C on 17) repeated those figures with
none of 5,400 lost and none over two frames. The relay connected both times, in
13 s, and in 25 s with A's Bluetooth just switched on. Most of that was the
guest waiting for its 12 s search to end; it now knocks as soon as it hears
`birdOS-link`, which in the emulator takes the join from 12.5 s to 1 s. Not timed
on the units. Still unmeasured: a game over the link, and a pad or headset
sharing the radio (it waits for someone to put a pad into pairing mode).

The third try found why the search failed: the guest knocked at all 11 to 13
devices nearby, and `bird-bluetooth on` returns before the adapter is awake.

Two earlier tries got no round trip at all: the old call left A unreachable, and
the kernel's inquiry call hung on C. Being found is now asked of the management
socket ([bird-mgmt.h](../tools/system/bird-mgmt.h)) and the search is
`bird-bluetooth scan`.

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
- `tools/cloud/bluetooth_guest.py link` (an emulated AArch64 machine with BlueZ
  5.79 and two emulated adapters): the hosting adapter answers searches and
  connections, the other finds it, gets in with the code, is killed, gets in again, and 200 KB go through
  the relay and back; then the probe's round trips. It says nothing about the
  radio or the delay. With the probe run first, the relay's connect timed out in
  two runs of three there; the cause is not known.
- The Bluetooth relay ran on one computer with a local socket for the radio: the
  code, the five tries, a guest that is lost and comes again, two hosts at once, the wait and 1 MB each way. PSP ad hoc and shared Wi-Fi
  have met no real PPSSPP session or second machine. The probe's Wi-Fi half ran on one computer.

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
| N8 | Join with a wrong code five times | The host stays open (the guard has not run on a radio), or a right code is locked out before that |
| N9 | Both on one Wi-Fi: Host and Join on shared Wi-Fi, one netplay and one cable game | Not found, or ordinary Wi-Fi broken after |
| N10 | PSP: host and join, open the game's ad hoc menu, play, leave | They don't see each other, speed below playing alone, or `ppsspp.ini` changed after |
| N11 | Bluetooth: N1, then N4, then both with a pad on C | Not found, asked to pair, no wait ends, or worse than the note says |
