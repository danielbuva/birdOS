# birdOS roadmap

birdOS is a console operating system for one handheld, the Anbernic
RG34XX-SP. It treats the loader, Linux, the menu, games, music, video and
reading as one product. The goal is the fastest possible console: every
press answered at once, then less memory, longer battery life and less
storage, in that order.

There is no public image yet. This page lists what birdOS offers today on
development units and what comes next. Agents and contributors plan the work
in [DEV_PLAN.md](DEV_PLAN.md).

## Available on development units

- **A menu in under a second.** Development units reach a usable menu
  about 0.6 to 1 second after a restart (measured; the faster figure is one unit with a
  newer loader on trial, and a start from switched off takes longer). You can browse and pick a game
  while the card is still mounting, and it starts as soon as storage is ready.
- **One menu for everything**: Play, Listen, Read, Watch, Recent, Manage and
  Quit, with room for Create and Tools. Leaving a game or a book returns you to
  the same row.
- **Your own Home.** Change any of the nine tiles, and mark games, songs,
  albums, systems and apps as favorites with one button.
- **Collections.** Make your own lists from any system, play a list of songs,
  and let the handheld pick a random game.
- **Kid and kiosk mode.** One button combination locks the menu: play only, or
  only the games you picked.
- **Players.** Several people share a handheld, each with their own saves, Recent
  and Favorites. Lend it to a guest, and your saves can't change. Mark a child, and the menu locks.
  The backup on a second SD card keeps everyone's saves apart.
- **Recent.** What you opened last, newest first.
- **Switch off in the middle of a game.** Hold Power for a second. The next start goes
  on where you were. Or choose to start in your last game every time.
- **Games** through RetroArch and its cores, with a DraStic you add yourself for Nintendo DS,
  PPSSPP for PSP and OpenBOR. Native ports run under birdOS's own compositor.
- **Music, video and books** through mpv and KOReader.
- **Saves you can trust.** Saves are written completely or not at all, kept
  across power loss and restored quietly if something goes wrong.
- **Charging and standby** that respect a charge limit and resume charging
  below it.
- **Updates on the console.** Copy one signed file to the card and choose
  Manage > Software > Updates. You can go back to the build before it. Games, saves and
  settings stay.
- **A menu that dims when idle** and lights up on the first press, with a
  setting to turn it off.
- **Sounds, music, a screensaver and game clips** in the menu, all off until you turn them on.
- **Power modes** in the battery settings: performance, balanced or battery saver.
- **A quick panel on Menu.** Search, a random game, brightness, Wi-Fi and sleep, from anywhere in the menu.
- **Search.** Find a game by name, typed with the buttons.
- **Your emulator per system or game.** Press Start to choose the core and the power mode. The save in the game comes along where both can read it.
- **The memory reserve in plain view.** The menu shows how much RAM is kept back
  so heavy games stay smooth.
- **Built from source.** The system is built from pinned upstream sources
  instead of a prebuilt image.

## Coming next

- **More systems.** Atari ST, Atari 8-bit, Sharp X68000, ZX81, Odyssey 2,
  Channel F, Mega Duck, SuperGrafx, Sega Pico, Arduboy, CHIP-8, WASM-4, Uzebox,
  Vircon32, Doom, Quake, Cave Story, RPG Maker 2000 and 2003 games and ScummVM adventures.
- **A missing BIOS is named.** A game that needs a BIOS file says which one.

- **Translations and hacks.** Drop a patch next to a game and it becomes a game
  of its own, with its own saves. See which translations exist for your games.
- **Even faster starts and returns.** Shorter time from selecting a game to
  playing it, from quitting back to the menu, and on shutdown.
- **First sound and first frame** without stalls or pops.
- **Recovery** that repairs a damaged system without touching your saves.
- **Your build, your way.** A [configurator](configurator/README.md) on the
  release page with presets (ultra minimal, minimal and more) and options
  such as HDMI, Bluetooth, Wi-Fi and PortMaster.
- **Themes** with their own look and menus, chosen as a build option.
- **Bring your saves along** from muOS, Knulli or ROCKNIX. Put the old card
  in the second slot and use Manage > Content > Saves. It never replaces a save.
- **Smoother, quicker games.** Less delay between a button and the picture.
- **Your play history and your year.** With the Playtime app: what you played by
  day, week and month, and a year in review you can save as a picture and share.
  Everything stays on the console.
- **Send games over Wi-Fi.** Open a page on your phone or computer, drop your
  files, and they land in the right folder. It never replaces a save without asking.
- **Updates over Wi-Fi.** Look for a new version from the menu, and it downloads and installs. Only when you ask.
- **Reach it from your computer.** Turn on Remote access for a terminal and all your files over SSH and SFTP,
  with a new password each time. It is off the moment you leave the screen.
- **The menu in Spanish and Brazilian Portuguese.**
- **Games on a second SD card.** Put it in and its games join the menu, also a card from another
  system. Your saves stay on the first card.
- **Better battery life** in the menu, in games and in standby.
- **One menu in every game.** Press Menu while you play: save, load, guide, notes, all settings and quit, in
  the same look everywhere.
- **Play together.** Two handhelds link directly over Wi-Fi or Bluetooth for two-player
  games, the Game Boy link cable and PSP multiplayer.
- **A public release** once updates, recovery and other RG34XX-SP units and
  cards are qualified.
- **Night light, screen colours and colour-blind filters**, applied by the screen hardware so a game loses nothing.
- **Zoom in a game**, with buttons to move the picture.
- **Time left on the battery**, in the menu and in a game, learned from how you play. And a history of the battery.
- **A picture of your own** behind the menu from the start: the screen of a photo, or plain black.
  If you like, the menu takes its colors from the photo, and the text stays easy to read.

## Not planned

- Support for other handhelds. birdOS is built for the RG34XX-SP only.
- Features that slow down the menu or games to save memory, battery or space.
