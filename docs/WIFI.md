# Wi-Fi

State: **Wi-Fi in the menu is installed since build 12, but builds 12 and 13 answer
"No networks found" to the first scan.** The script read the list before the scan had ended.
They also refused correct passwords. Both are fixed in source, not installed yet.
With the fixed script on C from RAM (2026-12-23), the owner joined a WPA2 network
at the first try in 6 s. Afterward `bird-network.sh start`, as PortMaster runs
it, connected with the saved network by itself in 5.0 s, with an address, name
lookup and HTTPS working (n=1 each). With the growing list and the new join steps, also from RAM
on C, the owner joined at the first try in 7 s (n=1). A real join picked within
the first 2 s is not confirmed yet. Until the installed build passes the same
Wi-Fi stays in the configurator's `hidden` list
([what it needs](CHOICES.md#before-an-option-appears-on-the-page)) and
[ALPHA.md](ALPHA.md) keeps saying joining is barely tested.

## What a person does

Since 2026-12-28 the page is [one of the menu's own](MENU.md#pages-with-a-program-behind-them), in the same order, and only typing a password
or a name takes the whole screen ([On the menu's page](#on-the-menus-page)).

1. Settings > Network. Beside "Wi-Fi" is Off, On, or the name of the network the handheld is on.
   The page is in a phone's order: the Wi-Fi switch, the network the handheld is on, the other known networks under
   "Known networks" (no section when there are none), then "Other networks", whose last row "Other..." joins one that
   hides its name. Networks appear as the scan finds them, "Searching..." beside the heading until it ends; after it
   the page watches for the join for up to 90 seconds. A known network out of range is gray. The highlight starts
   on the first network and stays with its network while the list grows. Open networks are marked "Open". X on a
   known network forgets it, after asking. Enterprise (802.1X), WEP and OWE networks are gray.
2. A on the current one says how strong the signal is. A on a known one connects with no password; if that fails, A
   asks for the new password. An open one connects at once. Otherwise an on-screen keyboard asks for the password: three
   pages (lower case, upper case, symbols) that together hold every printable ASCII character, plus SPACE, DELETE and
   JOIN. A types, B deletes, Y changes page, X hides the password, START joins. B on an empty password goes back to the
   list.
   Opening the page or pressing Y starts a fresh search. Saved networks keep their own section.
   The list of nearby networks starts empty. A row appears as soon as the radio hears that network.
   The current connection stays visible. The keyboard can draw the selected network before the helper
   reads the saved list, including when the user chooses to enter a hidden name.
3. The handheld stays on the list while it joins. That network's line says "Connecting..." ("Other..." for a hidden
   one), the line under the list says it can take over a minute, and B stops. When it works, the network moves to the
   top as "Connected". When it doesn't, its line says "Failed" or, for a network that was never seen in the 15 s before
   the join, "Not found", with what to do under the list: A tries again, and after a wrong password brings the keyboard
   back with the password still typed (empty for a known network). A radio that isn't there says "Wi-Fi didn't start".

B while joining writes `/run/bird/wifi-join-stop` and disconnects the radio (`bird-network.sh wifi-stop-join`, run
beside the join). The join sees the file at its next step and ends as a refused one does: no more tries, no restart of
NetworkManager, and no new profile kept. Nothing is killed, so the network stack is never left half started. The line
says "Stopping..." until the join has ended, which can take as long as a restart that was already under way.

## On the menu's page

Host-tested, on no unit. `bird-input-tester --wifi-page` is the same program without its drawing: it scans, joins and watches as above, and writes
what it would draw as rows. A name, its state and its bars are a row. The line under the list is the row's note.

- **A** connects; on the network the handheld is on it shows how strong the signal is. X forgets, after a question on the page.
- **A password or a hidden name** ends the page with the wish to type: the menu leaves with action 21, the full screen opens at that
  network's keyboard, and the join goes on there as before.
- **B** goes back, and stops a join while one runs. **Select + Start** leaves at once, on the page and on the full screen. A join that runs is stopped the same way.
- **Left with Wi-Fi off**, `bird-network.sh stop` goes on after the page is gone.

## On until switched off

The first row of the Wi-Fi page is the switch, "< On >" or "< Off >": A, left or right changes it. Off, the known networks stay listed: X forgets one, and A turns Wi-Fi on
and joins it, with "Connecting..." on its line. Off stays off across restarts and sleep,
keeps the saved networks, and nothing turns it back on: the page looks for nothing, and an app, PortMaster or a job
gets no radio (`bird-network.sh start` answers 69; apps say "Wi-Fi is off"). Turning it on joins saved networks again.
Playing together is its own press and still works. The Menu panel's Wi-Fi row shows the state and opens this page.
An app that needs Wi-Fi asks first: "Wi-Fi is off", A turns it on and the app goes on, B goes back
(`tools/phone/bird-wifi-ask.h`, one screen for every app). The web browser doesn't ask yet.

Only a person on the Wi-Fi page switches it on (`Bird/state/wifi-on`): by joining, connecting or the switch, or
by leaving the page while connected. Opening the page with a saved
network switches it on too, unless it was turned off: without that a card whose networks an older build saved reads
"ON" but keeps nothing. An app, PortMaster or a background job brings Wi-Fi up for its own use and never
changes the switch. Every start but a job's leaves a mark (`/run/bird/wifi-jobs/held`), and a job's `stop job` does
nothing while it is there, so a job never takes the radio from a screen, PortMaster or Playing together. The other way
round, their `stop` leaves the radio to a job that is running. A job's keeper that is killed can't say "stop job",
so a small script sleeps on a second lock the keeper holds, `watch`, and says it for it. It never takes the
keeper's own lock: held even briefly, an app asking just then would find no new keeper. Once on, it
stays on:

- Leaving the screen, an app or PortMaster only lets go (`bird-network.sh stop`); the services and the radio stay, and
  whoever asks next finds it connected and does not wait.
- After a restart PID 1 runs `wifi-start` once the menu and applications are up, and NetworkManager joins the saved
  network by itself. Without the switch file nothing runs.
- Sleep blocks the radio and wake unblocks it. With music playing on behind a closed lid it stays on.
- Playing together over the direct link needs the radio alone: it takes Wi-Fi down, also a job's, and nothing brings it
  up again until the link ends.
- One lock (`/run/bird/network.lock`) is held while a script brings the radio up, takes it down or power cycles the
  chip. Turning Wi-Fi off waits 3 s for it and then goes ahead, so a start looks at the switch again when it is done,
  and takes down what it brought up. One that ends while the handheld sleeps leaves the radio blocked.
- "Turn Wi-Fi off" takes everything down and it stays down (`Bird/state/wifi-off`) until a join or a connect.

The Menu panel's Wi-Fi row says connected, not connected or off, in every look. The plain menu also shows a small mark
beside the battery while joined, refreshed when the battery is read (up to 40 s late); the other looks don't draw it yet.

What staying on costs is not measured: the radio in its power save between the router's beacons, and D-Bus, iwd,
NetworkManager, the resolver and the clock service resident, also while a game runs.

## How it works

| Part | Where | What it does |
| --- | --- | --- |
| Menu entry | `launcher/bird-launcher.c` | Settings > Network > WI-FI ([the tree](MENU.md)), Tools > WI-FI up to build 15. Exits with action 21 |
| Supervisor | `kernel/rocknix/stock-root/supervisor.sh` `run_wifi` | Runs `bird-input-tester --wifi`, then `bird-network.sh stop` (which keeps Wi-Fi that is switched on). Returns at once on a card without NetworkManager |
| Screen | `launcher/bird-wifi-screen.h`, inside `bird-input-tester` | List, keyboard, messages. Runs `bird-network.sh` and reads its one answer |
| List | `launcher/bird-wifi-radio.h`, inside the same program | Asks the kernel for scans over nl80211, without iwd, NetworkManager or `iw`. A single request covers channels 1, 6 and 11 first, then the other 2.4 GHz and non-DFS 5 GHz ones, then 12, 13 and DFS |
| Radio work | `kernel/rocknix/stock-root/bird-network.sh` `wifi-start`, `wifi-join`, `wifi-scan` | Starts the stack behind the list, writes and connects a profile. `wifi-scan` is the slower list, used only when the kernel can't be asked |

A scan dump can include old entries. The page compares the kernel's last-seen time
or reported age with the start of this search. Opening connection details or
the standalone password keyboard leaves this search running. Back shows the
answers that arrived in the meantime. If all 32 rows are full, the active
connection takes the weakest network's place.

A completion from an earlier search can already be queued when the radio
accepts the next request. Only a completion after the start notification on the
same interface ends the new search. A timeout bounds each wait if the driver goes
quiet. The log's `stage_ms` is now one duration for the whole search.

`wifi-start` begins once the list is in or a network is picked. `wifi-start picked`
keeps NetworkManager and IWD from connecting to a saved network by themselves,
since IWD then stops looking for the picked one. While the handheld is on a
network it holds nothing back, so canceling at the password keeps the
connection. A join or a connect that fails, or that B stops after it has left
that network, goes back to it (`nmcli -w 0 connection up`, not waited for).
Host-tested, on no unit. `wifi-join` first waits until
NetworkManager lists the network (about 15 s at most, rescanning now and then).

IWD joins a network it knows with its own copy of the password and never asks
for the new one, so a mistyped password "worked" on C and replaced the right
one in the saved profile. IWD's copies in `/var/lib/iwd` (tmpfs) now step aside
to `/run/bird/wifi-aside` for a join, and `stop` brings them back, except the
one a successful join replaced.

`/var/lib/iwd` is in RAM, so after a start IWD knew no channel and the first
join waited for a full scan. The channels of the saved networks are now kept in
`bird-wifi-channels` in NetworkManager's folder: names and channels, no
password. IWD drops a channel unless it has its own file for the network, so
an empty one is made before IWD starts, and IWD asks NetworkManager for the
password as it does for a new network. IWD writes its list at every scan, so
it stays in RAM and is copied only after a connection, when it changed.
Anything that copies, resets or clears NetworkManager's folder covers this
file. Not measured on a unit yet.

`wifi-scan` prints one line per network, `in-use<TAB>signal<TAB>open|psk|sae|other<TAB>SSID hex`,
strongest entry per name, at most 32. `nmcli device wifi rescan` returns at
once, so the script then watches IWD's `Scanning` state until the scan has
ended, for at most about 16 s. Names travel as hex, so any byte in a
name is safe and no name ever appears in a command, a log or an escape.

`wifi-join SSID_HEX open|psk|sae` reads the password on stdin. It writes a
NetworkManager keyfile, mode 0600, to
`/storage/.config/NetworkManager/system-connections/bird-wifi-UUID.nmconnection`
(ROCKNIX's `[keyfile] path`), with the name as a byte list and the password
escaped the way NetworkManager's own writer does. It turns off automatic
connection on `wlan0` for this session, loads that one file, connects with `nmcli -w 30 connection up`, and accepts the result only when
`wlan0` is connected (state 100) **to that profile**. Then it replaces older
`bird-wifi-*` profiles for the same name and syncs the file and its
directory. On failure it removes the new profile, so a mistyped password
never costs a network that already worked. Automatic connection has to be off:
loading the profile otherwise starts a connection that our `up` cancels. On C
(build 13) that jammed the radio in the middle of authentication, and correct
passwords were refused without the router being asked, until the stack
restarted. NetworkManager reports that and a wrong password with the same
words, so the screen can't tell them apart. A failure within 4 s never reached
the password check, so the script tries again, three times at most. The profile
says `wpa-psk` for WPA3-only networks too: NetworkManager's IWD backend failed a
`sae` profile before a frame was sent, while IWD uses SAE by itself where the
network asks for it. IWD takes no passphrase under 8 characters, for WPA3 either.

A hidden network is the same join with `hidden` as a last word. The profile then says `hidden=true`, and NetworkManager
asks IWD with `ConnectHiddenNetwork`. IWD has to have looked around once, so the join waits up to about 7 s for any
network to be listed. NetworkManager also copies each loaded profile into IWD's store, and then takes the hidden network
for one IWD knows but hasn't seen and gives up at once, so the script removes that copy before joining. A hidden network
probably doesn't reconnect by itself for PortMaster: NetworkManager's IWD backend connects by itself only to networks in
its list (read in its 1.52 source, not tried).

`wifi-saved` reads the names out of `bird-wifi-*` profiles and starts nothing. `wifi-forget SSID_HEX` removes those of one
name and IWD's copies of its password. It talks to NetworkManager only when the stack is up. Profiles that something
else wrote are not listed and not touched. `wifi-join`, `wifi-saved` and `wifi-forget` run only on a press.

## A login that keeps failing

On C (2026-12-26, one start) every login failed with NetworkManager's "secrets
were required" although the password was right, after Wi-Fi had been opened and
left several times within seconds. Which layer held on to it is not known. One
answer, not tried on a handheld yet:

- A login that fails once must not block the next ones. NetworkManager writes
  "=0" for that network into `/var/lib/NetworkManager/timestamps`, then never
  joins it by itself and asks for its password again, also after a restart. Those
  lines are removed before NetworkManager starts. A saved network that is in
  range and refuses is tried once more after NetworkManager alone has started
  over. A changed password costs that wait once before the screen asks for the
  new one. Still not known: why the first login sometimes times out.
- A network that would not join while the page was open gets one more try behind the menu once the page is left:
  the same 30 seconds, then NetworkManager starts over. Once until a connection or the switch, so a wrong password is
  not tried again and again. Not while a game runs or anyone else uses the radio, and switching Wi-Fi off ends it.
- Wi-Fi left on is helped at a start too: it gives the saved networks 30 seconds
  behind the menu (longer while a login is under way), then starts NetworkManager
  over once. That happens also when none of them is in range.
- The rule that leaves joining to NetworkManager covers `wlan*`: the radio gets
  another number when its driver is bound again.

## A radio that didn't answer at start

Linux asks the soldered-in radio for itself once, while it starts. If that one
try goes unanswered, `dmesg` says `mmc2: Failed to initialize a non-removable
card`, there is no `/sys/bus/sdio/devices/mmc2:0001:1`, and nothing asks again
until the next start: a host marked `non-removable` is scanned once
(`drivers/mmc/core/core.c`, `mmc_rescan`, Linux 7.0.11). Our deferred power-up
keeps the same delays and the same single try, so it does not prevent this. The
failed try also switches off `vcc-wifi`, which nothing else claims, so
Bluetooth has no chip either (read from the source and device tree, not seen).
Never seen on A, B or C. [muOS met it](https://github.com/MustardOS/internal/commit/31453974)
(Aleksei Reuk) on its own kernel and power cycles the chip; we took the idea,
no code.

The recovery is `recover_wifi_chip` in `bird-network.sh`: it binds the radio's
controller (`4021000.mmc`, which has nothing else on it) to its driver again,
which runs the power sequence and the scan again. It runs when a person asks
for Wi-Fi (the screen or PortMaster) and, as `bird-network.sh chip`, before
`bird-bluetooth` loads its driver. Nothing runs at start for it, and with the
chip there it is a test of two paths. One try for each request. Each time it
runs, a line goes to `/storage/bird-data/Bird/log/wifi-chip.log`, so that file
existing is how we know the fault happens. A unit whose Wi-Fi nobody uses
writes nothing.

A radio that is there but whose driver did not bind (a firmware download that
timed out, seen once) is the other case, `retry_wifi_driver`, and unchanged.

Tried in QEMU's Orange Pi PC (32-bit, the same `sunxi-mmc` driver from 7.0.11
with our transform, `non-removable`, `mmc-pwrseq-simple`, the slot empty at
start): the card put in later stayed unseen until `bird-network.sh chip`, then
appeared as `mmc2` again, and a second call did nothing. QEMU has no SDIO card,
so an SD card stood in for the radio. The host test covers the script. Owed on
a handheld: B41.

## Against the priorities

- **Latency.** Nothing runs before the menu. With Wi-Fi switched on, the stack starts after applications are ready.
  Switched off, the screen's `bird-network.sh stop` runs behind the menu, so leaving it waits for nothing. It gives up after about 8 s, and a start that comes meanwhile waits for it. PortMaster's exit still waits for its stop (0.3 to 0.4 s measured before this change).
- **Time to the list.** On C from RAM (2026-12-23, build 13, n=2 opens): first
  names after 1.2 s, all seven rows of the screen after 1.2 and 2.2 s. The
  fixed script alone took 11.3 s, because IWD scans only about 5 s after it
  starts. A network picked in the first seconds is known to the services 7 to
  11 s after they start, mostly while the password is typed; an open network
  picked that early waits for it. Leaving: 0.06 s to close, stack down after
  0.3 to 0.4 s.
- **Memory.** Switched off, no resident process. Switched on, the services listed above stay; not measured.
- **Battery.** Switched off, the radio runs only while a screen or app uses it. Switched on, it sleeps between the
  router's beacons (the driver's default) and is blocked in sleep; not measured.
  Power save costs delay. nuubOS measured 65 to 95 ms of ping with it and 3.7 ms without
  on the same radio, so streaming and netplay should switch it off while they run.
  Its driver patch `0108` also wakes the radio for small transfers, which it saw
  crawl at 6 KB/s. Not tried here ([row 4](UPSTREAM_FIXES.md#take-next-in-this-order), B29).
- **Storage.** 16,752 bytes in `bird-input-tester` and about 14 KB of shell.
  A build with `-DBIRD_NO_WIFI` is byte for byte the input tester without
  this work (checked by `test-wifi-screen-c.sh`).
- **Correctness and data.** The password never appears in argv, the log or
  any file but the 0600 profile. The log says what happened, never which
  network. A failed join leaves the saved networks exactly as they were.

## What others on the network can see

Our own code opens no port on Wi-Fi unless sharing, SSH, network play or a sync
app is on, and each says so on its screen. Builds up to 19 also answer name
questions (LLMNR and mDNS) with the handheld's name; from 20 on the resolver
only asks and never answers. A file in `/storage/.config/resolved.conf.d`
changes that for one card.

## What was questioned and left for later

- **NetworkManager on top of iwd.** birdOS runs D-Bus, iwd, NetworkManager,
  systemd-resolved and systemd-timesyncd for one Wi-Fi link. iwd alone
  (`EnableNetworkConfiguration=true`) does DHCP and keeps its own network
  profiles, which could drop NetworkManager, its keyfiles and `nmcli`, with
  less memory and probably a faster connect. It means rewriting PortMaster's
  network gate (`nm-online`, profile activation and its recovery) and
  measuring it on C first. Dot's board task 37 is timing that gate now, so
  this stays a proposal until its numbers exist.
- **Not offered yet:** 802.1X, WEP, and a hidden network that takes only WPA3.
- **A Wi-Fi-less card.** Wi-Fi is in the base today. The plan to make it a
  part a card can leave out is W1 to W3 in
  [OPTIONAL_HARDWARE](OPTIONAL_HARDWARE.md). Until then, `run_wifi` returns
  straight to the menu on a card without NetworkManager, as Settings > Network > Bluetooth
  does without its program; that plan asks both screens to say the feature
  isn't on this card instead. The screen and script live on BIRD, where they
  cost the bytes above on every card.

## Tests

- `kernel/rocknix/tests/test-bird-network-wifi.sh`: scan answer, no radio,
  no NetworkManager, join, failed join keeps the old profile, replacing a
  profile, open and SAE networks, refused passwords, a stopped join, nothing in the log.
  Where `nmcli` exists it also reads the written profile with
  `nmcli --offline` and checks it holds the same name and password
  (passes with NetworkManager 1.46; the device has 1.51.4).
  Also IWD's copies stepping aside and coming back, `wifi-start`, and the
  missing radio: left alone while there, bound again when not, noted.
- `kernel/rocknix/tests/test-wifi-screen-c.sh`: a simulated kernel feeds the
  growing list (truncated answers, busy radio, security kinds). It also drives the real screen with
  scripted presses and a fake helper, checks the arguments, that the password
  goes only to stdin, the keyboard covers every printable character, and the
  AArch64 builds with and without Wi-Fi.
- `test-menu-pages.py` and `test-wifi-screen-c.sh`: the page's rows, a join, a wrong password, a switch and leaving. `test-launcher-runtime-c.sh`:
  Settings > Network > Wi-Fi opens the page, and hands off action 21 when it wants the screen.

## On simulated radios

2026-12-24, in a QEMU x86 guest: `mac80211_hwsim` radios with `hostapd` as routers, NetworkManager 1.52 and IWD 3.0
built from source (the handheld has 1.51.4 and 3.0), this script as it is. Guest results, not device results.

- Joined: WPA2, WPA3 only, WPA2/WPA3, open, a name with accents, a name with an emoji. A wrong password failed and the
  right one then worked. Saved networks listed and one forgotten.
- Before these fixes: WPA3 only never joined; a slow answer from `nmcli` (0.5 s limit) reported a join that had worked
  as failed and deleted its profile.
- Hidden: joined once, not every time. IWD's own `connect-hidden`, without our script, also failed most tries here, so
  this says nothing about the handheld either way.
- Not shown: PortMaster's own reconnect (`bird-network.sh start`). The emulated CPU is too slow for its time limits,
  and with the limits raised it still did not connect, for a reason not found. It worked on C once (2026-12-23).

## Twenty first logins

[`on_demand`](KERNEL_SPECIALIZATION.md#bytes-before-the-menu) makes IPv6 and other parts of Linux modules that load
later. It may go on only when 20 first logins work with it as they do without it. The Mac does that alone, over the cable:

```sh
tools/system/unit-logins.py wifi       # on a build with on_demand=0, then on one with 1: about 15 minutes each
tools/system/unit-logins.py report     # both side by side, and whether it passes
```

- Before: join the network once on the Wi-Fi page. With several saved ones, be connected to the one to use.
  Leave the cable in and the lid open.
- Each login comes after a restart, half of them as early as the cable allows, half once all is quiet. The handheld says
  itself which of the two builds it runs.
- [first-login.sh](../tools/system/first-login.sh) lays an empty folder in RAM over the saved networks, so NetworkManager
  sees a network it never met, and joins as the Wi-Fi page does, with the password from the saved profile. The password
  goes through a pipe. It is in no argument, log or answer, and neither is a network's name.
- An answer says whether it worked, how long it took and, if not, why: the network script's reason, NetworkManager's,
  the radio's, and each driver that Linux asked for in vain. A router that wasn't there says nothing about a driver, so
  that login is made again.
- While it runs, Wi-Fi doesn't join by itself at a start. The last step puts that back, and so does
  `unit-logins.py undo` after a run that was cut off. The saved networks need no repair: nothing writes to them.

[Pairing](BLUETOOTH.md#twenty-first-pairings) has the same.

**In the emulator** (2026-12-28, QEMU, Linux from the recipe with radios of its own, our PID 1 and scripts, NetworkManager
1.52, IWD and a router from Ubuntu 25.04): 20 of 20 first logins with each kernel, all at the first try, with IPv4 and
IPv6. 14 were WPA2, 4 WPA3 and 2 open. The saved network stayed as it was, and no password was in the log. Median 23.3 s
without `on_demand` and 23.2 s with it. That CPU is far slower than ours, so this says only that neither waits longer.

- With `ipv6.ko` or the radio's driver taken away, the test says so.
- Nothing that `on_demand` moves is asked for in a login except IPv6, and that comes with the radio's driver.
- With either kernel IWD asks for 14 ciphers and sums that Linux doesn't have, among them DES, each time it starts
  after a restart. Each is one run of `modprobe`.
- Wi-Fi switched on before its driver was there, from a card slowed to 3 MB/s: the script gave IPv6 half a second, so
  the resolver started 3 s before it. Now it waits up to 4 s, and says in the log how it went.

## Needs C (or B)

1. Settings > Network > Wi-Fi in the first build with the fix: the first names appear within
   about 2 s and the list fills while it is on screen.
2. Join a WPA2 network, once picked within 2 s of opening the screen, then a wrong password (message, the old profile
   still in `system-connections`, also for a network that is already saved), then an open network if one is near.
3. `nmcli -g GENERAL.STATE,GENERAL.CON-UUID device show wlan0` prints two
   lines on 1.51.4 (the join check depends on it).
4. After leaving the screen: radio soft-blocked, NetworkManager and iwd
   stopped, `/run/bird/network-request` gone, time to the menu.
5. Restart, then PortMaster: it connects with the saved network on its own.
6. `bird-bench.py boot` before and after: no change at start or in the menu.
7. No password or network name in `Bird/log`.
8. X, forget the network, leave, open the screen again: it is not joined by itself and asks for the password.
9. A hidden network, if a router or phone can make one: join it by name (three times), leave, then PortMaster.
   Expected: the joins work; PortMaster may not reconnect by itself.
10. A WPA3-only network (a phone hotspot set to WPA3): join it, wrong password first, then the right one.
11. A name with an accent or emoji shows as one mark a letter in the list.
12. Turn the router off after it is listed, then join it: a plain message, and the saved profile unchanged.
13. Sleep with the Wi-Fi screen open, wake: Y lists again and a join works.
14. A device with two saved networks, one absent: PortMaster connects to the present one.
