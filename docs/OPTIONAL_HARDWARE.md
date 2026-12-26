# Wi-Fi, Bluetooth and HDMI as choices

State: **proposal, nothing built.** Written 2026-12-22 from the source at
`c3ffa94`. Each step names the work that owns it. The owner's rule: anything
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
| HDMI | Yes. The panel tree switches HDMI off, and the module that turns it on is in no build ([HDMI](HDMI.md)) | 281 KB of modules, and 74 KB of memory for `bird-tv` and its three helpers with no cable in | One mount and one module after the menu, none of it on the menu path |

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
5. **Menu entries.** Done on a host. The launcher is the same signed file on
   every card, and it hides the [menu row](MENU.md) of a part the card left out
   ([how](CHOICES.md#on-the-console)). It already knows
   `wifi` and `bluetooth`. Nothing checks at boot or on the main page.
6. **Cards made before the part existed** keep it: an update installs a part the
   card's choice file doesn't list ([CHOICES](CHOICES.md#in-the-browser)).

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
  before loading `hci_uart`. Without the pack, `on` and the Settings > Network > Bluetooth
  screen say Bluetooth isn't on this card, and `start` exits silently. Nothing changes at boot.
- **B3. Checks on A.** Time from `on` to `hci0` with the pack against today
  (0.7 to 0.9 s, n=3). If the difference is within the spread, keep the part.
  If not, Bluetooth goes back to the base with one edit and the option only
  hides the screen.

## HDMI (owner: HDMI work and the update work)

Since 2026-12-24 TV output needs no display tree of its own ([HDMI](HDMI.md)):
a module turns the HDMI parts on after start-up, on the ordinary panel tree. So it
can be an ordinary part, mounted after the menu like Wi-Fi, and the earlier steps for
two signed trees and two selectors (H1 to H3) are no longer needed.

- **H1. The part.** The nine modules listed in [HDMI](HDMI.md#turning-it-on). Once it is
  mounted, a replay of the display engine's device event loads `bird-tv`. To do after
  the check on a TV, together with retiring the `dtb-hdmi-on` choice in the configurator
  and `card.py`.
- **H2. Sound route.** Done as the owner decided on 2026-12-22, with no HDMI check in
  `bird-volume.sh`: the audio session ranks an attached TV above the codec
  and follows the plug ([HDMI](HDMI.md#sound)).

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
