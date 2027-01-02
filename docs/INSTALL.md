# Install birdOS

> **The alpha is not out yet.** There is nothing to download today. This guide
> is ready for when there is.

<!--
Maintainers: confirm these on the alpha image before sharing this guide.
- The download exists and Raspberry Pi Imager writes it directly.
- First start grows BIRD-DATA to fill the card (seen on card A, before a permission fix).
- Copied games appear in the menu on the independent build.
- The smallest supported card is 8 GB.
-->

birdOS is for the **Anbernic RG34XX-SP** (the folding one). It does not work on
other handhelds, including the RG34XX. So far it has only been tried on the
2 GB model.

It runs completely from the memory card. Nothing on your console is changed.

## You need

- A **new microSD card**, 8 GB or bigger. Bigger holds more games.
- A computer that can read the card.
- [Raspberry Pi Imager](https://www.raspberrypi.com/software/), a free app for
  Windows, Mac and Linux. It works for any memory card, not only Raspberry Pi.

## Install

1. **Download** the birdOS file. Its name has the version in it, like
   `birdOS-0.1.0-alpha.1`. Do not unzip it.
2. **Put the new card in your computer.** Everything on it will be erased.
3. **Open Raspberry Pi Imager** and choose:
   - Device: **No filtering**
   - Operating system: **Use custom**, then pick the birdOS file
   - Storage: your memory card

   Press **Next**, then **Write**. If it offers to change settings, say no.
4. **Wait** until it says it is finished, then take the card out. It also checks
   the card, so this can take a few minutes.
5. **Turn your console off.** Take out the card it came with and keep it safe.
6. **Put the birdOS card in slot TF1.** Leave the other slot empty.
7. **Turn it on.** The first start takes a little longer. When **Welcome**
   opens, press **A** to continue or **Select + Start** to skip the
   introduction. You can open it again under **Settings > System > Replay intro**.

## Add your games

birdOS does not come with any games.

1. On the console, choose **Quit**, then **Shutdown**.
2. Put the card in your computer and open the drive called **BIRD-DATA**.

   You will also see a drive called **BIRD**. Leave it alone. If your computer
   asks to format or repair anything, say **no**.
3. Open **ROMS**. Every console has a folder. Copy your games into the right one:

   | Console | Folder name |
   | --- | --- |
   | Game Boy | `GB` |
   | Game Boy Color | `GBC` |
   | Game Boy Advance | `GBA` |
   | NES | `FC` |
   | Super Nintendo | `SNES` |
   | Sega Genesis / Mega Drive | `MD` |
   | PlayStation | `PS` |
   | Nintendo 64 | `N64` |
   | Nintendo DS | `NDS` |
   | PSP | `PSP` |
   | Dreamcast | `DREAMCAST` |

   If you already have folders with other names, such as `megadrive` or `psx`
   from ES-DE, copy them into ROMS as they are. Their names stay.

   BIOS files, if a game system needs them, go in `ROMS/bios`.

   **Nintendo DS** games open with DSperate, an open-source emulator that you can
   add when you set up your card. DraStic is not included. If you have your own
   copy, you can add it, and Nintendo DS games then open with it: make a folder
   named `DraStic` on **BIRD-DATA**, next to `ROMS`, and copy everything of your
   DraStic into it. The `drastic` program and its `system` folder sit directly
   inside. It has to be version 2.5.2.2 for 64-bit Linux. Your copy stays as it
   is, and updates leave it alone.
4. Music goes in `MEDIA/LISTEN`, videos in `MEDIA/WATCH` and books in
   `MEDIA/READ`.
5. **Eject** the card, put it back in the console and turn it on.

Games not showing? Wait a minute, then choose **Quit**, then **Restart**.

### Bring your favorites and pictures from ES-DE

Copy your game folders into `ROMS` as described above. Copy the `ES-DE`
folder containing `gamelists` and `downloaded_media` to **BIRD-DATA**,
beside `ROMS`. For example, a Sega Genesis game could have these three files.

- `ROMS/megadrive/One.md`
- `ES-DE/gamelists/megadrive/gamelist.xml`
- `ES-DE/downloaded_media/megadrive/covers/One.png`

When the games appear in the menu, the first profile gets the favorites
from your lists. If you remove a favorite on the handheld, it stays off
the list the next time the games are scanned.

If you have the Scraper app, open **Tools > Scraper** to add the pictures.
It uses your own pictures first, then ES-DE covers, then pictures from
`miximages`. It can use those files without a connection.

## Buttons to know

| To do this | Press |
| --- | --- |
| Open something | A |
| Go back | B |
| Leave a game | Select + Start |
| Change brightness | Menu + volume buttons |
| Turn off | **Quit**, then **Shutdown** in the menu |

## Update to a newer version

An update keeps your games, saves, settings and the parts you chose.

1. Download the file that ends in `.birdupdate` from the version's
   [release page](https://github.com/danielbuva/birdOS/releases). It is not the
   card file, and you don't unzip it.
2. On the console, choose **Quit**, then **Shutdown**. Put the card in your computer.
3. Copy the file to the top of **BIRD-DATA**, next to the ROMS folder, not inside
   it. Eject the card.
4. On the console, choose **Settings**, **System**, **Updater**. It shows the new
   version. Press **A** to install it. This takes a few minutes and needs a
   battery of 30% or more. The console restarts by itself.
5. Try your games. Then open **Updater** again. **A** keeps the new version and
   frees the space of the old one. If something is wrong, press **B**, then **A**
   to go back to the old version.

If the power goes off during an update, turn the console on again. It starts the
version that was complete. Open **Updater** and install again.

## Keep your saves safe

This is an early test version. From time to time, copy the folders **Saves**,
**States** and **ROMS** from BIRD-DATA to your computer. A later version may
still need a fresh install, which erases the card. We will say so when it does.

## Go back to how it was

Turn the console off, take out the birdOS card and put your original card back.
That is all.

## Something wrong?

- **"Verification failed" after writing:** write the card again with Raspberry Pi
  Imager. Other apps can show this on a Mac even when the card is fine, because
  the Mac adds its own files to it. If Raspberry Pi Imager shows it too, try
  another card.
- **"This update can not be used" or "No update file found":** copy the
  `.birdupdate` file again, to the top of BIRD-DATA, and wait until the computer
  has ejected the card.
- **It doesn't start after an update:** turn it off, then hold **L2 and R2** while
  you turn it on. It asks to go back to the previous version. Press **A**.
- **It doesn't start, and there is no previous version to go back to:** hold **L2 and
  R2** while you turn it on. The screen says which update file to get. Connect the
  console to a computer with a USB cable, copy that file to the top of BIRD-DATA and
  eject. Then press **A** on the console. It repairs only what is damaged. Your games and saves stay.
- **A plain blue screen after holding L2 and R2:** the repair itself is damaged. The console
  now works as a card reader: connect it to a computer
  with a USB cable and copy your games and saves off BIRD-DATA. Then eject, and
  [install](#install) again.
- **"The system could not open its files" (build 20 and older: "birdOS could not open its files"), or a black
  screen:** check the card is in
  slot TF1 and try once more. If it comes back, hold L2 and R2 as above. If nothing shows then
  either, copy your games and saves to
  your computer first. Then install again, which erases the card.
- **A new game doesn't start and the card is full:** delete something from it.
- **Anything else:** look at the [known problems](ALPHA.md#known-problems), then
  [tell us](ALPHA.md#report-a-problem).
