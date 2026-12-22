# Wi-Fi, Bluetooth and HDMI as choices

State: **proposal, nothing built.** Written 2026-12-22 from the source at
`c3ffa94`. Each step names the work that owns it. dani's rule: anything
someone may or may not need goes in the configurator, and every card comes
from one build under one signature ([CHOICES](CHOICES.md)).

## The rule this plan follows

A card is a set of one signed build's parts. The choice is resolved when the
card is made, never at boot: a part that is left out is not on the card, so
nothing at boot or in the menu looks for it, loads it or decides about it.
The signed description lists every part, so every card passes the same
verification with the same key. The unsigned choice file can only hide a
feature.

A choice is worth a part when leaving it out saves something higher than
storage, or when there is no other way to leave it out:

| Feature | Left out today? | What leaving it out saves | Cost for people who choose it |
| --- | --- | --- | --- |
| Wi-Fi | No. Driver loads about 1 s after the menu on every card, radio on or off ([IDLE_POWER](IDLE_POWER.md)) | Over 1 MB of module memory, the driver load and the chip's idle draw. 4.2 MB pack, 8.7 MB unpacked ([pack-downloads](../configurator/pack-downloads.tsv), [pack-sizes](../configurator/pack-sizes.tsv)) | One mount after the menu, off the menu path (step W2) |
| Bluetooth | No. Off already costs no driver, daemon or bus ([BLUETOOTH](BLUETOOTH.md#design)) | Storage only: 2.1 MB pack, 4.5 MB unpacked | One mount when Bluetooth is switched on, beside a chip start that takes 0.7 to 0.9 s on A |
| HDMI | Yes. The panel tree switches HDMI off; the HDMI tree is a separate display tree ([HDMI](HDMI.md)) | HDMI setup at boot, about 10 ms (estimate in [options.json](../configurator/options.json), not measured), and the HDMI sound card | Nothing at run time. The question is how a card gets its tree (step H1) |

Wi-Fi and HDMI therefore pay for themselves in latency, memory or battery.
Bluetooth pays only in storage, the lowest priority. It is still proposed as a
part, because a part is the only way the one build can leave something out,
and a second kind of choice would mean a second code path in the page, the
updater and the menu. It stays a part only if step B3 shows the mount costs
nothing a person can notice. Otherwise Bluetooth stays in every card.

## What already works for any new part

- One row in [alpha-parts.py](../tools/system/alpha-parts.py) moves a tree out
  of SYSTEM into its own pack and leaves links into `/run/bird/packs/<id>`.
- The pack is signed with the build: `offline.py build-sign --packs alpha-layout.json`
  (on the update work's branch until it merges, [CHOICES](CHOICES.md#order-to-build-it)).
- The page must list it: `build-catalog.py` stops the catalog until
  `offer.choices` has an entry for every packed row.
- It stays in `offer.hidden` until it passes the handheld checks in
  [CHOICES](CHOICES.md#before-an-option-appears-on-the-page).

## Gaps every radio part hits

1. **Mount triggers.** Today a pack is mounted only when a game needs it
   ([board task 44](https://github.com/danielbuva/birdOS/issues/5)). Radios need their own triggers (W2, B2).
   The program that mounts a pack stays in the base: `bird-network.sh` for
   Wi-Fi and `bird-bluetooth` for Bluetooth.
2. **"Needs" is not "mounts".** `alpha-parts.py` prerequisites mean "mount this
   first", and `build-catalog.py` requires a choice's `requires` to equal them.
   PortMaster needs Wi-Fi to download, but mounting PortMaster must not mount
   Wi-Fi. Add a separate `needs` field to the row, checked by the catalog and
   copied into `choices.txt`'s closure, without changing mount order.
   Owner: configurator (Dot) with the page (alpha work).
3. **Paths outside `usr/`.** `alpha-parts.py` takes roots under `usr/` only.
   Keep `etc/iwd`, `etc/NetworkManager` and `etc/bluetooth` in the base: they
   are a few KB and read only by daemons that run from the pack.
4. **Missing modules must be quiet.** With the pack left out, the kernel still
   reports the SDIO Wi-Fi device. `bird-dev`'s module load for it must fail
   once without a retry or a log line per event. Owner: supervisor work.
5. **Menu entries.** The launcher is the same signed file on every card, so
   its rows can't depend on the choice. A row stays, and opening it on a card
   without the pack says the feature isn't on this card and goes back, like a
   game whose pack is missing. Tools > Bluetooth (`f97f72a`) already returns
   to the menu when its program is missing; with B1 the program stays and
   checks the pack instead. Nothing checks at boot or on the main page.

## Wi-Fi (owner: Wi-Fi work, with the supervisor work for W2)

- **W1. Part row.** `wifi` with the trees of the old `wifi` pack in
  [options.json](../configurator/options.json): `iwd`, NetworkManager, `nmcli`,
  the rtw88 firmware and the rtw88, `mac80211` and `cfg80211` modules.
  `portmaster-runtime` gains `needs: wifi` (gap 2).
- **W2. Mount without slowing the first connection.** For a card that has the
  pack, mount it in the background once the menu is up, then replay the SDIO
  device's event so the driver loads as it does today. People who use Wi-Fi
  keep today's timing. The [IDLE_POWER](IDLE_POWER.md)
  reason for not loading the driver later (about 0.7 s on the first
  connection) does not apply, because the driver still loads before anyone
  asks for a network. Cards without the pack never load it.
- **W3. Checks on C.** With the pack: time to the menu, time from the menu to
  `wlan0`, joining a network, and memory, against today. Without it:
  no rtw88 module loaded, no `wlan0`, no Wi-Fi screen, and `bird-bench.py mem`
  shows the module memory gone.

## Bluetooth (owner: Bluetooth work)

- **B1. Part row.** `bluetooth` with BlueZ, `bluetoothctl`, the Bluetooth
  modules and `rtl_bt` firmware. `bird-bluetooth` itself stays in the base.
- **B2. Mount on switch-on.** `bird-bluetooth on` and `start` mount the pack
  before loading `hci_uart`. Without the pack, `on` and the Tools > Bluetooth
  screen say Bluetooth isn't on this card, and `start` exits silently. Nothing changes at boot.
- **B3. Checks on A.** Time from `on` to `hci0` with the pack against today
  (0.7 to 0.9 s, n=3). If the difference is within the spread, keep the part.
  If not, Bluetooth goes back to the base with one edit and the option only
  hides the screen.

## HDMI (owner: HDMI work and the update work)

The display tree is a boot file, not part of SYSTEM, and the loader reads the
selector (`extlinux/extlinux.conf`) before Linux starts. So HDMI cannot be a
pack that is mounted later.

- **H1. Both trees in the one signed build.** The build signs the panel tree
  and the HDMI tree. The selector names one of them. The installer, the
  rescue tool and the updater accept exactly those two selector forms and
  nothing else. **Decided by dani on 2026-12-22:** the selector may name
  either of the two display trees signed in the same build. No other tree,
  selector or unsigned file is accepted.
- **H2. A fresh card.** The page already copies chosen packs into the image
  ([compose.js](../site/compose.js)). It would also pick one of two prepared
  selector blocks, both cut from the signed image, so the browser never writes
  a selector of its own. Owner: alpha work.
- **H3. An installed card.** Settings rewrites the selector's FDT line to the
  other signed tree for the next boot, as the update tool already replaces
  the selector last ([one-build design](ONE_BUILD_UPDATE.md)). Never probe
  HDMI on a panel boot.
- **H4. Sound route.** Decided by dani on 2026-12-22: no HDMI check in
  `bird-volume.sh` and the panel audio test stays as it is. The rule lives in
  `bird-audio.c`: an available HDMI output outranks the built-in codec, and
  sound returns to the codec on unplug. If that covers a TV at boot,
  `bird-hdmi` and the `BIRD_HDMI_ROUTE` line go. The HDMI work is doing it.

## USB host

The same pattern fits the `usb-host` option (16 modules, loaded at boot for
accessories, [README](../configurator/README.md#options-and-dependencies)).
Not proposed now: those modules are small and the boot cost was measured as
after the menu (board Q1). Revisit after W2 shows how a replayed device event
behaves.

## Order

1. Gap 2 (`needs`) and gap 4 (quiet missing modules). Neither changes
   behaviour on today's cards.
2. W1 to W3, then B1 to B3. Each part moves back into the base with one edit.
3. H1 and H4 (both decided), then H2 and H3.
4. Each option leaves `offer.hidden` only after its handheld checks pass.
