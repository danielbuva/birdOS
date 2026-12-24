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
7. **Turn it on.** You should see the birdOS menu. The first start takes a
   little longer.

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

   BIOS files, if a game system needs them, go in `ROMS/bios`.
4. Music goes in `MEDIA/LISTEN`, videos in `MEDIA/WATCH` and books in
   `MEDIA/READ`.
5. **Eject** the card, put it back in the console and turn it on.

Games not showing? Wait a minute, then choose **Quit**, then **Restart**.

## Buttons to know

| To do this | Press |
| --- | --- |
| Open something | A |
| Go back | B |
| Leave a game | Select + Start |
| Change brightness | Menu + volume buttons |
| Turn off | **Quit**, then **Shutdown** in the menu |

## Keep your saves safe

This is an early test version. A new version may ask you to install again,
which erases the card. **First copy everything on BIRD-DATA to your computer.**

## Go back to how it was

Turn the console off, take out the birdOS card and put your original card back.
That is all.

## Something wrong?

- **"Verification failed" after writing:** write the card again with Raspberry Pi
  Imager. Other apps can show this on a Mac even when the card is fine, because
  the Mac adds its own files to it. If Raspberry Pi Imager shows it too, try
  another card.
- **Black screen:** check the card is in slot TF1. If it is, install again.
- **Anything else:** look at the [known problems](ALPHA.md#known-problems), then
  [tell us](ALPHA.md#report-a-problem).
