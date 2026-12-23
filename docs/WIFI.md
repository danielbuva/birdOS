# Wi-Fi

State: **Tools > Wi-Fi is installed since build 12, but builds 12 and 13 answer
"No networks found" to the first scan.** The script read the list before the scan had ended.
They also refused correct passwords. Both are fixed in source, not installed yet.
With the fixed script on C from RAM (2026-12-23), dani joined a WPA2 network
at the first try in 6 s. Afterwards `bird-network.sh start`, as PortMaster runs
it, connected with the saved network by itself in 5.0 s, with an address, name
lookup and HTTPS working (n=1 each). Until the installed build passes the same
Wi-Fi stays in the configurator's `hidden` list
([what it needs](CHOICES.md#before-an-option-appears-on-the-page)) and
[ALPHA.md](ALPHA.md) keeps saying joining is barely tested.

## What a person does

1. Tools > Wi-Fi. The screen says "Looking for networks" while the radio
   starts, then lists nearby networks: the connected one first, then by
   signal. Open networks say OPEN. Enterprise (802.1X), WEP and OWE networks
   are greyed out with "This one needs a sign-in birdOS can't do yet".
2. A on a network. An open one connects at once. Otherwise an on-screen
   keyboard asks for the password: three pages (lower case, upper case,
   symbols) that together hold every printable ASCII character, plus SPACE,
   DELETE and JOIN. A types, B deletes, Y changes page, X hides the
   password, START joins. B on an empty password goes back to the list.
3. "Connected to ..." and A to finish, or "Couldn't connect to ... Check the
   password, or move closer to the router", where A brings the keyboard back with the
   password still typed.
4. Leaving the screen turns the radio off again before the menu returns.
   PortMaster uses the saved network automatically from then on.

## How it works

| Part | Where | What it does |
| --- | --- | --- |
| Menu entry | `launcher/bird-launcher.c` | Tools > WI-FI, after Problem report and before the two settings rows (Import saves stays last). Exits with action 21 |
| Supervisor | `kernel/rocknix/stock-root/supervisor.sh` `run_wifi` | Runs `bird-input-tester --wifi`, then `bird-network.sh stop`. Returns at once on a card without NetworkManager |
| Screen | `launcher/bird-wifi-screen.h`, inside `bird-input-tester` | List, keyboard, messages. Runs `bird-network.sh` and reads its one answer |
| Radio work | `kernel/rocknix/stock-root/bird-network.sh` `wifi-scan`, `wifi-join` | Starts the stack the way PortMaster's interactive start does, scans, writes and connects a profile |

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
the password check, so the script tries again, three times at most. WPA3-only networks use SAE;
WPA2/WPA3 transition networks use WPA-PSK.

## Against the priorities

- **Latency.** Nothing runs at boot or in the menu: no service, scan or
  file read until a person picks Tools > Wi-Fi. The menu gains one item.
  Leaving the screen waits for `bird-network.sh stop` (it confirms the
  stack and radio are down, normally well under a second; measure on C).
- **Time to the list.** On C, through the real menu with the fixed script
  (2026-12-23, build 13): 11.3 s after the stack was off (11.2 s twice more
  from the shell), 4.9 s for a second scan. All of it is the radio's scan and
  the stack's start: IWD scans about 5 s after it starts, and the first
  names, about half the list, are there about 4 s before the rest. Showing
  those early would need the screen to read more than one answer.
- **Memory.** No resident process. The screen is part of the on-demand
  input tester: 9,920 bytes more on disk, nothing resident when closed.
- **Battery.** The radio and the network stack run only while the screen is
  open, as they already do around PortMaster.
- **Storage.** 9,920 bytes in `bird-input-tester` and about 9 KB of shell.
  A build with `-DBIRD_NO_WIFI` is byte for byte the input tester without
  this work (checked by `test-wifi-screen-c.sh`).
- **Correctness and data.** The password never appears in argv, the log or
  any file but the 0600 profile. The log says what happened, never which
  network. A failed join leaves the saved networks exactly as they were.

## What was questioned and left for later

- **NetworkManager on top of iwd.** birdOS runs D-Bus, iwd, NetworkManager,
  systemd-resolved and systemd-timesyncd for one Wi-Fi link. iwd alone
  (`EnableNetworkConfiguration=true`) does DHCP and keeps its own network
  profiles, which could drop NetworkManager, its keyfiles and `nmcli`, with
  less memory and probably a faster connect. It means rewriting PortMaster's
  network gate (`nm-online`, profile activation and its recovery) and
  measuring it on C first. Dot's board task 37 is timing that gate now, so
  this stays a proposal until its numbers exist.
- **Stop on leaving.** A person who joins and then opens PortMaster starts
  the stack twice. Keeping it up for PortMaster would save that start but
  leave the radio on for everyone else. Decide with the C timings.
- **Not offered yet:** hidden networks, forgetting a network, 802.1X, WEP.
- **A Wi-Fi-less card.** Wi-Fi is in the base today. The plan to make it a
  part a card can leave out is W1 to W3 in
  [OPTIONAL_HARDWARE](OPTIONAL_HARDWARE.md). Until then, `run_wifi` returns
  straight to the menu on a card without NetworkManager, as Tools > Bluetooth
  does without its program; that plan asks both screens to say the feature
  isn't on this card instead. The screen and script live on BIRD, where they
  cost the bytes above on every card.

## Tests

- `kernel/rocknix/tests/test-bird-network-wifi.sh`: scan answer, no radio,
  no NetworkManager, join, failed join keeps the old profile, replacing a
  profile, open and SAE networks, refused passwords, nothing in the log.
  Where `nmcli` exists it also reads the written profile with
  `nmcli --offline` and checks it holds the same name and password
  (passes with NetworkManager 1.46; the device has 1.51.4).
- `kernel/rocknix/tests/test-wifi-screen-c.sh`: drives the real screen with
  scripted presses and a fake helper, checks the arguments, that the password
  goes only to stdin, the keyboard covers every printable character, and the
  AArch64 builds with and without Wi-Fi.
- `test-launcher-runtime-c.sh`: Tools > Wi-Fi hands off action 21.

## Needs C (or B)

1. Tools > Wi-Fi in the first build with the fix: the list appears within about
   12 s, and `network-latest.log` says `wifi-scan-wait result=finished`.
2. Join a WPA2 network, then a wrong password (message, the old profile
   still in `system-connections`), then an open network if one is near.
3. `nmcli -g GENERAL.STATE,GENERAL.CON-UUID device show wlan0` prints two
   lines on 1.51.4 (the join check depends on it).
4. After leaving the screen: radio soft-blocked, NetworkManager and iwd
   stopped, `/run/bird/network-request` gone, time to the menu.
5. Restart, then PortMaster: it connects with the saved network on its own.
6. `bird-bench.py boot` before and after: no change at start or in the menu.
7. No password or network name in `Bird/log`.
