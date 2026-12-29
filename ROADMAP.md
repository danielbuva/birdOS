# birdOS roadmap

birdOS is a console operating system for one handheld, the Anbernic
RG34XX-SP. It treats the loader, Linux, the menu, games, music, video and
reading as one product. The goal is the fastest possible console, one that
responds to every press right away. After speed come using less memory, longer
battery life and using less storage, in that order.

There is no public image yet. The first three parts below are sorted by how far
each thing has got. Two of our three development handhelds run build 20. The
third runs a newer build, and what that build adds is listed under Coming.

## In build 20 and used on a handheld

Used does not mean finished: much has been tried once, on one handheld, and
nobody has judged the sound on build 20 yet.

- **A menu in under a second** after a restart, about 0.6 to 1 second
  (measured; a start from switched off takes longer). You can pick a game while
  the card is still mounting.
- **One menu for everything.** Leaving a game returns you to the same row.
- **Games** through RetroArch and its cores, PSP, Nintendo DS and PortMaster ports.
- **Music and video.**
- **Saves stay** byte for byte through updates.
- **Updates on the console.** Copy one signed file to the card and choose
  Settings > System > Software update.
- **Players.** Several people share a handheld, each with their own saves
  (tried for some systems).
- **Power modes:** performance, balanced or battery saver.
- **Wi-Fi.**
- **Built from source**, from pinned upstream projects.

## In build 20, not yet tried on a handheld

Tested on a computer or an emulated handheld, or not at all. Themes and apps
are on the handhelds, but most have not been opened there.

- **Home and lists:** your own Home tiles, favorites, collections, a random game,
  search, recent games and pictures of games in the lists.
- **Small extras:** menu sounds, music, a screensaver, game clips, dimming.
- **Kid and kiosk lock.**
- **A core and a power mode** for each system or game.
- **Themes and apps**, among them play history with a year in review, night light
  and screen colors, and bezels and screen filters.
- **A picture of your own** behind the menu from the start.
- **The menu in Spanish and Brazilian Portuguese.**
- **More systems:** Atari ST, Atari 8-bit, Sharp X68000, ZX81, Odyssey 2,
  Channel F, Mega Duck, SuperGrafx, Sega Pico, Arduboy, CHIP-8, WASM-4, Uzebox,
  Vircon32, Doom, Quake, Cave Story, RPG Maker 2000 and 2003, ScummVM, OpenBOR,
  Super Game Boy borders and Watara Supervision. A missing BIOS file is named.
- **Books.**
- **Going back** to the build before an update.
- **Charge limit, time left on the battery** and the level where the red light comes on.
- **A second SD card** with more games, and **importing saves** from a muOS,
  Knulli or ROCKNIX card.
- **Play together** on two handhelds, and **Bluetooth** controllers and headsets.
- **Your folder names stay.** Copy ES-DE's folders over and nothing is renamed. Its favorites and box art come too.

## Coming

- **Changing the theme or the menu background without a restart.** The new one
  is up at once. Tested on a computer and an emulated handheld.
- **One menu in every game** on Menu, with save, load, guides, notes, zoom and a
  performance display. Build 20 carries an early part of it, switched off.
- **Quick switching between games** with two taps on Menu.
- **Games first or consoles first:** choose what Home starts with, in any theme.
- **More themes**, and a theme editor on the website.
  [Nightjar](apps/nightjar/README.md) shows animated Home tiles and game
  covers on cartridges and opening cases. It has run on a computer only.
- **[Pigeonholes](apps/pigeonholes/README.md)** with a hand that points to the
  chosen tile, shortcuts below Home and shoulder buttons to browse open games.
- **Our own volume and brightness bar** in the menu and in games.
- **A welcome** when you start a new card.
- **Box art that arrives by itself** when Wi-Fi is on.
- **Seven more languages.** Native speakers have not checked them yet.
- **A quick panel** on Menu from anywhere in the menu.
- **The D-pad as a left stick** with Menu + X, for N64 games and ports with a cursor.
- **WarioWare: Twisted! and other tilt games** turned with the left stick, no setting.
- **Carry on where you left off** after holding Power in a game, or start in your
  last game every time.
- **Your saves come with you** when you change a game's emulator.
- **Translations and hacks** as games of their own.
- **Add or delete big emulators** on the console.
- **32-bit ports as an option**, so a card without them is smaller.
- **Nintendo DS:** birdOS will not include DraStic, but you can add your own
  copy. An open-source emulator, DSperate, will be an option you can add.
- **More systems:** Apple II, PC-88, PC-98, Sharp X1, VIC-20, Plus/4, C128, PET, Java
  phone games, 3DO, laserdisc, Wolfenstein 3D, Out Run and ONScripter novels.
- **arqGBA** as a second choice for Game Boy Advance.
- **Vulkan** for recompiled ports, as an experimental add-on.
- **Live TV** over Wi-Fi from your own channel lists.
- **Picture in picture:** a video in a small window over games on lighter systems.
- **Downloads and box art in the background** while you do something else.
- **Listen keeps playing** with the lid closed.
- **Choose what the top bar shows:** battery, clock, Wi-Fi and Bluetooth.
- **Closing a port in the background,** so the menu comes back right away.
- **TV output** with picture and sound.
- **Gameplay clips:** save the last 30 seconds of a game as a video.
- **Deep sleep:** close the lid and continue days later, using very little battery.
- **Updates over Wi-Fi**, sending games over Wi-Fi, and reaching the console
  from your computer.
- **Faster starts and returns**, smoother games and longer battery life.
- **Recovery** that repairs a damaged system without touching your saves.
- **The installer** can choose birdOS, PaperPlane, muOS, Knulli, ROCKNIX,
  BaseOS with NextUI or Anbernic stock. It can bring games, compatible saves
  and states, art and favorites between known layouts and put back a saved
  card. [File tests only](docs/CONVERTER.md).
- **Choose what goes on your card** with a
  [configurator](configurator/README.md) on the release page.
- **A public release** once updates, recovery and other units and cards are
  qualified.

Later:

- **More handhelds:** the Anbernic RG SP and RG35XXSP.

## Not planned

- Features that slow down the menu or games to save memory, battery or space.
